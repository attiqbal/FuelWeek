"""Barcode lookup. Order (dietitian rules 1.3): the product's own label first (entered by the
user and stored as verified), then Open Food Facts as an unverified fallback."""
from __future__ import annotations

from openfoodfacts import API

from .db import Product
from .rules import KJ_PER_KCAL

OFF_FIELDS = ["code", "product_name", "product_name_en", "brands", "nutriments", "serving_quantity",
              "countries_tags"]
OFF_LABEL = "from Open Food Facts, unverified"
_api = None


def off_api():
    global _api
    if _api is None:
        _api = API(user_agent="Fuelweek/0.1 (diet app prototype)", country="au", timeout=15)
    return _api


def _n(nut: dict, key: str):
    v = nut.get(key)
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def product_from_off(raw: dict) -> Product | None:
    nut = raw.get("nutriments") or {}
    kj = _n(nut, "energy-kj_100g")
    if kj is None and _n(nut, "energy-kcal_100g") is not None:
        kj = _n(nut, "energy-kcal_100g") * KJ_PER_KCAL
    if kj is None and _n(nut, "energy_100g") is not None:  # OFF stores energy_100g in kJ
        kj = _n(nut, "energy_100g")
    name = raw.get("product_name_en") or raw.get("product_name")
    if not name or kj is None:
        return None
    sodium = _n(nut, "sodium_100g")
    serving = raw.get("serving_quantity")
    try:
        serving = float(serving) if serving not in (None, "") else None
    except (TypeError, ValueError):
        serving = None
    return Product(barcode=str(raw.get("code")), name=name, brand=raw.get("brands"), source="Open Food Facts",
                   verified=False, serving_g=serving, energy_kj=round(kj, 1),
                   protein_g=_n(nut, "proteins_100g"), fat_g=_n(nut, "fat_100g"),
                   sat_fat_g=_n(nut, "saturated-fat_100g"), carb_g=_n(nut, "carbohydrates_100g"),
                   sugars_g=_n(nut, "sugars_100g"), fibre_g=_n(nut, "fiber_100g"),
                   sodium_mg=round(sodium * 1000, 1) if sodium is not None else None)


def lookup(session, code: str, fetch=None) -> Product | None:
    code = code.strip()
    existing = session.get(Product, code)
    if existing:
        return existing
    fetch = fetch or (lambda c: off_api().product.get(c, fields=OFF_FIELDS))
    raw = fetch(code)
    if not raw:
        return None
    raw.setdefault("code", code)
    prod = product_from_off(raw)
    if prod is None:
        return None
    session.add(prod)
    session.commit()
    return prod


def source_label(p: Product) -> str:
    return "label (entered from pack)" if p.verified else OFF_LABEL
