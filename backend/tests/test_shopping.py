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


def test_one_wrap_per_wrap_meal_and_no_extra_can_for_a_little_more():
    plan = {"days": [{"date": "2026-12-07", "meals": [{"name": "w", "items": [{"ingredient": "wrap", "grams": 75}]},
                                                      {"name": "w2", "items": [{"ingredient": "wrap", "grams": 65}]},
                                                      {"name": "t", "items": [{"ingredient": "tuna_canned", "grams": 145}]}]}]}
    lines = {it["ingredient"]: it for a in shopping_list(plan)["main"] for it in a["items"]}
    assert lines["wrap"]["text"] == "2 wraps"
    assert lines["tuna_canned"]["text"] == "1 x 185 g can"  # 145 g drained is within 15% of one can


def test_late_week_fish_is_frozen_not_topped_up():
    plan = {"days": [{"date": f"2026-12-{7 + i:02d}", "meals": [{"name": "salmon tray bake", "items": [
        {"ingredient": "salmon", "grams": 120}, {"ingredient": "spinach", "grams": 60},
        {"ingredient": "prawns", "grams": 50}]}]} for i in range(7)]}
    shop = shopping_list(plan)
    main = {it["ingredient"]: it for a in shop["main"] for it in a["items"]}
    assert main["salmon"]["grams_eaten"] == 840 and "Freeze" in main["salmon"]["note"]
    # cooked prawns keep 2 days and are never refrozen, so they set 3 trips (Tue, Thu, Sat);
    # spinach (3 days) shares those trips instead of adding its own
    tops = {(t["date"], it["ingredient"]): it["grams_eaten"] for t in shop["top_ups"] for it in t["items"]}
    assert tops == {("2026-12-08", "prawns"): 100, ("2026-12-10", "prawns"): 100, ("2026-12-12", "prawns"): 50,
                    ("2026-12-08", "spinach"): 60, ("2026-12-10", "spinach"): 120, ("2026-12-12", "spinach"): 60}
    assert main["prawns"]["grams_eaten"] == 100 and "note" not in main["prawns"]


def test_top_ups_use_the_fewest_trips(session):
    plan = generate_week(session, PROFILE, MON, fake_forecast(MON))
    shop = plan["shopping"]
    # a 7-day week with 2- to 5-day foods never needs more than 2 top-up trips
    assert len(shop["top_ups"]) <= 2, [t["date"] for t in shop["top_ups"]]


def test_shared_trips_for_different_foods():
    days = []
    for i, ing in enumerate(["salmon", "spinach", "spinach", "strawberry", "strawberry", "mango", "avocado"]):
        days.append({"date": f"2026-12-{7 + i:02d}", "meals": [{"name": f"m{i}", "items": [{"ingredient": ing, "grams": 100}]}]})
    shop = shopping_list({"days": days})
    # strawberries Thu/Fri (keep 3), mango Sat (4), avocado Sun (4) fit in one trip
    assert len(shop["top_ups"]) == 1
    assert {it["ingredient"] for it in shop["top_ups"][0]["items"]} == {"strawberry", "mango", "avocado"}
