"""
Property analysis pipeline.

Every number is either measured (photos, RentCast) or a clearly labelled estimate.
Nothing is random. Each figure records its source in `valuation` so the UI and report can show it.
"""

from __future__ import annotations

import hashlib
import random
import statistics
from typing import Any

from sqlalchemy.orm import Session

from ..config import settings
from . import deal_engine, rehab, rentcast, runtime_settings as rs
from .damage_pipeline import analyze_photos

# Regional estimate tables (Texas metros only). Used only when live data is missing, and labelled as such.
CITY_MARKET = {
    "austin": {"psf": 215, "rent_psf": 1.35, "school": 8.0, "crime": 22, "appr": 4.8},
    "dallas": {"psf": 175, "rent_psf": 1.20, "school": 6.8, "crime": 32, "appr": 3.4},
    "houston": {"psf": 190, "rent_psf": 1.25, "school": 7.1, "crime": 28, "appr": 3.9},
    "san antonio": {"psf": 165, "rent_psf": 1.15, "school": 6.5, "crime": 30, "appr": 3.2},
}

# Placeholder cover photos for properties without uploads (display only, never analysed)
DEFAULT_IMAGES = [
    "https://images.unsplash.com/photo-1564013799919-ab600027ffc6?w=800&q=80",
    "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?w=800&q=80",
    "https://images.unsplash.com/photo-1605276374101-dee2ffb0f962?w=800&q=80",
    "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?w=800&q=80",
    "https://images.unsplash.com/photo-1570129477492-45c003edd2be?w=800&q=80",
]

# A market value outside this ratio of the list price is treated as a bad lookup
VALUE_RATIO_MIN, VALUE_RATIO_MAX = 0.5, 2.0
# Monthly rent as a share of price; outside this band the estimate is treated as a bad lookup
RENT_RATIO_MIN, RENT_RATIO_MAX = 0.003, 0.025
RULE_OF_THUMB_RENT = 0.007

MARKET_DATA_ONLY_NOTICE = (
    "Comparable sales and rentals are matched to this address, beds, baths, and square footage. "
    "They do not reflect the property's visible condition — upload valid interior/exterior photos "
    "so we can assess damage and generate rehab, ARV, MAO, profit, ROI, and rank scores."
)


def deal_metrics_available_from_photos(gallery_urls: list[str], photos: list[dict]) -> bool:
    """Deal numbers require at least one photo that passed property + damage assessment."""
    if not gallery_urls:
        return False
    return any(p.get("status") == "assessed" for p in photos)


def pick_image(address: str) -> str:
    seed = int(hashlib.sha256(f"img:{address}".encode()).hexdigest()[:16], 16)
    return random.Random(seed).choice(DEFAULT_IMAGES)


def _market_table(city: str) -> dict | None:
    return CITY_MARKET.get((city or "").strip().lower())


def _value_ok(value: float | None, list_price: float) -> bool:
    return bool(value) and list_price > 0 and VALUE_RATIO_MIN <= value / list_price <= VALUE_RATIO_MAX


def _money(v: float) -> str:
    return f"${v:,.0f}"


def _as_is_value(
    list_price: float, sqft: int, city: str, avm: float | None, comps: list[dict], warnings: list[str]
) -> tuple[float, str]:
    candidates: list[tuple[str, float | None]] = [("RentCast valuation (AVM)", avm)]
    if comps:
        psf = statistics.median(c["salePrice"] / c["sqft"] for c in comps if c.get("sqft"))
        candidates.append((f"{len(comps)} comparable sales (median ${psf:,.0f}/sqft)", psf * sqft))
    table = _market_table(city)
    if table:
        candidates.append((f"regional estimate table (${table['psf']}/sqft, {city.title()})", table["psf"] * sqft))

    for source, value in candidates:
        if value is None:
            continue
        if _value_ok(value, list_price):
            return float(value), source
        warnings.append(
            f"{source} gives {_money(value)}, which is far from your list price {_money(list_price)}. "
            "Ignored it — check the address, ZIP and square footage."
        )
    warnings.append("No reliable market value found, so your list price is used as the current value.")
    return float(list_price), "your list price (no reliable market data)"


