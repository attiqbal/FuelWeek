from datetime import date

import pytest

from fuelweek.data_import import parse_afcd
from fuelweek.db import Food
from fuelweek.rules import (Profile, banned_words, bmr, daily_targets, fluid_target_l, referral)

from .conftest import PROFILE, make_afcd_workbook


def test_parser_finds_header_and_columns(tmp_path):
    path = tmp_path / "afcd.xlsx"
    make_afcd_workbook(path)
    foods = {f["key"]: f for f in parse_afcd(str(path))}
    assert len(foods) == 49
    oats = foods["T001"]
    assert oats["name"] == "Oats, rolled, uncooked"
    assert oats["energy_kj"] == 1580 and oats["protein_g"] == 12 and oats["sodium_mg"] == 3
    assert oats["sat_fat_g"] == 1.5 and oats["fibre_g"] == 9.5
    assert foods["T042"]["per"] == "100 g"  # solids sheet wins over the per-100 mL sheet


def test_ingredients_resolve_to_right_foods(session):
    from fuelweek.db import IngredientMap
    m = {r.ingredient: session.get(Food, r.food_key).name for r in session.query(IngredientMap)}
    assert m["apple"].startswith("Apple")  # not pineapple
    assert m["orange"].startswith("Orange")  # not sweet potato, orange
    assert "grilled" in m["chicken"]


def test_mifflin_st_jeor():
    p = Profile.from_dict(PROFILE)
    assert bmr(p) == pytest.approx(10 * 72 + 6.25 * 166 - 5 * 34 - 161)


def test_targets_deficit_floor_and_protein():
    p = Profile.from_dict(PROFILE)
    t = daily_targets(p)
    maint = bmr(p) * 1.375
    assert t["kcal"] == round((maint - 550) / 10) * 10
    lo, hi = t["protein_g"]
    ref = t["protein_ref_kg"]  # BMI 26.1: adjusted weight, a little under 72 kg
    assert 69 < ref < 70
    assert lo >= round(1.2 * ref) - 1 and hi <= 1.6 * ref
    small = Profile.from_dict({**PROFILE, "weight_kg": 48, "height_cm": 150, "age": 60})
    assert daily_targets(small)["kcal"] == 1200 and daily_targets(small)["energy_floor_applied"]
    assert daily_targets(p, 60)["kcal"] - t["kcal"] == pytest.approx(230, abs=10)


def test_fluids():
    p = Profile.from_dict(PROFILE)
    assert fluid_target_l(p, 0, 20)["litres"] == 2.1
    assert fluid_target_l(p, 60, 33)["litres"] == 3.1
    assert fluid_target_l(Profile.from_dict({**PROFILE, "sex": "male"}), 0, 29)["litres"] == 2.9


def test_referral_rules():
    assert referral(Profile.from_dict(PROFILE)) == []
    assert "under 18" in referral(Profile.from_dict({**PROFILE, "age": 16}))
    assert referral(Profile.from_dict({**PROFILE, "pregnant_or_breastfeeding": True}))
    thin = Profile.from_dict({**PROFILE, "weight_kg": 49})
    assert "BMI under 18.5 and asking to lose weight" in referral(thin)


def test_banned_words():
    assert banned_words("Try this detox water to cleanse") == ["cleanse", "detox"]
    assert banned_words("Infused water: refreshing and helps you drink more") == []


# ---- real FSANZ layouts seen in AFCD Release 3 / AUSNUT 2023 (values are test values)
def _measures_book(path):
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Contents"
    wb.active.append(["Measure ID", "A numeric code for the food measure (g)"])
    ws = wb.create_sheet("AUSNUT 2023")
    ws.append(["AUSNUT 2023 - Food measures"])
    ws.append([])
    ws.append(["Survey ID", "Public food key", "Food name", "Measure ID", "Quantity", "Descriptor 1 ",
               "Descriptor 2", "Descriptor 3", "Descriptor 4 ", "Gram amount", "Volume"])
    ws.append([16502001, "T023", "Banana, cavendish, peeled, raw", 1, 1, "density", "sliced", None, None, 0.6, 1])
    ws.append([16502001, "T023", "Banana, cavendish, peeled, raw", 2, 1, "banana", "large", None, None, 145, 0])
    wb.save(path)


def test_ausnut_measures_real_layout(tmp_path):
    from fuelweek.data_import import parse_ausnut_measures
    path = tmp_path / "AUSNUT 2023 - Food measures.xlsx"
    _measures_book(path)
    assert parse_ausnut_measures(str(path)) == [
        {"ausnut_code": "16502001", "food_key": "T023", "food_name": "Banana, cavendish, peeled, raw",
         "description": "1 banana, large", "grams": 145.0}]  # density rows are g/mL, not a serving


def test_ausnut_nutrient_file_never_replaces_afcd(tmp_path):
    from openpyxl import Workbook
    from fuelweek.data_import import load
    make_afcd_workbook(tmp_path / "AFCD Release 3 - Nutrient profiles.xlsx")
    _measures_book(tmp_path / "AUSNUT 2023 - Food measures.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.append(["Survey ID", "Public food key", "Derivation", "Food name", "Energy with dietary fibre (kJ)",
               "Protein (g)"])
    for i in range(200):  # more rows than AFCD
        ws.append([i, f"A{i}", "Recipe", f"Survey food {i}", 100, 1])
    wb.save(tmp_path / "AUSNUT 2023 - Food nutrient profiles.xlsx")
    report = load(str(tmp_path), f"sqlite:///{tmp_path / 't.db'}")
    assert report["foods"] == 49 and report["measures"] == 1


def test_fetch_survives_a_dead_link(tmp_path, monkeypatch):
    import httpx
    from fuelweek import data_import as di
    real = httpx.Client

    def handler(req):
        if req.url.path.endswith("dead.xlsx"):
            return httpx.Response(404)
        if req.url.path.endswith(".xlsx"):
            return httpx.Response(200, content=b"x")
        return httpx.Response(200, text='<a href="/dead.xlsx">a</a><a href="/AFCD%20ok.xlsx">b</a>')

    monkeypatch.setattr(di.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(handler), **k))
    assert {p.split("/")[-1] for p in di.fetch(str(tmp_path))} == {"AFCD ok.xlsx"}


def test_protein_uses_adjusted_weight_above_bmi_25():
    from fuelweek.rules import protein_ref_weight
    lean = Profile.from_dict({**PROFILE, "weight_kg": 60})  # BMI 21.8: scale weight
    assert protein_ref_weight(lean) == 60
    big = Profile.from_dict({**PROFILE, "weight_kg": 110, "height_cm": 166})  # BMI 39.9
    ideal = 25 * 1.66 ** 2
    assert protein_ref_weight(big) == pytest.approx(ideal + 0.25 * (110 - ideal))
    lo, hi = daily_targets(big)["protein_g"]
    assert lo < 1.2 * 110 * 0.75  # well below the 132 g scale-weight figure
    assert lo >= round(1.2 * protein_ref_weight(big)) - 1
