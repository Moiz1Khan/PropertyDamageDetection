"""Itemised rehab estimate from detected damage.

Unit costs are rough US national averages for planning (contractor labour + materials).
They are deliberately simple and visible so every number on the report can be explained.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from ..config import settings
from . import runtime_settings as rs

# category -> (fixed cost per repair, cost per affected sqft)
UNIT_COSTS: dict[str, tuple[float, float]] = {
    "crack": (300, 15),
    "structural": (3000, 60),
    "water_damage": (500, 12),
    "mold": (600, 25),
    "peeling_paint": (150, 4),
    "building_damage": (400, 10),
    "wall_damage": (250, 8),
    "ceiling_damage": (400, 10),
    "roof_damage": (1500, 10),
    "window_damage": (450, 0),
    "door_damage": (350, 0),
    "flooring_damage": (300, 9),
    "plumbing": (800, 0),
    "electrical": (1000, 0),
    "fire_damage": (2500, 30),
    "other": (500, 8),
}
# Per-item categories: area is a count of items (windows, doors), not sqft
PER_ITEM = {"window_damage", "door_damage"}
SEVERITY_MULT = {"low": 0.75, "medium": 1.0, "high": 1.6}
DEFAULT_AREA = {"low": 5.0, "medium": 15.0, "high": 40.0}
# YOLO box area (fraction of image) → approximate affected surface in sqft
BOX_VISIBLE_SURFACE_SQFT = 120.0
CONTINGENCY = 0.10  # default; use contingency_pct() at runtime
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


def _round_total(n: float) -> float:
    if n <= 0:
        return 0.0
    return float(max(50, round(n / 50) * 50))


def cosmetic_rate_per_sqft() -> float:
    """Inflation on the published cosmetic rate: base $/sqft in cosmetic_base_year, +4% of base each later calendar year."""
    base = float(rs.get("cosmetic_base_per_sqft"))
    step = base * float(rs.get("cosmetic_annual_increase_pct"))
    years = max(0, date.today().year - int(rs.get("cosmetic_base_year")))
    return base + years * step


def contingency_pct() -> float:
    return float(rs.get("contingency_pct"))


def _area_from_box(box: list[float] | None) -> float | None:
    if not box or len(box) < 4:
        return None
    x1, y1, x2, y2 = box
    frac = max(0.0, min(1.0, (x2 - x1) * (y2 - y1)))
    if frac <= 0:
        return None
    return max(3.0, round(frac * BOX_VISIBLE_SURFACE_SQFT, 1))


def _effective_area(finding: dict, severity: str) -> float:
    box = finding.get("yoloBox") or finding.get("box")
    from_box = _area_from_box(box)
    explicit = finding.get("areaSqft")
    if explicit and explicit > 0:
        return float(max(explicit, from_box or 0))
    if from_box:
        return from_box
    return DEFAULT_AREA.get(severity, 15.0)


def _repair_cost(category: str, severity: str, area: float | None) -> float:
    fixed, per_sqft = UNIT_COSTS.get(category, UNIT_COSTS["other"])
    mult = SEVERITY_MULT.get(severity, 1.0)
    if category in PER_ITEM:
        count = max(1.0, round(area or 1))
        return fixed * count * mult
    area = area if area and area > 0 else DEFAULT_AREA.get(severity, 15.0)
    return (fixed + per_sqft * area) * mult


def estimate(findings: list[dict], sqft: int, photos_assessed: bool) -> dict[str, Any]:
    """Spot repairs from detections; whole-house cosmetic shown separately."""
    groups: dict[tuple[str, str], dict] = {}
    for f in findings:
        key = (f["category"], f["room"])
        g = groups.get(key)
        if g is None:
            groups[key] = {**f}
            continue
        if SEVERITY_RANK[f["severity"]] > SEVERITY_RANK[g["severity"]]:
            g["severity"] = f["severity"]
        g_area = _effective_area(g, g["severity"])
        f_area = _effective_area(f, f["severity"])
        g["areaSqft"] = max(g_area, f_area)

    items: list[dict] = []
    for (category, room), g in sorted(groups.items()):
        area = _effective_area(g, g["severity"])
        cost = _repair_cost(category, g["severity"], area)
        area_txt = (
            f"{int(round(area or 1))} item(s)" if category in PER_ITEM
            else f"~{area:g} sqft in {room}"
        )
        items.append(
            {
                "label": f"{g['type']} — {room}",
                "category": category,
                "severity": g["severity"],
                "detail": area_txt,
                "cost": round(cost / 50) * 50,
                "scope": "localized",
            }
        )

    rate = cosmetic_rate_per_sqft()
    cosmetic_whole = round(sqft * rate / 50) * 50
    base = float(rs.get("cosmetic_base_per_sqft"))
    annual_step = base * float(rs.get("cosmetic_annual_increase_pct"))
    years_inflation = max(0, date.today().year - int(rs.get("cosmetic_base_year")))
    items.append(
        {
            "label": "Full-house cosmetic refresh (paint, cleaning, fixtures)",
            "category": "cosmetic_whole",
            "severity": "low",
            "detail": (
                f"{sqft:,} sqft × ${rate:.2f}/sqft "
                f"(${base}/sqft in {rs.get('cosmetic_base_year')}; +{float(rs.get('cosmetic_annual_increase_pct')):.0%} of ${base} "
                f"= +${annual_step:.2f}/sqft each year; {years_inflation} yr inflation)"
            ),
            "cost": cosmetic_whole,
            "scope": "whole_house",
        }
    )

    localized_subtotal = sum(i["cost"] for i in items if i.get("scope") == "localized")
    has_localized = localized_subtotal > 0
    damage_items = [i for i in items if i.get("scope") == "localized"]
    cosmetic_item = items[-1]

    if has_localized:
        contingency = max(50, round(localized_subtotal * contingency_pct() / 50) * 50)
        contingency_item = {
            "label": "Contingency (10%) on detected repairs",
            "category": "contingency",
            "severity": "low",
            "detail": "unknowns during spot repair work",
            "cost": contingency,
            "scope": "localized",
        }
        items = damage_items + [contingency_item, cosmetic_item]
        localized_total = localized_subtotal + contingency
        rehab_cost = _round_total(localized_total)
        note = (
            "Deal rehab uses detected-area repairs only. Full-house cosmetic is shown for a whole refresh scenario."
        )
    else:
        contingency = round(cosmetic_whole * contingency_pct() / 50) * 50
        contingency_item = {
            "label": "Contingency (10%) on cosmetic refresh",
            "category": "contingency",
            "severity": "low",
            "detail": "unknowns found during work",
            "cost": contingency,
            "scope": "whole_house",
        }
        items = [cosmetic_item, contingency_item]
        localized_total = 0.0
        rehab_cost = _round_total(cosmetic_whole + contingency)
        note = (
            "" if photos_assessed else "No photos assessed — rehab covers full-house cosmetic only. Upload photos for spot repair estimates."
        )

    full_refresh_total = _round_total(localized_total + cosmetic_whole) if has_localized else rehab_cost
    repairs = localized_subtotal

    return {
        "items": items,
        "total": rehab_cost,
        "repairs": float(repairs),
        "localizedRehabCost": float(localized_total),
        "wholeHouseCosmeticCost": float(cosmetic_whole),
        "fullRefreshRehabCost": full_refresh_total,
        "cosmeticRatePerSqft": round(rate, 2),
        "cosmeticAnnualIncreasePct": rs.get("cosmetic_annual_increase_pct"),
        "cosmeticBaseYear": rs.get("cosmetic_base_year"),
        "cosmeticBasePerSqft": rs.get("cosmetic_base_per_sqft"),
        "note": note,
    }