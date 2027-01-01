"""
Download the model during the Docker build when it is not already in the repo
folder (the file is too big to keep in git). The address and checksum live in
model_files/tomease.json.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

folder = Path(__file__).resolve().parent / "model_files"
model = folder / "tomease.onnx"
meta = json.loads((folder / "tomease.json").read_text(encoding="utf-8"))

if not model.exists():
    if not meta.get("url"):
        sys.exit("model_files/tomease.onnx is missing and tomease.json has no download url")
    print(f"Downloading {meta['url']}", flush=True)
    urllib.request.urlretrieve(meta["url"], model)

digest = hashlib.sha256(model.read_bytes()).hexdigest()
if digest != meta["onnx_sha256"]:
    sys.exit(f"Model checksum mismatch: got {digest}")
print("Model checksum OK")
