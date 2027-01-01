"""
Leaf disease inference with ONNX Runtime (no PyTorch needed at runtime).

The ONNX file is produced by model/export_onnx.py and has two outputs:

  logits  (1, 6)        class scores
  cams    (1, 6, 7, 7)  one class activation map per class

The network is ResNet50 features -> global average pooling -> one linear layer.
For that architecture Grad-CAM equals the linear layer's weights applied to the
last feature maps (up to a constant factor that normalisation removes), so the
heatmap comes out of the same forward pass and no backward pass is needed.
"""
import io
import json
import os
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

import anyio
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError

cv2.setNumThreads(0)   # extra OpenCV threads only cost memory on a small server

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "model_files" / "tomease.onnx"

INPUT_SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

MAX_PIXELS = 50_000_000     # refuse images that could exhaust a 512 MB server
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO: multi-frame JPEG from some phones
STORED_IMAGE_SIDE = 1024    # longest side of the copy we keep
HEATMAP_SIDE = 640


class InvalidImageError(ValueError):
    """The upload is not an image we can read."""


def decode_image(image_bytes: bytes) -> Image.Image:
    """Decode an upload to an upright RGB image."""
    try:
        image = Image.open(io.BytesIO(image_bytes))
        if image.format not in ALLOWED_FORMATS:
            raise InvalidImageError("Please upload a JPEG, PNG or WebP photo.")
        if image.width * image.height > MAX_PIXELS:
            raise InvalidImageError("Image is too large. Please use a photo under 50 megapixels.")
        # Phone photos are far bigger than we need. Decoding JPEGs at a reduced
        # size (still at least 1600 px on each side) keeps memory low.
        if image.width * image.height > 5_000_000:
            image.draft("RGB", (1600, 1600))
        # Phones store rotation as metadata; apply it so the heatmap lines up.
        return ImageOps.exif_transpose(image).convert("RGB")
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        raise InvalidImageError("Could not read this image. Please upload a JPEG or PNG photo.") from e


def preprocess(rgb: np.ndarray) -> np.ndarray:
    """RGB uint8 (H, W, 3) -> normalised (1, 3, 224, 224).

    Uses OpenCV bilinear resizing because that is what training used
    (albumentations.Resize). PIL's resize smooths differently and measurably
    lowered field accuracy.
    """
    resized = cv2.resize(rgb, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_LINEAR)
    x = (resized.astype(np.float32) / 255.0 - MEAN) / STD
    return x.transpose(2, 0, 1)[None]


def softmax(logits: np.ndarray) -> np.ndarray:
    e = np.exp(logits - logits.max())
    return e / e.sum()


def normalise_cam(cam: np.ndarray) -> np.ndarray:
    """ReLU, then scale to [0, 1]."""
    cam = np.maximum(cam, 0)
    cam = cam - cam.min()
    return cam / (cam.max() + 1e-8)


def encode_jpeg(rgb: np.ndarray, max_side: int, quality: int = 82) -> bytes:
    h, w = rgb.shape[:2]
    scale = max_side / max(h, w)
    if scale < 1:
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("Could not encode image")
    return buffer.tobytes()


class ModelService:
    CLASSES = ["Early_Blight", "Healthy", "Late_Blight", "Leaf_Mold", "Septoria", "TYLCV"]

    def __init__(self):
        self.session: Optional[ort.InferenceSession] = None
        self.meta: Dict = {}
        self._lock = threading.Lock()   # one scan at a time keeps peak memory flat

    def load(self, path: Optional[str] = None) -> None:
        """Load the model and its metadata. Raises if anything is missing."""
        model_path = Path(path or os.getenv("ONNX_MODEL_PATH") or DEFAULT_MODEL_PATH)
        meta = json.loads(model_path.with_suffix(".json").read_text(encoding="utf-8"))
        if meta["classes"] != self.CLASSES:
            raise RuntimeError(f"Model classes {meta['classes']} do not match the app's {self.CLASSES}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.getenv("ORT_THREADS", "1"))
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False    # give memory back between scans
        self.session = ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        self.meta = meta
        print(f"[OK] Model {meta['version']} loaded", flush=True)

    def run(self, rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Return (logits, cams) for one RGB image."""
        if self.session is None:
            raise RuntimeError("Model is not loaded")
        logits, cams = self.session.run(["logits", "cams"], {"image": preprocess(rgb)})
        return logits[0], cams[0]

    async def predict(self, image_bytes: bytes) -> Dict:
        return await anyio.to_thread.run_sync(self._predict, image_bytes)

    def _predict(self, image_bytes: bytes) -> Dict:
        with self._lock:
            rgb = np.asarray(decode_image(image_bytes))
            logits, cams = self.run(rgb)

            raw = softmax(logits)
            calibrated = softmax(logits / self.meta["temperature"])
            idx = int(calibrated.argmax())
            disease = self.CLASSES[idx]

            heatmap, severity = self._heatmap(rgb, normalise_cam(cams[idx]), disease)
            return {
                "disease": disease,
                "confidence": float(raw[idx]),
                "confidence_calibrated": float(calibrated[idx]),
                "all_probabilities": calibrated.tolist(),
                "gradcam": heatmap,
                "image": encode_jpeg(rgb, STORED_IMAGE_SIDE),
                "severity": severity,
                "entropy": float(-(calibrated * np.log(np.clip(calibrated, 1e-10, None))).sum()),
            }

    @staticmethod
    def _heatmap(rgb: np.ndarray, cam: np.ndarray, disease: str) -> Tuple[bytes, str]:
        h, w = rgb.shape[:2]
        scale = min(1.0, HEATMAP_SIDE / max(h, w))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        base = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        cam = cv2.resize(cam.astype(np.float32), size)

        colour = cv2.applyColorMap(np.uint8(255 * np.clip(cam, 0, 1)), cv2.COLORMAP_JET)
        overlay = cv2.addWeighted(base, 0.6, cv2.cvtColor(colour, cv2.COLOR_BGR2RGB), 0.4, 0)

        # Rough indication only: share of the photo the model focused on.
        # This has not been validated against expert severity scores.
        if disease == "Healthy":
            severity = "N/A"
        else:
            hot = float((cam > 0.5).mean())
            severity = "Severe" if hot > 0.30 else "Moderate" if hot > 0.10 else "Mild"
        return encode_jpeg(overlay, HEATMAP_SIDE), severity

    @staticmethod
    def check_reliability(result: Dict) -> Tuple[bool, Optional[str]]:
        """Flag predictions the user should not rely on."""
        confidence = result["confidence_calibrated"]
        top, second = sorted(result["all_probabilities"], reverse=True)[:2]

        # A missed disease costs more than a false alarm, so "Healthy" needs more certainty.
        if result["disease"] == "Healthy":
            if confidence < 0.75:
                return False, f"Not sure this leaf is healthy ({confidence:.0%}). It may have early-stage disease."
        elif confidence < 0.6:
            return False, "Low confidence. Please retake the photo in better light, with one leaf filling the frame."
        if result["entropy"] > 1.5:
            return False, "Unclear image. Make sure the full leaf is visible."
        if top - second < 0.15:
            return False, "Two conditions look equally likely. Please consult an expert."
        return True, None

    def is_loaded(self) -> bool:
        return self.session is not None

    def get_version(self) -> str:
        return self.meta.get("version", "not loaded")
