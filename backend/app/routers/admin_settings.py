"""Admin system settings (DB-backed, audited)."""

from __future__ import annotations

import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..database import engine, get_db
from ..models import Property, SettingsAuditLog, User
from ..services import damage_inference, gemini_vision, rentcast
from ..services.runtime_settings import SCHEMA, reset_to_defaults, snapshot, update_settings
from ..services import runtime_settings as rs

router = APIRouter(prefix="/admin", tags=["admin-settings"])

_start_time = time.time()


class SettingsPatchIn(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class AuditEntryOut(BaseModel):
    id: str
    userId: str
    settingKey: str
    oldValue: str
    newValue: str
    createdAt: str


class SystemInfoOut(BaseModel):
    appVersion: str
    apiHealth: str
    damageModel: str
    geminiConfigured: bool
    geminiEnabled: bool
    rentcastConfigured: bool
    rentcastEnabled: bool
    database: str
    totalUsers: int
    totalProperties: int
    uptimeSeconds: int


class AdminSettingsOut(BaseModel):
    values: dict[str, Any]
    groups: dict[str, list[str]]
    system: SystemInfoOut
    recentAudit: list[AuditEntryOut]


def _groups() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for key, spec in SCHEMA.items():
        g = spec.get("group", "other")
        out.setdefault(g, []).append(key)
    return out


def _build_settings_out(db: Session) -> AdminSettingsOut:
    rs.load(db)
    vals = snapshot()
    users = db.query(func.count(User.id)).scalar() or 0
    props = db.query(func.count(Property.id)).scalar() or 0
    audit_rows = (
        db.query(SettingsAuditLog).order_by(SettingsAuditLog.created_at.desc()).limit(15).all()
    )
    system = SystemInfoOut(
        appVersion="1.1.0",
        apiHealth="ok",
        damageModel="loaded" if damage_inference.model_available() else "missing",
        geminiConfigured=gemini_vision.configured(),
        geminiEnabled=bool(vals.get("ai_vision_enabled")),
        rentcastConfigured=rentcast.configured(),
        rentcastEnabled=bool(vals.get("rentcast_enabled")),
        database=engine.url.drivername,
        totalUsers=int(users),
        totalProperties=int(props),
        uptimeSeconds=int(time.time() - _start_time),
    )
    return AdminSettingsOut(
        values=vals,
        groups=_groups(),
        system=system,
        recentAudit=[
            AuditEntryOut(
                id=r.id,
                userId=r.user_id,
                settingKey=r.setting_key,
                oldValue=r.old_value,
                newValue=r.new_value,
                createdAt=r.created_at.isoformat() + "Z",
            )
            for r in audit_rows
        ],
    )


@router.get("/settings", response_model=AdminSettingsOut)
def get_settings(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    return _build_settings_out(db)


@router.patch("/settings", response_model=AdminSettingsOut)
def patch_settings(
    body: SettingsPatchIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    if not body.values:
        raise HTTPException(400, "No values to update")
    try:
        update_settings(db, updates=body.values, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _build_settings_out(db)


@router.post("/settings/reset", response_model=AdminSettingsOut)
def reset_settings(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    reset_to_defaults(db, actor_user_id=user.id)
    return _build_settings_out(db)