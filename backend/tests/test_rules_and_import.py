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
    assert lo >= round(1.2 * 72) - 1 and hi <= 1.6 * 72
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
