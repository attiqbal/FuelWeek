"""Test fixtures.

Unit tests run on a small workbook laid out like the FSANZ AFCD nutrient file (title rows,
then a header row with "Public Food Key"). Its numbers are rounded test values, NOT the AFCD
data: the real import is exercised by tests/test_live.py (FUELWEEK_LIVE=1) against FSANZ.
"""
import os
from datetime import date, timedelta

import pytest
from openpyxl import Workbook

HEADER = ["Public Food Key", "Classification", "Derivation", "Food Name",
          "Energy with dietary fibre, equated \n(kJ)", "Moisture (water) \n(g)", "Protein \n(g)",
          "Fat, total \n(g)", "Total dietary fibre \n(g)", "Available carbohydrate, with sugar alcohols \n(g)",
          "Total sugars (g)", "Sodium (Na) \n(mg)", "Total saturated fatty acids, equated (g)"]

# key, name, kJ, protein, fat, fibre, carb, sugars, sodium, satfat (per 100 g, test values)
FOODS = [
    ("T001", "Oats, rolled, uncooked", 1580, 12, 8.5, 9.5, 58, 1, 3, 1.5),
    ("T002", "Bread, wholemeal, commercial", 1010, 10, 3, 6.5, 39, 3, 400, 0.6),
    ("T003", "Bread, wrap, wholemeal", 1200, 9, 5, 5, 45, 3, 450, 1),
    ("T004", "Rice, brown, boiled, no added salt", 600, 3, 1, 1.5, 31, 0.3, 2, 0.2),
    ("T005", "Rice, white, boiled, no added salt", 580, 2.5, 0.3, 0.5, 31, 0, 2, 0.1),
    ("T006", "Pasta, white wheat, boiled, no added salt", 620, 5, 0.8, 1.8, 29, 0.5, 2, 0.2),
    ("T007", "Quinoa, boiled, no added salt", 520, 4.4, 1.9, 2.8, 20, 0.9, 7, 0.2),
    ("T008", "Broccoli, boiled, no added fat", 130, 3.5, 0.4, 3.3, 1.5, 1.2, 10, 0.1),
    ("T009", "Carrot, mature, peeled, raw", 140, 0.8, 0.2, 3, 6, 5, 40, 0),
    ("T010", "Spinach, english, raw", 90, 2.5, 0.3, 2.5, 0.6, 0.4, 50, 0),
    ("T011", "Lettuce, iceberg, raw", 50, 0.8, 0.1, 1.2, 1.7, 1.7, 8, 0),
    ("T012", "Tomato, common, raw", 80, 0.9, 0.2, 1.5, 3, 2.7, 5, 0),
    ("T013", "Tomato, canned, whole, no added salt", 90, 1, 0.2, 1.3, 3.5, 3.4, 15, 0),
    ("T014", "Cucumber, Lebanese, unpeeled, raw", 50, 0.6, 0.1, 0.7, 2, 1.8, 3, 0),
    ("T015", "Capsicum, red, raw", 120, 1, 0.3, 1.6, 5, 5, 3, 0),
    ("T016", "Zucchini, green skin, raw", 70, 1.5, 0.3, 1.1, 2, 1.8, 2, 0),
    ("T017", "Sweet corn, kernels, frozen, boiled", 380, 3, 1.5, 3.5, 17, 4, 5, 0.2),
    ("T018", "Onion, brown, peeled, raw", 130, 1.3, 0.1, 1.7, 5.5, 4, 5, 0),
    ("T019", "Sweet potato, orange, peeled, baked", 380, 2, 0.1, 3.3, 18, 7, 40, 0),
    ("T020", "Potato, white skin, peeled, boiled", 290, 2, 0.1, 1.6, 14, 0.4, 5, 0),
    ("T021", "Mixed vegetables, frozen, boiled", 230, 3, 0.4, 4, 8, 3, 30, 0.1),
    ("T022", "Peas, green, frozen, boiled", 290, 5.5, 0.4, 5.8, 8, 3, 5, 0.1),
    ("T023", "Banana, cavendish, peeled, raw", 380, 1.3, 0.3, 2.4, 20, 15, 1, 0.1),
    ("T024", "Strawberry, raw", 110, 0.7, 0.2, 2.2, 3.7, 3.7, 9, 0),
    ("T025", "Blueberry, raw", 240, 0.6, 0.3, 2.4, 12, 12, 1, 0),
    ("T026", "Mango, peeled, raw", 270, 0.8, 0.3, 1.6, 13, 13, 1, 0.1),
    ("T027", "Apple, red skin, unpeeled, raw", 230, 0.3, 0.2, 2.3, 12, 11, 1, 0),
    ("T028", "Orange, peeled, raw", 180, 1, 0.2, 2.2, 8, 8, 1, 0),
    ("T029", "Watermelon, peeled, raw", 110, 0.5, 0.2, 0.5, 6, 6, 3, 0),
    ("T030", "Egg, chicken, whole, hard-boiled", 590, 13, 10, 0, 0.3, 0.3, 130, 3),
    ("T031", "Chicken, breast, lean flesh, grilled, no added fat", 650, 31, 3.5, 0, 0, 0, 60, 1),
    ("T032", "Beef, rump steak, lean, grilled, no added fat", 680, 31, 4.5, 0, 0, 0, 55, 1.8),
    ("T033", "Beef, mince, lean, cooked, no added fat", 800, 28, 9, 0, 0, 0, 70, 3.8),
    ("T034", "Salmon, atlantic, fillet, baked, no added fat", 870, 25, 13, 0, 0, 0, 55, 2.8),
    ("T035", "Tuna, canned in brine, drained", 450, 25, 1, 0, 0, 0, 320, 0.3),
    ("T036", "Prawn, king, cooked", 420, 23, 1, 0, 0, 0, 380, 0.2),
    ("T037", "Tofu, firm, as purchased", 560, 13, 8, 1, 1, 0.5, 10, 1.2),
    ("T038", "Chickpea, canned, drained", 500, 6.5, 2, 5.5, 14, 0.5, 220, 0.3),
    ("T039", "Lentil, canned, drained", 360, 6, 0.6, 3.5, 11, 0.5, 220, 0.1),
    ("T040", "Almond, with skin, raw", 2450, 20, 53, 9, 5, 4.5, 1, 4),
    ("T041", "Peanut butter, smooth, no added salt", 2580, 25, 52, 8, 11, 6, 5, 9),
    ("T042", "Milk, cow, fluid, reduced fat (1%)", 200, 3.6, 1.2, 0, 5, 5, 45, 0.8),
    ("T043", "Yoghurt, greek style, natural", 520, 5.5, 9, 0, 5, 5, 45, 6),
    ("T044", "Cheese, cheddar, reduced fat", 1300, 31, 24, 0, 0, 0, 650, 15),
    ("T045", "Cheese, feta", 1150, 17, 22, 0, 0, 0, 1100, 14),
    ("T046", "Oil, olive", 3700, 0, 100, 0, 0, 0, 0, 14),
    ("T047", "Avocado, raw", 870, 1.8, 21, 2.5, 0.4, 0.4, 3, 4.6),
    ("T048", "Dip, hummus", 1100, 7, 20, 5, 9, 1, 400, 2.5),
    ("T049", "Pineapple, raw", 200, 0.9, 0.1, 1.4, 10, 10, 1, 0),
]