def _rent(
    list_price: float,
    sqft: int,
    beds: int,
    baths: float,
    city: str,
    rc_rent: float | None,
    warnings: list[str],
    *,
    rentcast_configured: bool = False,
) -> tuple[float, str]:
    def ratio_ok(v: float) -> bool:
        return list_price > 0 and RENT_RATIO_MIN <= v / list_price <= RENT_RATIO_MAX

    def plausible_rent(v: float | None) -> bool:
        return bool(v) and 50 <= float(v) <= 50_000

    if rentcast_configured and plausible_rent(rc_rent):
        rent = float(rc_rent)
        if list_price > 0 and not ratio_ok(rent):
            warnings.append(
                f"RentCast rent {_money(rent)}/mo is outside the usual range vs list price {_money(list_price)}; "
                "using RentCast anyway."
            )
        return rent, "RentCast rent estimate"

    if ratio_ok(rc_rent or 0):
        return float(rc_rent), "RentCast rent estimate"
    if rc_rent:
        warnings.append(f"RentCast rent {_money(rc_rent)}/mo looks wrong for this price; ignored it.")
    if rentcast_configured:
        warnings.append("RentCast rent estimate unavailable or invalid; using offline estimate.")
    table = _market_table(city)
    if table:
        est = round((sqft * table["rent_psf"] + beds * 80 + baths * 40) / 25) * 25
        if ok(est):
            return float(est), f"regional estimate table ({city.title()})"
    return float(round(list_price * RULE_OF_THUMB_RENT / 25) * 25), "rule of thumb (0.7% of price per month)"


def _neighborhood(city: str, zip_code: str) -> tuple[dict[str, Any], dict[str, str]]:
    market = rentcast.fetch_market_stats(zip_code) if zip_code else None
    table = _market_table(city)
    nb: dict[str, Any] = {"medianPrice": None, "medianRent": None, "appreciation": None, "schoolRating": None, "crimeIndex": None}
    src: dict[str, str] = {}
    if market:
        for k in ("medianPrice", "medianRent", "appreciation"):
            if market.get(k) is not None:
                nb[k] = market[k]
                src[k] = f"RentCast ZIP {zip_code}"
    if table:
        if nb["appreciation"] is None:
            nb["appreciation"] = table["appr"]
            src["appreciation"] = "regional estimate table"
        nb["schoolRating"] = table["school"]
        nb["crimeIndex"] = table["crime"]
        src["schoolRating"] = src["crimeIndex"] = "regional estimate table"
    return nb, src


