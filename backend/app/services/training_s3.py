"""Upload training bundles and model artifacts to S3."""

from __future__ import annotations

import io
import json
import logging
import zipfile
from pathlib import Path

from ..config import UPLOAD_ROOT, settings

logger = logging.getLogger(__name__)


def s3_configured() -> bool:
    return bool(
        settings.aws_access_key_id
        and settings.aws_secret_access_key
        and settings.train_s3_bucket
    )


def _client():
    import boto3

    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )


def upload_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    prefix = settings.train_s3_prefix.strip("/")
    full_key = f"{prefix}/{key}" if prefix else key
    _client().put_object(Bucket=settings.train_s3_bucket, Key=full_key, Body=data, ContentType=content_type)
    return full_key


def upload_training_zip(run_id: str, zip_bytes: bytes) -> str:
    return upload_bytes(f"datasets/{run_id}/dataset.zip", zip_bytes, "application/zip")


def upload_model(run_id: str, weights: Path) -> str:
    return upload_bytes(f"models/{run_id}/best.pt", weights.read_bytes(), "application/octet-stream")


def upload_metrics(run_id: str, metrics: dict) -> str:
    return upload_bytes(f"models/{run_id}/metrics.json", json.dumps(metrics).encode(), "application/json")


def build_dataset_zip(samples: list, run_id: str) -> bytes:
    """Package images + YOLO txt labels into a zip (demo-sized)."""
    categories = sorted({str(getattr(s, "category", None) or "damage") for s in samples})
    cat_to_id = {c: i for i, c in enumerate(categories)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        manifest = []
        for i, s in enumerate(samples):
            img_path = UPLOAD_ROOT / s.image_path
            if not img_path.is_file():
                continue
            arc_img = f"images/{s.image_hash[:16]}_{i}.jpg"
            zf.write(img_path, arc_img)
            x1, y1, x2, y2 = s.box[:4]
            xc = ((x1 + x2) / 2)
            yc = ((y1 + y2) / 2)
            bw = x2 - x1
            bh = y2 - y1
            class_id = cat_to_id.get(str(getattr(s, "category", None) or "damage"), 0)
            label_line = f"{class_id} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n"
            arc_lbl = f"labels/{s.image_hash[:16]}_{i}.txt"
            zf.writestr(arc_lbl, label_line)
            manifest.append(
                {"image": arc_img, "label": arc_lbl, "category": s.category, "property_id": s.property_id}
            )
        zf.writestr(
            "manifest.json",
            json.dumps(
                {"run_id": run_id, "categories": categories, "samples": manifest},
                indent=2,
            ),
        )
    return buf.getvalue()