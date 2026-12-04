"""Live checks against the real services. Run with FUELWEEK_LIVE=1 (needs internet):

    FUELWEEK_LIVE=1 pytest tests/test_live.py -v
"""
import os
from datetime import date, timedelta

import pytest

live = pytest.mark.skipif(os.environ.get("FUELWEEK_LIVE") != "1", reason="set FUELWEEK_LIVE=1")


@live
def test_open_meteo_sydney():
    from fuelweek.weather import CITIES, fetch_forecast
    body = fetch_forecast(*CITIES["Sydney"])
    assert len(body["daily"]["time"]) >= 7
    assert -10 < body["daily"]["temperature_2m_max"][0] < 50


@live
def test_open_food_facts_real_barcode():
    from fuelweek.barcode import OFF_FIELDS, off_api, product_from_off
    raw = off_api().product.get("3017620422003", fields=OFF_FIELDS)  # Nutella, a well-filled OFF entry
    p = product_from_off(raw)
    assert p and p.energy_kj > 2000


@live
def test_real_afcd_database_and_week_plan():
    """Uses data/fuelweek.db after `python -m fuelweek.data_import` has run."""
    from fuelweek.db import session_factory
    from fuelweek.planner import generate_week
    from fuelweek.weather import CITIES, forecast
    from .conftest import PROFILE
    with session_factory()() as s:
        from fuelweek.db import Food, IngredientMap
        assert s.query(Food).count() > 1000
        assert s.query(IngredientMap).count() >= 45
        start = date.today() + timedelta(days=(7 - date.today().weekday()) % 7)
        plan = generate_week(s, PROFILE, start, forecast(s, *CITIES["Sydney"]))
        failed = [c for c in plan["checks"] if not c["ok"]]
        print("checks:", plan["checks"])
        assert not [c for c in failed if c["check"].startswith(("Every nutrient", "No banned", "No day below"))]
