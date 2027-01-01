"""
Convert a trained TomEase checkpoint (.pth) into the ONNX file the API serves.

    python model/export_onnx.py --checkpoint CBAM_False_..._best_test.pth

Needs: torch, torchvision, onnx, onnxscript, onnxruntime.

Only checkpoints without CBAM are supported: the heatmap shortcut used by the
API (see backend/app/models.py) is exact for "features -> average pool -> linear".
After exporting, run model/evaluate_onnx.py to fit the confidence temperature.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
import torch.nn as nn
from torchvision import models

ROOT = Path(__file__).resolve().parent.parent
CLASSES = ["Early_Blight", "Healthy", "Late_Blight", "Leaf_Mold", "Septoria", "TYLCV"]


class ExportModel(nn.Module):
    """Returns class scores and one activation map per class."""

    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(*list(models.resnet50(weights=None).children())[:-2])
        self.classifier = nn.Linear(2048, len(CLASSES))

    def forward(self, image):
        features = self.features(image)
        logits = self.classifier(features.mean(dim=(2, 3)))
        cams = nn.functional.conv2d(features, self.classifier.weight[:, :, None, None])
        return logits, cams


def load(checkpoint: Path) -> ExportModel:
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    if any(k.startswith("cbam.") for k in state):
        raise SystemExit("This checkpoint uses CBAM, which this export does not support.")
    # The projection head is only used by the contrastive loss during training.
    state = {k: v for k, v in state.items() if not k.startswith("projection.")}
    model = ExportModel()
    model.load_state_dict(state, strict=True)
    return model.eval()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "backend/model_files/tomease.onnx")
    p.add_argument("--version", default="resnet50-baseline-1")
    args = p.parse_args()

    model = load(args.checkpoint)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    example = torch.randn(1, 3, 224, 224, generator=torch.Generator().manual_seed(0))
    torch.onnx.export(model, (example,), str(args.out), input_names=["image"],
                      output_names=["logits", "cams"], opset_version=18,
                      dynamo=True, external_data=False)

    with torch.no_grad():
        expected = model(example)
    actual = ort.InferenceSession(str(args.out), providers=["CPUExecutionProvider"]).run(
        ["logits", "cams"], {"image": example.numpy()})
    for name, e, a in zip(("logits", "cams"), expected, actual):
        diff = float(np.abs(e.numpy() - a).max())
        print(f"{name}: largest difference from PyTorch {diff:.2e}")
        if diff > 1e-3:
            raise SystemExit(f"{name} does not match PyTorch")

    meta = {
        "version": args.version,
        "classes": CLASSES,
        "temperature": 1.0,
        "source_checkpoint": args.checkpoint.name,
        "source_sha256": hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),
    }
    meta["onnx_sha256"] = hashlib.sha256(args.out.read_bytes()).hexdigest()
    meta["url"] = ""    # set to the release download address before deploying
    args.out.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