def make_afcd_workbook(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "All solids & liquids per 100g"
    ws.append(["Australian Food Composition Database - Release 2 (test layout)"])
    ws.append([])
    ws.append(HEADER)
    for key, name, kj, prot, fat, fib, carb, sug, na, sat in FOODS:
        ws.append([key, "13", "Analysed", name, kj, None, prot, fat, fib, carb, sug, na, sat])
    liq = wb.create_sheet("Liquids only per 100mL")
    liq.append(HEADER)
    liq.append(["T042", "19", "Analysed", "Milk, cow, fluid, reduced fat (1%)", 206, None, 3.7, 1.2, 0, 5.2,
                5.2, 46, 0.8])
    wb.save(path)


@pytest.fixture()
def db_url(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    make_afcd_workbook(raw / "AFCD Release 2 - Nutrient file.xlsx")
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    from fuelweek.data_import import load
    report = load(str(raw), url)
    assert report["unresolved"] == [], report
    return url


@pytest.fixture()
def session(db_url):
    from fuelweek.db import session_factory
    with session_factory(db_url)() as s:
        yield s


def fake_forecast(start: date, hot_days=(), base=24.0):
    days = {}
    for i in range(16):
        d = start + timedelta(days=i)
        days[d.isoformat()] = {"max_c": 35.0 if d in hot_days else base, "min_c": 16.0, "rain_pct": 10, "uv": 9}
    return {"source": "test", "days": days}


PROFILE = {"sex": "female", "age": 34, "height_cm": 166, "weight_kg": 72, "activity": "light", "goal": "lose",
           "pattern": "omnivore", "allergies": [], "training": {"mon": 60, "wed": 45, "sat": 60},
           "city": "Sydney"}
