"""
Modal GPU fine-tune for OffmarketStream damage YOLOv8n (no S3 — zip + weights in memory).

Deploy once (or via GitHub Actions):
  modal deploy ml/modal_train.py
"""

from __future__ import annotations

import base64
import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import modal

APP_NAME = "offmarket-damage-train"
FUNCTION_NAME = "finetune_damage_model"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install(
        "ultralytics==8.3.74",
        "torch==2.5.1",
        "torchvision==0.20.1",
        "pillow>=11.0.0",
        "pyyaml>=6.0",
    )
)

app = modal.App(APP_NAME)


@app.function(
    gpu="T4",
    timeout=60 * 25,
    image=image,
    secrets=[],
)
def finetune_damage_model(
    dataset_zip_b64: str,
    base_weights_b64: str,
    epochs: int = 12,
    run_id: str = "",
) -> dict:
    """Unpack feedback labels, fine-tune from current best.pt, return new weights (base64)."""
    import yaml
    from ultralytics import YOLO

    dataset_zip = base64.b64decode(dataset_zip_b64)
    base_weights = base64.b64decode(base_weights_b64)
    work = Path(tempfile.mkdtemp(prefix="offmarket-train-"))

    try:
        with zipfile.ZipFile(io.BytesIO(dataset_zip)) as zf:
            zf.extractall(work)

        train_img = work / "images"
        train_lbl = work / "labels"
        train_img.mkdir(exist_ok=True)
        train_lbl.mkdir(exist_ok=True)

        manifest_path = work / "manifest.json"
        categories: list[str] = ["damage"]
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            categories = sorted(
                {str(s.get("category") or "damage") for s in manifest.get("samples", [])}
            ) or ["damage"]

        img_ext = {".jpg", ".jpeg", ".png", ".webp"}
        n_images = sum(
            1 for f in train_img.iterdir() if f.is_file() and f.suffix.lower() in img_ext
        )
        if n_images == 0:
            raise FileNotFoundError("No training images found in dataset zip.")

        data_yaml = {
            "path": str(work),
            "train": "images",
            "val": "images",
            "names": categories,
            "nc": len(categories),
        }
        yaml_path = work / "data.yaml"
        yaml_path.write_text(yaml.safe_dump(data_yaml), encoding="utf-8")

        weights_path = work / "base.pt"
        weights_path.write_bytes(base_weights)

        batch = max(1, min(8, n_images))

        model = YOLO(str(weights_path))
        results = model.train(
            data=str(yaml_path),
            epochs=max(3, min(int(epochs), 25)),
            imgsz=640,
            batch=batch,
            device=0,
            project=str(work / "runs"),
            name="feedback",
            patience=6,
            workers=2,
            save=True,
            verbose=False,
            exist_ok=True,
            plots=False,
        )

        best = work / "runs" / "feedback" / "weights" / "best.pt"
        if not best.is_file():
            best = work / "runs" / "feedback" / "weights" / "last.pt"
        if not best.is_file():
            raise FileNotFoundError("Training finished but no weights file was produced.")

        metrics_out: dict = {
            "epochsCompleted": int(epochs),
            "runId": run_id,
            "sampleImages": n_images,
            "categories": categories,
            "gpu": "NVIDIA T4",
            "cloud": "Modal",
        }
        if results is not None and hasattr(results, "results_dict"):
            rd = results.results_dict or {}
            for k in ("metrics/mAP50(B)", "metrics/mAP50-95(B)", "train/box_loss"):
                if k in rd and rd[k] is not None:
                    metrics_out[k.split("/")[-1]] = float(rd[k])

        return {
            "weights_b64": base64.b64encode(best.read_bytes()).decode("ascii"),
            "metrics": metrics_out,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


@app.local_entrypoint()
def main() -> None:
    print(f"App '{APP_NAME}' — deploy with: modal deploy ml/modal_train.py")