def run_full_analysis(
    *,
    address: str,
    city: str,
    state: str,
    zip_code: str = "",
    property_type: str = "Single Family",
    list_price: float,
    sqft: int,
    beds: int,
    baths: float,
    gallery_urls: list[str] | None = None,
    image_rooms: list[str] | None = None,
    year_built: int | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    warnings: list[str] = []
    log: list[str] = ["[done] Property data saved"]
    gallery_urls = list(gallery_urls or [])

    # 1. Photos -> damage
    photos: list[dict] = []
    if gallery_urls and db is not None:
        photos = analyze_photos(gallery_urls, list(image_rooms or []), db)
    findings = [f for p in photos for f in p["findings"]]
    assessed = [p for p in photos if p["status"] == "assessed"]
    deal_metrics_available = deal_metrics_available_from_photos(gallery_urls, photos)
    if not gallery_urls:
        log.append("[info] No photos uploaded — damage not assessed; deal metrics withheld")
    elif not assessed:
        log.append(
            "[warning] No valid property photos assessed — deal metrics withheld; address-based comps only"
        )
    else:
        log.append(
            f"[done] Damage scan: {len(findings)} finding(s) in {len(assessed)} photo(s) using YOLO11 damage model"
        )
    for p in photos:
        n = p["index"] + 1
        if p["status"] == "not_property":
            warnings.append(f"Photo {n} does not look like a property photo — skipped.")
        elif p["status"] == "missing":
            warnings.append(f"Photo {n} file is missing on the server.")
        if p["aiNote"] and p["status"] != "missing":
            log.append(f"[info] Photo {n}: {p['aiNote']}")
        for r in p["rejectedDetections"]:
            log.append(f"[info] Photo {n}: filtered out a false \"{r['yoloClass']}\" detection — {r['reason']}")

    # 2. Market data (always — address-based comps)
    full_address = rentcast.format_full_address(address, city, state, zip_code)
    rc_value = (
        rentcast.fetch_value_and_comps(
            full_address=full_address, property_type=property_type, beds=beds, baths=baths, sqft=sqft
        )
        if rentcast.market_enabled()
        else None
    )
    comps = rentcast.normalize_comps(rc_value, subject_sqft=sqft) if rc_value else []
    if not rentcast.market_enabled():
        log.append("[info] Market data disabled in system settings")
    elif not rentcast.configured():
        log.append("[info] Comparable sales unavailable — RentCast API key not configured")
    elif rc_value is None:
        log.append("[warning] RentCast lookup failed for this address")
    else:
        log.append(f"[done] {len(comps)} comparable sale(s) from RentCast within ±{rentcast.comp_sqft_tolerance()} sqft")

    avm = rentcast.avm_price(rc_value) if rc_value else None

    rc_configured = rentcast.market_enabled() and rentcast.configured()
    rc_rent_payload = (
        rentcast.fetch_rent_avm(
            full_address=full_address, property_type=property_type, beds=beds, baths=baths, sqft=sqft
        )
        if rc_configured
        else None
    )
    rc_rent = rentcast.rent_amount(rc_rent_payload)
    rent_comps = rentcast.normalize_rent_comps(rc_rent_payload, subject_sqft=sqft)
    if rc_configured and rc_rent is None:
        log.append("[warning] RentCast rent lookup failed for this address")
    elif rent_comps:
        log.append(f"[done] {len(rent_comps)} rental comp(s) from RentCast")

    neighborhood, nb_sources = _neighborhood(city, zip_code)
    if nb_sources:
        log.append("[done] Neighborhood data: " + ", ".join(sorted(set(nb_sources.values()))))
    else:
        log.append("[info] Neighborhood data unavailable for this location")

    rent_comp_avg = rentcast.average_rent_comps(rent_comps)

    if not deal_metrics_available:
        warnings.append(
            "Deal numbers (rehab, ARV, MAO, profit, ROI, rank) are hidden until at least one "
            "valid property photo is assessed."
        )
        warnings.append(MARKET_DATA_ONLY_NOTICE)
        log.append("[info] Deal metrics withheld — upload assessable property photos to unlock")
        log.append("[info] Showing address-based market comps only (condition not verified)")

        stages = [
            "Property data saved",
            "Damage scan skipped (no assessable photos)",
            "Address-based market comps loaded",
            "Deal metrics withheld (photos required)",
            "Upload property photos to complete analysis",
        ]

        return {
            "status": "needs_photos",
            "stages": stages,
            "rehab_cost": 0.0,
            "arv": 0.0,
            "monthly_rent": 0.0,
            "profit": 0.0,
            "roi": 0.0,
            "max_offer": 0.0,
            "strategy": "",
            "rank_score": 0.0,
            "damages": findings,
            "comps": comps,
            "rent_comps": rent_comps,
            "neighborhood": neighborhood,
            "analysis_log": log,
            "photo_analyses": photos,
            "rehab_items": [],
            "valuation": {
                "dealMetricsAvailable": False,
                "marketDataOnlyNotice": MARKET_DATA_ONLY_NOTICE,
                "askingPrice": list_price,
                "rentcastAvm": avm,
                "rentcastRent": rc_rent,
                "rentCompAverage": rent_comp_avg,
                "rentCompCount": len(rent_comps),
                "neighborhoodSources": nb_sources,
            },
            "warnings": warnings,
            "image_url": pick_image(address),
        }

    # 3. Rehab (requires assessable photos)
    rehab_est = rehab.estimate(findings, sqft, photos_assessed=True)
    rehab_cost = rehab_est["total"]
    if rehab_est["note"]:
        log.append(f"[info] {rehab_est['note']}")
    log.append(
        f"[done] Rehab (spot / deal) {_money(rehab_cost)} · "
        f"full-house cosmetic {_money(rehab_est['wholeHouseCosmeticCost'])} "
        f"@ ${rehab_est['cosmeticRatePerSqft']:.2f}/sqft"
    )
    if rehab_est["localizedRehabCost"] > 0 and rehab_est["fullRefreshRehabCost"] > rehab_cost:
        log.append(f"[done] Full refresh scenario (spot + whole cosmetic) {_money(rehab_est['fullRefreshRehabCost'])}")

    as_is, value_source = _as_is_value(list_price, sqft, city, avm, comps, warnings)
    arv = float(round((as_is + rehab_est["repairs"]) / 1000) * 1000)
    log.append(f"[done] ARV {_money(arv)} = current value ({value_source}) + {_money(rehab_est['repairs'])} of repairs")

    if rent_comp_avg is not None:
        rent = rent_comp_avg
        rent_source = f"average of {len(rent_comps)} rental comp(s)"
        if rc_rent is not None and abs(rc_rent - rent) > 50:
            log.append(
                f"[info] RentCast headline rent {_money(rc_rent)}/mo; "
                f"deal rent {_money(rent)}/mo = average of comps"
            )
    else:
        rent, rent_source = _rent(
            list_price,
            sqft,
            beds,
            baths,
            city,
            rc_rent,
            warnings,
            rentcast_configured=rc_configured,
        )
    log.append(f"[done] Rent {_money(rent)}/mo from {rent_source}")

    # 4. Deal metrics
    max_offer = deal_engine.compute_max_offer(
        arv,
        rehab_cost,
        arv_rule_pct=rs.get("mao_arv_rule_pct"),
        wholesale_fee=rs.get("wholesale_fee"),
    )
    purchase_price = list_price
    if list_price > max_offer and max_offer > 0:
        warnings.append(
            f"Asking price {_money(list_price)} is above max offer {_money(max_offer)}; "
            "profit and ROI assume you pay the asking price."
        )
        log.append(
            f"[warn] Ask {_money(list_price)} > MAO {_money(max_offer)} — metrics at ask, not at MAO"
        )
    closing_pct = float(rs.get("closing_cost_pct"))
    selling_pct = float(rs.get("selling_cost_pct"))
    profit = deal_engine.compute_profit(
        arv, purchase_price, rehab_cost, selling_cost_pct=selling_pct, closing_pct=closing_pct
    )
    roi = deal_engine.compute_roi(profit, purchase_price, rehab_cost, closing_pct=closing_pct)
    strategy = deal_engine.recommend_strategy(
        roi,
        profit,
        rent,
        purchase_price,
        neighborhood["appreciation"],
        flip_min_roi=float(rs.get("flip_min_roi")),
        flip_min_profit=float(rs.get("flip_min_profit")),
    )
    sev = [{"low": 0.25, "medium": 0.55, "high": 0.85}[f["severity"]] for f in findings]
    rank = deal_engine.compute_rank_score(
        roi,
        profit,
        neighborhood["appreciation"],
        neighborhood["crimeIndex"],
        neighborhood["schoolRating"],
        max(sev) if sev else 0.2,
    )
    log.append(
        f"[done] MAO (max offer) {_money(max_offer)} = "
        f"{int(rs.get('mao_arv_rule_pct') * 100)}%×ARV - rehab - {_money(rs.get('wholesale_fee'))} wholesale fee"
    )
    log.append(f"[done] Deal metrics: profit {_money(profit)}, ROI {roi}%, strategy {strategy}")

    stages = [
        "Property data saved",
        f"Damage scan ({len(findings)} finding(s))",
        "Rehab cost itemised",
        "Market value and comps checked",
        "Deal metrics calculated",
        "Strategy recommended",
        "Report ready",
    ]

    return {
        "status": "complete",
        "stages": stages,
        "rehab_cost": rehab_cost,
        "arv": arv,
        "monthly_rent": rent,
        "profit": profit,
        "roi": roi,
        "max_offer": max_offer,
        "strategy": strategy,
        "rank_score": rank,
        "damages": findings,
        "comps": comps,
        "rent_comps": rent_comps,
        "neighborhood": neighborhood,
        "analysis_log": log,
        "photo_analyses": photos,
        "rehab_items": rehab_est["items"],
        "valuation": {
            "dealMetricsAvailable": True,
            "asIsValue": as_is,
            "asIsSource": value_source,
            "repairsValue": rehab_est["repairs"],
            "rentcastAvm": avm,
            "rentcastRent": rc_rent,
            "rentCompAverage": rent_comp_avg,
            "rentCompCount": len(rent_comps) if rent_comp_avg is not None else None,
            "rentSource": rent_source,
            "neighborhoodSources": nb_sources,
            "rehabNote": rehab_est["note"],
            "localizedRehabCost": rehab_est["localizedRehabCost"],
            "wholeHouseCosmeticCost": rehab_est["wholeHouseCosmeticCost"],
            "fullRefreshRehabCost": rehab_est["fullRefreshRehabCost"],
            "cosmeticRatePerSqft": rehab_est["cosmeticRatePerSqft"],
            "cosmeticAnnualIncreasePct": rehab_est["cosmeticAnnualIncreasePct"],
            "cosmeticBaseYear": rehab_est["cosmeticBaseYear"],
            "cosmeticBasePerSqft": rehab_est["cosmeticBasePerSqft"],
            "maoArvRulePct": rs.get("mao_arv_rule_pct"),
            "wholesaleFee": rs.get("wholesale_fee"),
            "askingPrice": list_price,
            "purchasePrice": purchase_price,
            "askingExceedsMao": list_price > max_offer and max_offer > 0,
        },
        "warnings": warnings,
        "image_url": pick_image(address),
    }
