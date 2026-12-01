"""Collect YOLO training boxes from analyses (Gemini-confirmed + admin-approved)."""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import UPLOAD_ROOT
from ..models import Property, TrainingSample
from .image_cv import path_from_upload_url

logger = logging.getLogger(__name__)


def _image_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _box_key(box: list[float] | None) -> str:
    if not box or len(box) < 4:
        return ""
    return ",".join(f"{x:.4f}" for x in box[:4])


def ingest_from_photos(
    db: Session,
    *,
    property_id: str,
    photos: list[dict],
) -> int:
    """Persist auto-approved samples from Gemini+yolo findings. Returns new row count."""
    added = 0
    for ph in photos:
        if ph.get("status") != "assessed":
            continue
        url = ph.get("url") or ""
        path = path_from_upload_url(url)
        if not path or not path.is_file():
            continue
        try:
            rel = str(path.relative_to(UPLOAD_ROOT))
        except ValueError:
            rel = path.name
        img_hash = _image_hash(path)
        for f in ph.get("findings") or []:
            box = f.get("yoloBox") or f.get("box")
            if not box:
                continue
            source = (f.get("source") or "").lower()
            status = "pending"
            if ph.get("aiUsed") and source in ("ai+yolo", "ai"):
                status = "auto_approved"
            category = f.get("category") or "other"
            bk = _box_key(box)
            exists = (
                db.query(TrainingSample)
                .filter(
                    TrainingSample.image_hash == img_hash,
                    TrainingSample.category == category,
                    TrainingSample.box_key == bk,
                )
                .first()
            )
            if exists:
                continue
            db.add(
                TrainingSample(
                    id=str(uuid.uuid4()),
                    property_id=property_id,
                    image_hash=img_hash,
                    image_path=rel,
                    category=category,
                    box=box,
                    box_key=bk,
                    severity=f.get("severity") or "medium",
                    source=source or "yolo",
                    status=status,
                )
            )
            added += 1
    if added:
        db.commit()
    return added


def backfill_from_properties(db: Session, limit: int = 200) -> int:
    """Ingest from stored photo_analyses on completed properties."""
    total = 0
    props = (
        db.query(Property)
        .filter(Property.status == "complete")
        .order_by(Property.updated_at.desc())
        .limit(limit)
        .all()
    )
    for p in props:
        photos = p.photo_analyses or []
        if not photos:
            continue
        total += ingest_from_photos(db, property_id=p.id, photos=photos)
    return total


def eligible_label_count(db: Session) -> int:
    return (
        db.query(TrainingSample)
        .filter(TrainingSample.status.in_(("auto_approved", "approved")))
        .count()
    )