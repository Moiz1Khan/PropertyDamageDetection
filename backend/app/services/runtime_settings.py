"""DB-backed app settings (merged over env defaults). No secrets stored here."""

from __future__ import annotations

import json
import logging
import uuid
from copy import deepcopy
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from ..config import settings as env
from ..models import AppSetting, SettingsAuditLog

logger = logging.getLogger(__name__)

# type: ignore literal keys
SCHEMA: dict[str, dict[str, Any]] = {
    "mao_arv_rule_pct": {"type": "float", "default": env.mao_arv_rule_pct, "min": 0.01, "max": 1.0, "group": "deal"},
    "wholesale_fee": {"type": "float", "default": env.wholesale_fee, "min": 0, "group": "deal"},
    "closing_cost_pct": {"type": "float", "default": 0.03, "min": 0, "max": 0.25, "group": "deal"},
    "selling_cost_pct": {"type": "float", "default": 0.06, "min": 0, "max": 0.25, "group": "deal"},
    "cosmetic_base_per_sqft": {"type": "float", "default": env.cosmetic_base_per_sqft, "min": 0, "group": "deal"},
    "cosmetic_annual_increase_pct": {"type": "float", "default": env.cosmetic_annual_increase_pct, "min": 0, "max": 0.5, "group": "deal"},
    "cosmetic_base_year": {"type": "int", "default": env.cosmetic_base_year, "min": 2000, "max": 2100, "group": "deal"},
    "contingency_pct": {"type": "float", "default": 0.10, "min": 0, "max": 0.5, "group": "deal"},
    "flip_min_roi": {"type": "float", "default": 15.0, "min": 0, "max": 100, "group": "deal"},
    "flip_min_profit": {"type": "float", "default": 25000.0, "min": 0, "group": "deal"},
    "gemini_model": {"type": "str", "default": env.gemini_model, "group": "ai"},
    "gemini_max_images": {"type": "int", "default": env.gemini_max_images, "min": 0, "max": 50, "group": "ai"},
    "gemini_rpm_limit": {"type": "int", "default": env.gemini_rpm_limit, "min": 1, "max": 60, "group": "ai"},
    "ai_vision_enabled": {"type": "bool", "default": True, "group": "ai"},
    "upload_max_files": {"type": "int", "default": 20, "min": 1, "max": 100, "group": "upload"},
    "upload_max_mb": {"type": "int", "default": 10, "min": 1, "max": 50, "group": "upload"},
    "upload_allowed_formats": {"type": "list", "default": ["jpg", "jpeg", "png", "webp"], "group": "upload"},
    "rentcast_enabled": {"type": "bool", "default": True, "group": "market"},
    "rentcast_max_radius_miles": {"type": "float", "default": 2.0, "min": 0.1, "max": 25, "group": "market"},
    "comp_sqft_tolerance": {"type": "int", "default": 100, "min": 0, "max": 500, "group": "market"},
    "default_market_region": {"type": "str", "default": "texas", "group": "market"},
    "access_token_expire_minutes": {"type": "int", "default": env.access_token_expire_minutes, "min": 5, "max": 60 * 24 * 30, "group": "app"},
    "registration_open": {"type": "bool", "default": True, "group": "app"},
    "default_registration_role": {"type": "str", "default": "investor", "group": "app"},
}

_cache: dict[str, Any] = {}


def _coerce(key: str, raw: Any) -> Any:
    spec = SCHEMA[key]
    t = spec["type"]
    if t == "float":
        return float(raw)
    if t == "int":
        return int(raw)
    if t == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).lower() in ("1", "true", "yes", "on")
    if t == "list":
        if isinstance(raw, list):
            return [str(x).lower().replace(".", "") for x in raw]
        return spec["default"]
    return str(raw)


def validate_value(key: str, value: Any) -> Any:
    if key not in SCHEMA:
        raise ValueError(f"Unknown setting: {key}")
    v = _coerce(key, value)
    spec = SCHEMA[key]
    if spec["type"] in ("float", "int"):
        if "min" in spec and v < spec["min"]:
            raise ValueError(f"{key} must be >= {spec['min']}")
        if "max" in spec and v > spec["max"]:
            raise ValueError(f"{key} must be <= {spec['max']}")
    if key == "default_registration_role" and v not in ("investor", "agent", "admin"):
        raise ValueError("default_registration_role must be investor, agent, or admin")
    return v


def defaults_dict() -> dict[str, Any]:
    return {k: deepcopy(spec["default"]) for k, spec in SCHEMA.items()}


def load(db: Session) -> None:
    """Load DB overrides into memory cache."""
    global _cache
    merged = defaults_dict()
    rows = db.query(AppSetting).all()
    for row in rows:
        if row.key not in SCHEMA:
            continue
        try:
            raw = json.loads(row.value) if row.value else None
            merged[row.key] = validate_value(row.key, raw)
        except (ValueError, json.JSONDecodeError) as exc:
            logger.warning("Skip invalid app_setting %s: %s", row.key, exc)
    _cache = merged


def get(key: str) -> Any:
    if key in _cache:
        return _cache[key]
    return SCHEMA[key]["default"]


def snapshot() -> dict[str, Any]:
    return deepcopy(_cache) if _cache else defaults_dict()


def ensure_seeded(db: Session) -> None:
    existing = {r.key for r in db.query(AppSetting).all()}
    for key, spec in SCHEMA.items():
        if key in existing:
            continue
        db.add(AppSetting(key=key, value=json.dumps(spec["default"])))
    db.commit()


def update_settings(
    db: Session,
    *,
    updates: dict[str, Any],
    actor_user_id: str,
) -> dict[str, Any]:
    load(db)
    changed: dict[str, Any] = {}
    for key, new_raw in updates.items():
        if key not in SCHEMA:
            raise ValueError(f"Unknown setting: {key}")
        new_val = validate_value(key, new_raw)
        old_val = get(key)
        if old_val == new_val:
            continue
        row = db.get(AppSetting, key)
        if not row:
            row = AppSetting(key=key, value=json.dumps(new_val))
            db.add(row)
        else:
            row.value = json.dumps(new_val)
            row.updated_at = datetime.utcnow()
        db.add(
            SettingsAuditLog(
                id=str(uuid.uuid4()),
                user_id=actor_user_id,
                setting_key=key,
                old_value=json.dumps(old_val),
                new_value=json.dumps(new_val),
            )
        )
        changed[key] = new_val
    db.commit()
    load(db)
    return changed


def reset_to_defaults(db: Session, *, actor_user_id: str) -> None:
    load(db)
    for key, spec in SCHEMA.items():
        old_val = get(key)
        new_val = spec["default"]
        if old_val == new_val:
            continue
        row = db.get(AppSetting, key)
        if not row:
            row = AppSetting(key=key, value=json.dumps(new_val))
            db.add(row)
        else:
            row.value = json.dumps(new_val)
            row.updated_at = datetime.utcnow()
        db.add(
            SettingsAuditLog(
                id=str(uuid.uuid4()),
                user_id=actor_user_id,
                setting_key=key,
                old_value=json.dumps(old_val),
                new_value=json.dumps(new_val),
            )
        )
    db.commit()
    load(db)