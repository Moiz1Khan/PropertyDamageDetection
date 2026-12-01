import io
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..auth import get_current_user
from ..config import UPLOAD_ROOT
from ..models import User
from ..services import runtime_settings as rs

router = APIRouter(tags=["uploads"])

FORMAT_EXT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def user_upload_prefix(user_id: str) -> str:
    return f"/api/uploads/property/{user_id}/"


def _allowed_suffixes() -> set[str]:
    raw = rs.get("upload_allowed_formats") or ["jpg", "jpeg", "png", "webp"]
    return {"." + str(x).lower().lstrip(".") for x in raw}


def _max_bytes() -> int:
    return int(rs.get("upload_max_mb")) * 1024 * 1024


def _max_files() -> int:
    return int(rs.get("upload_max_files"))


def _check_image(name: str, data: bytes) -> str:
    """Return the file extension matching the real image format, or raise 400."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise HTTPException(400, f"{name} is not a valid image file.")
    ext = FORMAT_EXT.get(fmt or "")
    if not ext:
        raise HTTPException(400, f"{name}: unsupported image format {fmt}. Use JPG, PNG or WebP.")
    return ext


@router.post("/uploads/property-images")
async def upload_property_images(
    user: Annotated[User, Depends(get_current_user)],
    files: list[UploadFile] = File(...),
):
    allowed = _allowed_suffixes()
    max_files = _max_files()
    max_bytes = _max_bytes()

    if not files:
        raise HTTPException(400, "No files provided")
    if len(files) > max_files:
        raise HTTPException(400, f"Maximum {max_files} images allowed")

    checked: list[tuple[str, bytes, str]] = []
    for uf in files:
        name = uf.filename or "image"
        if Path(name).suffix.lower() not in allowed:
            raise HTTPException(400, f"Unsupported file type: {name}")
        data = await uf.read()
        if len(data) > max_bytes:
            raise HTTPException(400, f"{name} exceeds {int(rs.get('upload_max_mb'))}MB limit")
        checked.append((name, data, _check_image(name, data)))

    batch_id = uuid.uuid4().hex[:12]
    dest = UPLOAD_ROOT / "property" / user.id / batch_id
    dest.mkdir(parents=True, exist_ok=True)

    images: list[dict[str, str]] = []
    for name, data, ext in checked:
        safe_name = f"{uuid.uuid4().hex[:12]}{ext}"
        (dest / safe_name).write_bytes(data)
        images.append({"url": f"{user_upload_prefix(user.id)}{batch_id}/{safe_name}", "name": name})

    return {"batchId": batch_id, "images": images}