"""RentCast market data — comps, AVM, rent (US addresses)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

BASE = "https://api.rentcast.io/v1"
from . import runtime_settings as rs

COMP_SQFT_TOLERANCE = 100  # fallback until cache loaded


def comp_sqft_tolerance() -> int:
    return int(rs.get("comp_sqft_tolerance"))


def market_enabled() -> bool:
    return bool(rs.get("rentcast_enabled")) and bool(settings.rentcast_api_key)

PROP_TYPE_MAP = {
    "Single Family": "Single Family",
    "Duplex": "Multi-Family",
    "Townhouse": "Townhouse",
    "Multi-family": "Multi-Family",
    "Condo": "Condo",
}


def _headers() -> dict[str, str]:
    return {"Accept": "application/json", "X-Api-Key": settings.rentcast_api_key}


def format_full_address(address: str, city: str, state: str, zip_code: str) -> str:
    z = (zip_code or "").strip()
    return f"{address.strip()}, {city.strip()}, {state.strip()}" + (f", {z}" if z else "")


def fetch_value_and_comps(
    *,
    full_address: str,
    property_type: str,
    beds: int,
    baths: float,
    sqft: int,
) -> dict[str, Any] | None:
    if not market_enabled():
        return None
    params: dict[str, Any] = {
        "address": full_address,
        "propertyType": PROP_TYPE_MAP.get(property_type, "Single Family"),
        "bedrooms": beds,
        "bathrooms": baths,
        "squareFootage": sqft,
        "compCount": 25,
        "maxRadius": float(rs.get("rentcast_max_radius_miles")),
        "daysOld": 365,
        "lookupSubjectAttributes": True,
    }
    try:
        with httpx.Client(timeout=25.0) as client:
            r = client.get(f"{BASE}/avm/value", headers=_headers(), params=params)
            if r.status_code != 200:
                logger.warning("RentCast value API %s: %s", r.status_code, r.text[:300])
                return None
            return r.json()
    except Exception as exc:
        logger.warning("RentCast value request failed: %s", exc)
        return None


def fetch_rent_avm(
    *,
    full_address: str,
    property_type: str,
    beds: int,
    baths: float,
    sqft: int,
    comp_count: int = 15,
) -> dict[str, Any] | None:
    """Full RentCast long-term rent AVM JSON (estimate + rental comparables)."""
    if not market_enabled():
        return None
    params: dict[str, Any] = {
        "address": full_address,
        "propertyType": PROP_TYPE_MAP.get(property_type, "Single Family"),
        "bedrooms": beds,
        "bathrooms": baths,
        "squareFootage": sqft,
        "compCount": max(5, min(comp_count, 25)),
    }
    try:
        with httpx.Client(timeout=25.0) as client:
            r = client.get(f"{BASE}/avm/rent/long-term", headers=_headers(), params=params)
            if r.status_code != 200:
                logger.warning("RentCast rent API %s: %s", r.status_code, r.text[:300])
                return None
            return r.json()
    except Exception as exc:
        logger.warning("RentCast rent request failed: %s", exc)
        return None


def rent_amount(payload: dict[str, Any] | None) -> float | None:
    if not payload:
        return None
    rent = payload.get("rent") or payload.get("rentEstimate") or payload.get("price")
    return float(rent) if rent else None


def fetch_rent_estimate(
    *,
    full_address: str,
    property_type: str,
    beds: int,
    baths: float,
    sqft: int,
) -> float | None:
    return rent_amount(
        fetch_rent_avm(
            full_address=full_address,
            property_type=property_type,
            beds=beds,
            baths=baths,
            sqft=sqft,
        )
    )


def normalize_rent_comps(
    payload: dict[str, Any] | None,
    subject_sqft: int | None = None,
) -> list[dict[str, Any]]:
    """Rental listings used in the RentCast rent estimate (monthly rent in `price`)."""
    if not payload:
        return []
    raw = payload.get("comparables") or payload.get("comps") or []
    comps: list[dict[str, Any]] = []
    for i, c in enumerate(raw):
        addr = c.get("formattedAddress") or c.get("address") or "Rental comp"
        if isinstance(addr, dict):
            addr = addr.get("line1") or str(addr)
        monthly = c.get("price") or c.get("rent") or c.get("rentPrice") or 0
        sqft = int(c.get("squareFootage") or c.get("sqft") or 0)
        listed = c.get("listedDate") or c.get("lastSeenDate") or c.get("removedDate") or ""
        if listed and "T" in str(listed):
            listed = str(listed).split("T", 1)[0]
        dist = c.get("distance")
        if isinstance(dist, (int, float)):
            dist = round(float(dist), 2)
        else:
            dist = round(0.2 + i * 0.1, 2)
        beds = c.get("bedrooms")
        baths = c.get("bathrooms")
        comps.append(
            {
                "id": c.get("id") or f"rr-{i+1}",
                "address": str(addr)[:80],
                "rentPrice": float(monthly or 0),
                "distance": float(dist),
                "sqft": sqft,
                "listedDate": str(listed)[:10] if listed else "—",
                "status": str(c.get("status") or c.get("listingType") or "—")[:24],
                "beds": int(beds) if beds is not None else None,
                "baths": float(baths) if baths is not None else None,
            }
        )
    comps = [c for c in comps if c["rentPrice"] > 0]
    if subject_sqft:
        comps = filter_comps_by_sqft(comps, subject_sqft)
    return comps[:12]


def average_rent_comps(comps: list[dict[str, Any]]) -> float | None:
    """Simple mean of monthly rent across normalized rental comps (nearest $25)."""
    prices = [float(c["rentPrice"]) for c in comps if float(c.get("rentPrice") or 0) > 0]
    if not prices:
        return None
    avg = sum(prices) / len(prices)
    return float(round(avg / 25) * 25)


def filter_comps_by_sqft(
    comps: list[dict[str, Any]],
    subject_sqft: int,
    tolerance: int | None = None,
) -> list[dict[str, Any]]:
    if tolerance is None:
        tolerance = comp_sqft_tolerance()
    if subject_sqft <= 0:
        return comps
    lo = subject_sqft - tolerance
    hi = subject_sqft + tolerance
    matched = [c for c in comps if c.get("sqft") and lo <= int(c["sqft"]) <= hi]
    return matched[:8]


def normalize_comps(
    payload: dict[str, Any],
    subject_sqft: int | None = None,
) -> list[dict[str, Any]]:
    raw = payload.get("comparables") or payload.get("comps") or []
    comps: list[dict[str, Any]] = []
    for i, c in enumerate(raw):
        addr = c.get("formattedAddress") or c.get("address") or "Comparable sale"
        if isinstance(addr, dict):
            addr = addr.get("line1") or str(addr)
        sale = c.get("price") or c.get("lastSalePrice") or c.get("soldPrice") or 0
        sqft = int(c.get("squareFootage") or c.get("sqft") or 0)
        sold = c.get("lastSaleDate") or c.get("soldDate") or c.get("removedDate") or ""
        if sold and "T" in str(sold):
            sold = str(sold).split("T", 1)[0]
        dist = c.get("distance") or c.get("correlation")
        if isinstance(dist, (int, float)) and dist > 50:
            dist = round(dist / 5280, 2) if dist > 20 else round(float(dist), 2)
        else:
            dist = round(float(dist or 0.2 + i * 0.1), 2)
        comps.append(
            {
                "id": c.get("id") or f"rc-{i+1}",
                "address": str(addr)[:80],
                "salePrice": float(sale or 0),
                "distance": float(dist),
                "sqft": sqft,
                "soldDate": str(sold)[:10] if sold else "—",
            }
        )
    comps = [c for c in comps if c["salePrice"] > 0 and c.get("sqft")]
    if subject_sqft:
        comps = filter_comps_by_sqft(comps, subject_sqft)
    return comps


def avm_price(payload: dict[str, Any]) -> float | None:
    for key in ("price", "value", "valueEstimate", "avm"):
        val = payload.get(key)
        if val is not None:
            return float(val)
    return None


def configured() -> bool:
    return bool(settings.rentcast_api_key)


def fetch_market_stats(zip_code: str) -> dict[str, Any] | None:
    """ZIP-level market data: median sale price, median rent, and 12-month price change."""
    zip_code = (zip_code or "").strip()
    if not settings.rentcast_api_key or not zip_code:
        return None
    params = {"zipCode": zip_code, "dataType": "All", "historyRange": 13}
    try:
        with httpx.Client(timeout=20.0) as client:
            r = client.get(f"{BASE}/markets", headers=_headers(), params=params)
            if r.status_code != 200:
                logger.warning("RentCast markets API %s: %s", r.status_code, r.text[:300])
                return None
            data = r.json()
    except Exception as exc:
        logger.warning("RentCast markets request failed: %s", exc)
        return None

    sale = data.get("saleData") or {}
    rental = data.get("rentalData") or {}
    median_price = sale.get("medianPrice")
    median_rent = rental.get("medianRent")
    appreciation = None
    history = sale.get("history") or {}
    if median_price and isinstance(history, dict) and len(history) >= 2:
        months = sorted(history.keys())
        old = (history.get(months[0]) or {}).get("medianPrice")
        if old:
            appreciation = round((float(median_price) / float(old) - 1) * 100, 1)
    if not median_price and not median_rent:
        return None
    return {
        "medianPrice": float(median_price) if median_price else None,
        "medianRent": float(median_rent) if median_rent else None,
        "appreciation": appreciation,
    }
