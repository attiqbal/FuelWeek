from datetime import date

from fuelweek.ingredients import INGREDIENTS
from fuelweek.planner import generate_week
from fuelweek.shopping import AISLES, SHOP, out_of_date, shopping_list

from .conftest import PROFILE, fake_forecast

MON = date(2026, 12, 7)


def test_every_ingredient_has_shopping_data():
    assert set(SHOP) == set(INGREDIENTS)
    assert all(s.aisle in AISLES for s in SHOP.values())


def test_list_covers_every_gram_in_the_plan(session):
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON))
    shop = plan["shopping"]
    eaten: dict[str, float] = {}
    for d in plan["days"]:
        for m in d["meals"]:
            for it in m["items"]:
                eaten[it["ingredient"]] = eaten.get(it["ingredient"], 0) + it["grams"]
    listed: dict[str, float] = {}
    for a in shop["main"]:
        for it in a["items"]:
            listed[it["ingredient"]] = listed.get(it["ingredient"], 0) + it["grams_eaten"]
    for t in shop["top_ups"]:
        for it in t["items"]:
            listed[it["ingredient"]] = listed.get(it["ingredient"], 0) + it["grams_eaten"]
    assert set(listed) == set(eaten)
    for k, g in eaten.items():
        assert abs(listed[k] - g) <= 2, k  # rounding only
    # aisles come out in store order, each item once per shop
    order = [a["aisle"] for a in shop["main"]]
    assert order == [a for a in AISLES if a in order]


def test_fresh_food_is_never_bought_past_its_keep_time(session):
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON))
    shop = plan["shopping"]
    assert shop["shop_date"] == "2026-12-06"  # Sunday before: covers Monday breakfast
    buys = [(shop["shop_date"], it) for a in shop["main"] for it in a["items"]]
    buys += [(t["date"], it) for t in shop["top_ups"] for it in t["items"]]
    for bought, it in buys:
        age = (date.fromisoformat(it["last_used"]) - date.fromisoformat(bought)).days
        if not SHOP[it["ingredient"]].freezable:
            assert not out_of_date(it["ingredient"], age), (bought, it)
    for t in shop["top_ups"]:
        # bought the day before it is first needed, never on the day
        first_need = min(d["date"] for d in plan["days"] for m in d["meals"]
                         if m["name"] in t["items"][0]["meals"]
                         and any(i["ingredient"] == t["items"][0]["ingredient"] for i in m["items"])
                         and d["date"] > t["date"])
        assert t["date"] < first_need


def test_cooked_and_peeled_foods_are_bought_as_bought():
    plan = {"days": [{"date": "2026-12-07", "meals": [{"name": "x", "items": [
        {"ingredient": "rice_brown", "grams": 180}, {"ingredient": "chicken", "grams": 150},
        {"ingredient": "egg", "grams": 120}, {"ingredient": "chickpeas", "grams": 300}]}]}]}
    lines = {it["ingredient"]: it for a in shopping_list(plan)["main"] for it in a["items"]}
    assert lines["rice_brown"]["buy_amount"] == 80 and "dry" in lines["rice_brown"]["text"]
    assert lines["chicken"]["buy_amount"] == 200 and "raw" in lines["chicken"]["text"]
    assert lines["egg"]["text"] == "3 eggs"
    assert lines["chickpeas"]["text"] == "2 x 400 g can"
    assert lines["chicken"]["label"] == "chicken breast"  # no "cooked" next to a raw weight


def test_dried_legumes_when_afcd_food_is_not_canned():
    plan = {"days": [{"date": "2026-12-07", "meals": [{"name": "dal", "items": [
        {"ingredient": "lentils", "grams": 200, "afcd_name": "Lentil, dried, boiled, drained"}]}]}]}
    line = shopping_list(plan)["main"][0]["items"][0]
    assert line["text"] == "about 80 g dried" and "packs" not in line


def test_wraps_counted_at_a_real_wrap_weight():
    plan = {"days": [{"date": "2026-12-07", "meals": [{"name": "w", "items": [{"ingredient": "wrap", "grams": 70}]},
                                                      {"name": "w2", "items": [{"ingredient": "wrap", "grams": 65}]}]}]}
    assert shopping_list(plan)["main"][0]["items"][0]["text"] == "3 wraps"  # 135 g / 65 g, rounded up


def test_late_week_fish_is_frozen_not_topped_up():
    plan = {"days": [{"date": f"2026-12-{7 + i:02d}", "meals": [{"name": "salmon tray bake", "items": [
        {"ingredient": "salmon", "grams": 120}, {"ingredient": "spinach", "grams": 60},
        {"ingredient": "prawns", "grams": 50}]}]} for i in range(7)]}
    shop = shopping_list(plan)
    main = {it["ingredient"]: it for a in shop["main"] for it in a["items"]}
    assert main["salmon"]["grams_eaten"] == 840 and "Freeze" in main["salmon"]["note"]
    # spinach keeps 3 days from the Sunday shop (Mon-Wed); cooked prawns 2 days and are never refrozen
    tops = {(t["date"], it["ingredient"]): it["grams_eaten"] for t in shop["top_ups"] for it in t["items"]}
    assert tops == {("2026-12-08", "prawns"): 100, ("2026-12-10", "prawns"): 100, ("2026-12-12", "prawns"): 50,
                    ("2026-12-09", "spinach"): 180, ("2026-12-12", "spinach"): 60}
    assert main["prawns"]["grams_eaten"] == 100 and "note" not in main["prawns"]


def _late_uses(plan):
    return sum(1 for i, d in enumerate(plan["days"]) for m in d["meals"] for it in m["items"]
               if not SHOP[it["ingredient"]].freezable and out_of_date(it["ingredient"], i + 1))


def test_planner_puts_delicate_food_early(session, monkeypatch):
    import fuelweek.planner as pl
    prof = {**PROFILE, "goal": "maintain"}
    with_ladder = pl.generate_week(session, prof, MON, fake_forecast(MON))
    monkeypatch.setattr(pl, "FRESHNESS_WEIGHT", 0.0)
    without = pl.generate_week(session, prof, MON, fake_forecast(MON))
    assert _late_uses(with_ladder) < _late_uses(without) * 0.7
    assert [c for c in with_ladder["checks"] if not c["ok"]] == []
