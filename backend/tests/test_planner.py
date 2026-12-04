from datetime import date, timedelta

import pytest

from fuelweek.ingredients import INGREDIENTS
from fuelweek.planner import ReferralRequired, generate_week
from fuelweek.recipes import RECIPES_BY_ID

from .conftest import PROFILE, fake_forecast

MON = date(2026, 12, 7)


def test_week_passes_dietitian_checks(session):
    plan = generate_week(session, {**PROFILE, "goal": "maintain"}, MON, fake_forecast(MON))
    assert len(plan["days"]) == 7
    failed = [c for c in plan["checks"] if not c["ok"]]
    assert failed == [], failed


def test_low_energy_plan_reports_adg_gap_honestly(session):
    # ~1,410 kcal with 1.2 g/kg protein can't fit every minimum ADG serve: the plan must say so
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON))
    failed = {c["check"]: c for c in plan["checks"] if not c["ok"]}
    assert set(failed) <= {"ADG food group serves met on average across the week"}
    if failed:
        assert any("dietitian review" in n for n in plan["notes"])
    for g, v in plan["week"]["avg_serves"].items():
        assert v >= plan["week"]["adg_serves"][g] * 0.7, (g, v)
    for d in plan["days"]:
        assert abs(d["totals"]["kcal"] - d["targets"]["kcal"]) <= d["targets"]["kcal"] * 0.1
        for m in d["meals"]:
            for i in m["items"]:
                assert i["afcd_key"].startswith("T")


def test_training_days_get_more_energy(session):
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON))
    mon, tue = plan["days"][0], plan["days"][1]
    assert mon["training_min"] == 60 and tue["training_min"] == 0
    assert mon["targets"]["kcal"] > tue["targets"]["kcal"]


def test_hot_day_uses_no_cook_meals(session):
    hot = MON + timedelta(days=2)
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON, hot_days={hot}))
    day = plan["days"][2]
    assert day["hot"]
    for m in day["meals"]:
        if m["slot"] in ("lunch", "dinner", "breakfast"):
            assert m["no_cook"], m["name"]
    assert any("fridge" in n for n in day["notes"])


@pytest.mark.parametrize("pattern,forbidden", [("vegan", {"meat", "poultry", "fish", "shellfish", "egg", "dairy"}),
                                               ("vegetarian", {"meat", "poultry", "fish", "shellfish"})])
def test_diet_patterns(session, pattern, forbidden):
    plan = generate_week(session, {**PROFILE, "pattern": pattern}, MON, fake_forecast(MON))
    for d in plan["days"]:
        for m in d["meals"]:
            for i in m["items"]:
                assert INGREDIENTS[i["ingredient"]].animal not in forbidden


def test_allergies_are_hard_filters(session):
    plan = generate_week(session, {**PROFILE, "allergies": ["peanut", "tree_nut", "fish"]}, MON, fake_forecast(MON))
    for d in plan["days"]:
        for m in d["meals"]:
            assert not RECIPES_BY_ID[m["recipe_id"]].allergens & {"peanut", "tree_nut", "fish"}


def test_mid_week_change_keeps_earlier_days(session):
    fc = fake_forecast(MON)
    plan = generate_week(session, PROFILE, MON, fc)
    wed = (MON + timedelta(days=2)).isoformat()
    keep = {d["date"]: d for d in plan["days"] if d["date"] < wed}
    new = generate_week(session, PROFILE, MON, fc, changes={wed: {"training_min": 0, "eating_out": True}},
                        keep=keep, seed=99)
    assert new["days"][0] == plan["days"][0] and new["days"][1] == plan["days"][1]
    d = new["days"][2]
    assert d["training_min"] == 0 and d["eating_out"]
    assert all(m["slot"] != "dinner" for m in d["meals"])
    assert d["targets"]["kcal"] < plan["days"][2]["targets"]["kcal"]


def test_late_shift_moves_times(session):
    fri = (MON + timedelta(days=4)).isoformat()
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON), changes={fri: {"late_shift": True}})
    times = {m["slot"]: m["time"] for m in plan["days"][4]["meals"]}
    assert times["dinner"] == "17:00" and times["breakfast"] == "09:30"


def test_referral_blocks_plan(session):
    with pytest.raises(ReferralRequired):
        generate_week(session, {**PROFILE, "age": 16}, MON, None)


def test_male_gain_profile(session):
    male = {**PROFILE, "sex": "male", "weight_kg": 80, "height_cm": 180, "goal": "gain", "activity": "moderate"}
    plan = generate_week(session, male, MON, fake_forecast(MON))
    assert [c for c in plan["checks"] if not c["ok"]] == []
