"""
Score the exported model with the API's own preprocessing, and fit the
confidence temperature.

    python model/evaluate_onnx.py --data <finalDataset> --splits <folder with *_split.csv> [--write]

Images that also appear (byte for byte) in the training split are reported
separately and never used for fitting, because the model has already seen them.
--write stores the temperature and field scores in the model's .json file.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("ORT_THREADS", "2")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from app.models import ModelService, decode_image  # noqa: E402

cv2.setNumThreads(1)


def read_split(splits: Path, name: str, data: Path):
    rows = []
    with open(splits / f"{name}_split.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["domain"] == "Field":
                rows.append((data / r["path"].split("/finalDataset/", 1)[1], ModelService.CLASSES.index(r["label"])))
    return rows


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def probabilities(logits, temperature):
    z = logits / temperature
    e = np.exp(z - z.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def nll(logits, y, temperature):
    return float(-np.log(np.clip(probabilities(logits, temperature)[np.arange(len(y)), y], 1e-12, None)).mean())


def calibration_error(logits, y, temperature, bins=10):
    p = probabilities(logits, temperature)
    confidence, correct = p.max(1), p.argmax(1) == y
    which = np.minimum((confidence * bins).astype(int), bins - 1)
    return sum(abs(confidence[which == b].mean() - correct[which == b].mean()) * (which == b).mean()
               for b in range(bins) if (which == b).any())


def macro_f1(y, pred):
    scores = []
    for c in np.unique(y):
        tp = ((pred == c) & (y == c)).sum()
        scores.append(2 * tp / ((pred == c).sum() + (y == c).sum()))
    return float(np.mean(scores))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--splits", type=Path, required=True)
    p.add_argument("--model", type=Path, default=ROOT / "backend/model_files/tomease.onnx")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()

    service = ModelService()
    service.load(str(args.model))

    def score(row):
        return service.run(np.asarray(decode_image(row[0].read_bytes())))[0]

    with ThreadPoolExecutor(5) as pool:
        seen = set(pool.map(md5, [r[0] for r in read_split(args.splits, "train", args.data)]))
        results = {}
        for name in ("val", "test"):
            rows = read_split(args.splits, name, args.data)
            start = time.time()
            logits = np.stack(list(pool.map(score, rows)))
            clean = np.array([h not in seen for h in pool.map(md5, [r[0] for r in rows])])
            results[name] = (logits, np.array([r[1] for r in rows]), clean)
            print(f"{name}: {len(rows)} field images in {time.time() - start:.0f}s")

    logits, y, clean = results["val"]
    grid = np.geomspace(0.5, 5, 400)
    temperature = float(min(grid, key=lambda t: nll(logits[clean], y[clean], t)))
    print(f"Temperature {temperature:.2f} (fitted on {clean.sum()} unseen validation images)")

    logits, y, clean = results["test"]
    pred = logits.argmax(1)
    print(f"Field test, all {len(y)}: accuracy {(pred == y).mean():.4f}")
    accuracy, f1, n = float((pred[clean] == y[clean]).mean()), macro_f1(y[clean], pred[clean]), int(clean.sum())
    print(f"Field test, {n} unseen: accuracy {accuracy:.4f}, macro-F1 {f1:.4f}")
    for t in (1.0, temperature):
        print(f"  temperature {t:.2f}: mean confidence {probabilities(logits[clean], t).max(1).mean():.3f}, "
              f"calibration error {calibration_error(logits[clean], y[clean], t):.3f}")

    if args.write:
        path = args.model.with_suffix(".json")
        meta = json.loads(path.read_text(encoding="utf-8"))
        meta.update(temperature=round(temperature, 3), accuracy_field=round(accuracy, 4),
                    macro_f1_field=round(f1, 4), field_test_images=n)
        path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {path}")


if __name__ == "__main__":
    main()
