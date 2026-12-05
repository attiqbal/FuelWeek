"""The household shopping list end to end through the HTTP API, on the test AFCD workbook."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from fuelweek import shoplist as sl
from fuelweek.shopping import shopping_list

from .conftest import PROFILE, fake_forecast

MON = date(2026, 12, 7)


@pytest.fixture()
def client(db_url, monkeypatch):
    from fuelweek import api, weather
    monkeypatch.setattr(weather, "forecast", lambda s, lat, lon, **k: fake_forecast(MON))
    return TestClient(api.app)


def _user(client, plus=True, **over):
    tok = {"X-Token": client.post("/users", json={**PROFILE, **over}).json()["token"]}
    if plus:
        client.post("/me/plus", headers=tok)
    return tok


def _items(lst, checked=None):
    out = [i for t in lst["trips"] for a in t["aisles"] for i in a["items"]]
    return [i for i in out if checked is None or i["checked"] == checked]


def _by_ing(lst, trip_main=True):
    return {i["ingredient"]: i for t in lst["trips"] if t["main"] == trip_main for a in t["aisles"] for i in a["items"]
            if i["ingredient"]}


def _ops(client, tok, lst, *ops):
    r = client.post(f"/lists/{lst['id']}/ops", headers=tok, json={"ops": list(ops)})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ parsing
@pytest.mark.parametrize("text,name,qty,unit", [
    ("2 kg chicken", "chicken", 2000, "g"), ("chicken 2kg", "chicken", 2000, "g"), ("1.5L milk", "milk", 1500, "mL"),
    ("3 apples", "apples", 3, "item"), ("apples x3", "apples", 3, "item"), ("a dozen eggs", "eggs", 12, "item"),
    ("2 x 400g cans tomatoes", "cans tomatoes", 800, "g"), ("dishwashing liquid", "dishwashing liquid", None, None),
    ("500 g lean beef mince", "lean beef mince", 500, "g"), ("milk 2 litres", "milk", 2000, "mL"),
])
def test_parse_entry(text, name, qty, unit):
    e = sl.parse_entry(text)
    assert (e["name"], e["qty"], e["unit"]) == (name, qty, unit)


@pytest.mark.parametrize("name,ing", [
    ("chicken", "chicken"), ("free range chicken breast", "chicken"), ("eggs", "egg"), ("brown rice", "rice_brown"),
    ("milk", "milk"), ("almond milk", None), ("chicken stock", None), ("cans tomatoes", "tomato_canned"),
    ("peanut butter", "peanut_butter"), ("butter", None), ("lean beef mince", "beef_mince"), ("toilet paper", None),
])
def test_match_ingredient(name, ing):
    assert sl.match_ingredient(name) == ing


def test_rice_means_the_rice_already_on_the_list():
    assert sl.match_ingredient("rice", {"rice_brown"}) == "rice_brown"


@pytest.mark.parametrize("name,aisle", [("toilet paper", "Household"), ("toothpaste", "Health and beauty"),
                                        ("sparkling water", "Drinks"), ("lemons", "Fruit and veg"), ("xyz", "Other")])
def test_guess_aisle(name, aisle):
    assert sl.guess_aisle(name) == aisle


# ------------------------------------------------------------------ pantry in the list maths
def test_pantry_comes_off_the_list_earliest_meal_first():
    plan = {"days": [{"date": f"2026-12-{7 + i:02d}", "meals": [{"name": f"m{i}", "items": [
        {"ingredient": "rice_brown", "grams": 200}, {"ingredient": "olive_oil", "grams": 10},
        {"ingredient": "wrap", "grams": 75}]}]} for i in range(3)]}
    # 120 g dry rice covers 300 g cooked (factor 0.4): Mon and half of Tue
    have = [{"id": 1, "ingredient": "rice_brown", "amount": 120}, {"id": 2, "ingredient": "wrap", "amount": 65 * 1.5}]
    out = shopping_list(plan, have=have, staples={"olive_oil"})
    lines = {i["ingredient"]: i for a in out["main"] for i in a["items"]}
    assert lines["rice_brown"]["grams_eaten"] == 300  # 600 eaten - 300 covered
    assert lines["wrap"]["text"] == "2 wraps"  # 1.5 wraps in the pantry covers one whole wrap meal
    assert "olive_oil" not in lines and out["staples"][0]["ingredient"] == "olive_oil"
    assert {u["id"] for u in out["pantry_used"]} == {1, 2}
    assert {p["ingredient"] for p in out["from_pantry"]} == {"rice_brown", "wrap"}


def test_pantry_only_counts_between_its_dates():
    plan = {"days": [{"date": d, "meals": [{"name": "x", "items": [{"ingredient": "oats", "grams": 40}]}]}
                     for d in ("2026-12-07", "2026-12-14")]}
    have = [{"id": 1, "ingredient": "oats", "amount": 500, "from": "2026-12-14"}]
    out = shopping_list(plan, "2026-12-07", have=have)
    assert out["main"][0]["items"][0]["grams_eaten"] == 40  # the 14th is covered, the 7th isn't


# ------------------------------------------------------------------ the household list through the API
def test_list_matches_the_plan_and_is_free_for_own_items(client):
    tok = _user(client)
    plan = client.post("/plans", headers=tok, json={"start": MON.isoformat()}).json()
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert lst["shop_date"] == "2026-12-06" and lst["planned_by"] == 1
    # same lines, amounts and trips as the plan's own shopping list
    want = {(i["ingredient"], "main"): i["text"] for a in plan["shopping"]["main"] for i in a["items"]}
    want |= {(i["ingredient"], t["date"]): i["text"] for t in plan["shopping"]["top_ups"] for i in t["items"]}
    got = {(i["ingredient"], "main" if t["main"] else t["date"]): i["text"]
           for t in lst["trips"] for a in t["aisles"] for i in a["items"]}
    assert got == want
    for i in _items(lst):
        assert set(i["links"]) == {"woolworths", "coles"}
        assert i["links"]["woolworths"].startswith("https://www.woolworths.com.au/shop/search/products?searchTerm=")
    # a free user (no plan) still has a list for their own items
    free = _user(client, plus=False)
    fl = client.get("/lists/current", headers=free, params={"week": MON.isoformat()}).json()
    assert fl["trips"] == [] and fl["planned_by"] == 0
    r = _ops(client, free, fl, {"op_id": "f1", "type": "add", "text": "toilet paper"})
    assert _items(r["list"])[0]["aisle"] == "Household"


def test_own_items_merge_with_plan_lines_and_each_other(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    before = _by_ing(lst)
    ing = next(k for k in ("chicken", "milk", "oats", "egg") if k in before)
    add = {"chicken": "500 g chicken breast", "milk": "1 L milk", "oats": "500g rolled oats", "egg": "6 eggs"}[ing]
    r = _ops(client, tok, lst, {"op_id": "a1", "type": "add", "text": add},
             {"op_id": "a2", "type": "add", "text": "dishwashing liquid"},
             {"op_id": "a3", "type": "add", "text": "2 dishwashing liquid"},
             {"op_id": "a4", "type": "add", "text": "Sparkling water 2L"})
    after = _by_ing(r["list"])
    assert after[ing]["id"] == before[ing]["id"] and after[ing]["edited"]
    assert after[ing]["text"] != before[ing]["text"]  # amount grew, still one line
    own = {i["label"]: i for i in _items(r["list"]) if i["kind"] == "own"}
    assert own["Dishwashing liquid"]["text"] == "3" and own["Dishwashing liquid"]["aisle"] == "Household"
    assert own["Sparkling water"]["text"] == "2 L" and own["Sparkling water"]["aisle"] == "Drinks"
    assert all(r["ok"] for r in r["results"])


def test_household_shares_one_list_and_sees_ticks(client):
    a = _user(client)
    b = _user(client, sex="male", weight_kg=85, height_cm=180)
    code = client.get("/household", headers=a).json()["invite_code"]
    assert client.post("/household/join", headers=b, json={"code": "nope99"}).status_code == 404
    hh = client.post("/household/join", headers=b, json={"code": code.lower()}).json()
    assert len(hh["members"]) == 2
    client.put("/household", headers=a, json={"name": "Atif"})
    pa = client.post("/plans", headers=a, json={"start": MON.isoformat()}).json()
    la = client.get("/lists/current", headers=a, params={"week": MON.isoformat()}).json()
    pb = client.post("/plans", headers=b, json={"start": MON.isoformat()}).json()
    lb = client.get("/lists/current", headers=b, params={"week": MON.isoformat()}).json()
    assert lb["id"] == la["id"] and lb["planned_by"] == 2 and lb["version"] > la["version"]
    # both plans are in the one list: every gram of both weeks
    both = shopping_list({"days": sorted(pa["days"] + pb["days"], key=lambda d: d["date"])})
    assert {i["ingredient"] for t in lb["trips"] for a_ in t["aisles"] for i in a_["items"]} == \
        {i["ingredient"] for a_ in both["main"] for i in a_["items"]} | \
        {i["ingredient"] for t in both["top_ups"] for i in t["items"]}
    first = _items(lb)[0]
    _ops(client, a, lb, {"op_id": "t1", "type": "check", "item_id": first["id"]})
    seen = client.get("/lists/current", headers=b, params={"week": MON.isoformat(), "since": lb["version"]}).json()
    mine = next(i for i in _items(seen) if i["id"] == first["id"])
    assert mine["checked"] and mine["checked_by"] == "Atif"
    same = client.get("/lists/current", headers=b, params={"week": MON.isoformat(), "since": seen["version"]}).json()
    assert same == {"unchanged": True, "version": seen["version"]}


def test_offline_queue_replays_safely(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    it = _items(lst)[0]
    ops = [{"op_id": "p1", "type": "check", "item_id": it["id"]}, {"op_id": "p2", "type": "add", "text": "2 lemons"},
           {"op_id": "p3", "type": "check", "item_id": 999999}]
    r1 = _ops(client, tok, lst, *ops)
    assert [x["ok"] for x in r1["results"]] == [True, True, False]
    r2 = _ops(client, tok, lst, *ops)  # the phone didn't hear back and sends the queue again
    assert all(x.get("duplicate") for x in r2["results"])
    assert sum(1 for i in _items(r2["list"]) if i["label"] == "Lemons") == 1
    assert next(i for i in _items(r2["list"]) if i["label"] == "Lemons")["text"] == "2"


def test_edits_and_ticks_survive_a_replan(client):
    tok = _user(client)
    plan = client.post("/plans", headers=tok, json={"start": MON.isoformat()}).json()
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    items = _items(lst)
    a, b, c = items[0], items[1], items[2]
    _ops(client, tok, lst, {"op_id": "e1", "type": "check", "item_id": a["id"]},
         {"op_id": "e2", "type": "edit", "item_id": b["id"], "note": "the big bag", "aisle": "Other"},
         {"op_id": "e3", "type": "remove", "item_id": c["id"]},
         {"op_id": "e4", "type": "add", "text": "toothpaste"})
    client.post(f"/plans/{plan['id']}/changes", headers=tok, json={"day": "2026-12-09", "kind": "eating_out"})
    new = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert new["version"] > lst["version"]
    allv = {i["id"]: i for i in _items(new) + new["removed"]}
    assert allv[a["id"]]["checked"]
    if b["id"] in allv:
        assert allv[b["id"]]["user_note"] == "the big bag" and allv[b["id"]]["aisle"] == "Other"
    if c["id"] in allv:
        assert allv[c["id"]]["removed"]
    assert any(i["label"] == "Toothpaste" for i in _items(new))


def test_more_needed_after_a_replan_gets_its_own_line(client, session):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    it = next(i for i in _items(lst) if i["ingredient"] and i["kind"] == "plan" and not i["packs"])
    _ops(client, tok, lst, {"op_id": "m1", "type": "check", "item_id": it["id"]})
    # simulate a plan that now needs double: rebuild with the bought line short by half
    from fuelweek.db import ListItem
    row = session.get(ListItem, it["id"])
    session.expire_all()
    row = session.get(ListItem, it["id"])
    row.bought_need = row.need / 2
    session.commit()
    h = session.get(sl.Household, client.get("/household", headers=tok).json()["id"])
    lst_row = session.get(sl.ShoppingList, lst["id"])
    sl.rebuild(session, h, lst_row, sl._plans_for(session, h, MON), {"force": 1})
    session.expire_all()
    data = sl.list_json(session, h, session.get(sl.ShoppingList, lst["id"]))
    more = [i for i in _items(data) if i["label"].endswith("(more, plan changed)")]
    assert len(more) == 1 and more[0]["ingredient"] == it["ingredient"] and not more[0]["checked"]


def test_already_have_it_moves_to_pantry_and_staples_drop_off(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    lines = _by_ing(lst)
    target = next(i for k, i in lines.items() if k != "olive_oil")
    r = _ops(client, tok, lst, {"op_id": "h1", "type": "have", "item_id": target["id"]})
    assert target["ingredient"] not in _by_ing(r["list"])
    assert any(p["ingredient"] == target["ingredient"] for p in r["list"]["from_pantry"])
    pantry = client.get("/pantry", headers=tok).json()
    p = next(x for x in pantry["items"] if x["ingredient"] == target["ingredient"])
    assert p["planned"] and p["planned"] == pytest.approx(p["amount"], rel=0.01)
    # olive oil as a staple: never listed, shown as assumed
    client.post("/pantry", headers=tok, json={"text": "olive oil", "staple": True})
    lst2 = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    if "olive_oil" in lines:
        assert "olive_oil" not in _by_ing(lst2) and lst2["staples"][0]["ingredient"] == "olive_oil"
    # deleting the pantry entry puts the line back
    client.delete(f"/pantry/{p['id']}", headers=tok)
    lst3 = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert target["ingredient"] in _by_ing(lst3)


def test_bigger_pack_goes_to_pantry_for_next_week(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    shelf = next((i for k, i in _by_ing(lst).items() if k in ("rice_brown", "rice_white", "pasta", "quinoa", "oats")), None)
    assert shelf, "the test plan always has a grain"
    r = _ops(client, tok, lst, {"op_id": "b1", "type": "check", "item_id": shelf["id"], "bought": "5 kg"})
    left = r["results"][0]["leftover"]
    assert left and left["pantry_id"]
    nxt = MON + timedelta(days=7)
    p = next(x for x in client.get("/pantry", headers=tok).json()["items"] if x["id"] == left["pantry_id"])
    assert p["available_from"] == nxt.isoformat() and p["source"] == "leftover"
    # it doesn't shrink this week's list...
    same = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert _by_ing(same)[shelf["ingredient"]]["text"] == shelf["text"]
    # ...but next week's plan uses it first
    client.post("/plans", headers=tok, json={"start": nxt.isoformat()})
    nl = client.get("/lists/current", headers=tok, params={"week": nxt.isoformat()}).json()
    assert any(x["ingredient"] == shelf["ingredient"] for x in nl["from_pantry"])
    # unticking takes the leftover back out
    _ops(client, tok, same, {"op_id": "b2", "type": "check", "item_id": shelf["id"], "checked": False})
    assert all(x["id"] != left["pantry_id"] for x in client.get("/pantry", headers=tok).json()["items"])
    # fresh food that won't keep a week doesn't become a leftover
    fresh = next((i for i in _items(same) if i["keeps_days"] and i["keeps_days"] <= 5 and not i["checked"]), None)
    if fresh:
        r = _ops(client, tok, same, {"op_id": "b3", "type": "check", "item_id": fresh["id"], "bought": "5 kg"})
        assert r["results"][0]["leftover"] is None


def test_planned_pantry_use_is_taken_off_after_the_week(client, session):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    client.post("/pantry", headers=tok, json={"text": "5 kg brown rice"})
    client.post("/pantry", headers=tok, json={"text": "5 kg white rice"})
    client.post("/pantry", headers=tok, json={"text": "5 kg pasta"})
    client.get("/lists/current", headers=tok, params={"week": MON.isoformat()})
    h = session.get(sl.Household, client.get("/household", headers=tok).json()["id"])
    used = {p["ingredient"]: p for p in sl.pantry_json(session, h, MON)["items"] if p["planned"]}
    assert used
    after = {p["ingredient"]: p for p in sl.pantry_json(session, h, MON + timedelta(days=8))["items"]}
    for ing, p in used.items():
        assert after[ing]["amount"] == pytest.approx(p["amount"] - p["planned"], abs=0.2)
        assert not after[ing]["planned"]


def test_prices_text_export_and_share_link(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    it = _items(lst)[0]
    r = _ops(client, tok, lst, {"op_id": "c1", "type": "price", "item_id": it["id"], "cents": 450},
             {"op_id": "c2", "type": "add", "text": "toothpaste"})
    tp = next(i for i in _items(r["list"]) if i["label"] == "Toothpaste")
    r = _ops(client, tok, r["list"], {"op_id": "c3", "type": "price", "item_id": tp["id"], "cents": 399})
    assert r["list"]["cost"]["cents"] == 849 and r["list"]["cost"]["priced"] == 2
    # the price is remembered per food: next week the same food is estimated from it
    client.put("/household", headers=tok, json={"store": "coles"})
    again = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert next(i for i in _items(again) if i["id"] == it["id"])["price"]["other_store"]

    txt = client.get(f"/lists/{lst['id']}/text", headers=tok).text
    assert txt.startswith("Shopping list, week of 2026-12-07") and "== Main shop 2026-12-06 ==" in txt
    assert f"☐ {it['label']}" in txt and "Toothpaste" in txt

    share = client.post(f"/lists/{lst['id']}/share", headers=tok).json()
    page = client.get(share["path"])
    assert page.status_code == 200 and "Shopping list" in page.text
    data = client.get(share["path"] + "/data").json()
    assert "share_token" not in data and data["id"] == lst["id"]
    r = client.post(share["path"] + "/ops", json={"op_id": "w1", "type": "check", "item_id": it["id"], "checked": True})
    assert r.json()["results"][0]["ok"]
    mine = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    assert next(i for i in _items(mine) if i["id"] == it["id"])["checked"]
    # the link can't change prices or remove things
    assert client.post(share["path"] + "/ops", json={"type": "remove", "item_id": it["id"]}).status_code == 422
    # a new link stops the old one
    new = client.post(f"/lists/{lst['id']}/share", headers=tok, params={"reset": True}).json()
    assert new["token"] != share["token"] and client.get(share["path"] + "/data").status_code == 404
    client.delete(f"/lists/{lst['id']}/share", headers=tok)
    assert client.get(new["path"]).status_code == 404


def test_other_households_cant_touch_a_list(client):
    a, b = _user(client), _user(client)
    client.post("/plans", headers=a, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=a, params={"week": MON.isoformat()}).json()
    assert client.post(f"/lists/{lst['id']}/ops", headers=b, json={"ops": []}).status_code == 404
    assert client.get(f"/lists/{lst['id']}/text", headers=b).status_code == 404
    pid = client.post("/pantry", headers=a, json={"text": "1 kg oats"}).json()["items"][0]["id"]
    assert client.delete(f"/pantry/{pid}", headers=b).status_code == 404


def test_aisle_order_per_store(client):
    tok = _user(client)
    order = ["Pantry", "Fruit and veg"]
    h = client.put("/household", headers=tok, json={"store": "aldi", "aisles": order}).json()
    assert h["aisles"][:2] == order and len(h["aisles"]) == len(sl.ALL_AISLES)
    h = client.put("/household", headers=tok, json={"store": "coles"}).json()
    assert h["aisles"][0] == "Fruit and veg"  # coles still has the default order
    assert client.put("/household", headers=tok, json={"aisles": ["Moon"]}).status_code == 422


def test_dried_legumes_have_no_can_size(session):
    """Real AFCD resolves lentils to dried: the list must say grams dried, never '1 x None'."""
    plan = {"days": [{"date": "2026-12-07", "meals": [{"name": "dal", "items": [
        {"ingredient": "lentils", "grams": 350, "afcd_name": "Lentil, dried, boiled, drained"}]}]}]}
    ln = shopping_list(plan)["main"][0]["items"][0]
    it = sl.ListItem(kind="plan", extra=0, extra_texts=[])
    sl._fill(it, {**ln, "trip": "2026-12-06"}, ln["grams_eaten"] * ln["buy_factor"], "g")
    assert sl.line_text(it) == "about 140 g dried" and it.pack_g is None
    canned = {"days": [{"date": "2026-12-07", "meals": [{"name": "x", "items": [
        {"ingredient": "lentils", "grams": 300, "afcd_name": "Lentil, canned, drained"}]}]}]}
    ln = shopping_list(canned)["main"][0]["items"][0]
    it = sl.ListItem(kind="plan", extra=0, extra_texts=[])
    sl._fill(it, {**ln, "trip": "2026-12-06"}, ln["grams_eaten"] * ln["buy_factor"], "g")
    assert sl.line_text(it) == ln["text"] == "2 x 400 g can"


# ------------------------------------------------------------------ bad input and races
def test_bad_amounts_and_malformed_changes_get_a_message_not_a_crash(client):
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    lst = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    it = _items(lst)[0]
    bad = [{"op_id": "x1", "type": "add", "text": "-5 kg chicken"},
           {"op_id": "x2", "type": "add", "text": "0 milk"},
           {"op_id": "x3", "type": "add", "text": "1e9 kg rice"},
           {"op_id": "x4", "type": "add", "text": "500 kg rice"},
           {"op_id": "x5", "type": "add", "text": "lemons", "trip": "2026-13-45"},
           {"op_id": "x6", "type": "add", "text": "lemons", "trip": "2027-03-01"},
           {"op_id": "x7", "type": "check", "item_id": "abc"},
           {"op_id": "x8", "type": "price", "item_id": it["id"], "cents": "cheap"},
           {"op_id": "x9", "type": "edit", "item_id": it["id"], "qty": {"a": 1}},
           {"op_id": "x10", "type": "nonsense"},
           {"op_id": "x11", "type": "price", "item_id": it["id"], "cents": -3},
           {"op_id": "x12", "type": "check", "item_id": it["id"], "bought": "-2 kg"}]
    r = _ops(client, tok, lst, *bad)
    assert [x["ok"] for x in r["results"]] == [False] * 12, r["results"]
    assert all(x["error"] for x in r["results"])
    after = r["list"]
    assert after["counts"]["total"] == lst["counts"]["total"] and after["counts"]["checked"] == 0
    assert client.post(f"/lists/{lst['id']}/ops", headers=tok, json={"ops": ["not an object"]}).status_code == 422
    # a number typed as the amount is fine: it's just text
    ok = _ops(client, tok, lst, {"op_id": "y1", "type": "edit", "item_id": it["id"], "qty": 3})
    assert ok["results"][0]["ok"] and next(i for i in _items(ok["list"]) if i["id"] == it["id"])["text"] == "3"


def test_same_op_id_on_two_lists_is_two_changes(client):
    a, b = _user(client), _user(client)
    la = client.get("/lists/current", headers=a, params={"week": MON.isoformat()}).json()
    lb = client.get("/lists/current", headers=b, params={"week": MON.isoformat()}).json()
    ra = _ops(client, a, la, {"op_id": "same", "type": "add", "text": "lemons"})
    rb = _ops(client, b, lb, {"op_id": "same", "type": "add", "text": "limes"})
    assert not rb["results"][0].get("duplicate")
    assert [i["label"] for i in _items(ra["list"])] == ["Lemons"]
    assert [i["label"] for i in _items(rb["list"])] == ["Limes"]


def test_simultaneous_first_opens_and_duplicate_sends(client):
    from concurrent.futures import ThreadPoolExecutor
    tok = _user(client)
    client.post("/plans", headers=tok, json={"start": MON.isoformat()})
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda _: client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}),
                         range(8)))
    assert [r.status_code for r in rs] == [200] * 8, [r.text[:200] for r in rs if r.status_code != 200]
    ids = {r.json()["id"] for r in rs}
    assert len(ids) == 1
    lst = rs[0].json()
    n = len(_items(lst))
    assert all(len(_items(r.json())) == n for r in rs)  # no doubled lines from parallel rebuilds
    body = {"ops": [{"op_id": "dup", "type": "add", "text": "lemons"}]}
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda _: client.post(f"/lists/{lst['id']}/ops", headers=tok, json=body), range(8)))
    assert [r.status_code for r in rs] == [200] * 8, [r.text[:200] for r in rs if r.status_code != 200]
    final = client.get("/lists/current", headers=tok, params={"week": MON.isoformat()}).json()
    lemons = [i for i in _items(final) if i["label"] == "Lemons"]
    assert len(lemons) == 1 and lemons[0]["text"] == ""  # added once, not 8 times


def test_store_links_use_the_stores_own_encoding():
    assert sl.links("brown rice") == {
        "woolworths": "https://www.woolworths.com.au/shop/search/products?searchTerm=brown%20rice",
        "coles": "https://www.coles.com.au/search/products?q=brown%20rice"}
