from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from .conftest import PROFILE, fake_forecast

MON = date(2026, 12, 7)
# Shape of a real Open Food Facts v2 product (fields we request); values are test values.
OFF_PRODUCT = {"code": "9300000000001", "product_name": "Test rolled oats", "brands": "Test",
               "serving_quantity": "40",
               "nutriments": {"energy-kj_100g": 1600, "energy-kcal_100g": 382, "proteins_100g": 12.5,
                              "fat_100g": 8.4, "saturated-fat_100g": 1.6, "carbohydrates_100g": 57,
                              "sugars_100g": 1.2, "fiber_100g": 9.9, "sodium_100g": 0.004}}


@pytest.fixture()
def client(db_url, monkeypatch):
    from fuelweek import api, barcode, weather
    monkeypatch.setattr(weather, "forecast", lambda s, lat, lon, **k: fake_forecast(MON, {MON + timedelta(days=3)}))
    monkeypatch.setattr(barcode, "off_api", lambda: type("A", (), {"product": type("P", (), {
        "get": staticmethod(lambda code, fields=None: dict(OFF_PRODUCT, code=code) if code.startswith("93") else None)
    })})())
    return TestClient(api.app)


def test_full_flow(client):
    r = client.post("/users", json=PROFILE)
    assert r.status_code == 200
    tok = {"X-Token": r.json()["token"]}
    assert client.get("/health").json()["foods"] == 49

    # free tracking: AFCD search + log
    hits = client.get("/foods/search", params={"q": "oats rolled"}).json()
    assert hits and hits[0]["key"] == "T001"
    r = client.post("/log", headers=tok, json={"day": "2026-12-07", "meal": "breakfast", "grams": 40,
                                                "food_key": "T001"})
    assert r.json()["nutrients"]["energy_kj"] == pytest.approx(632)

    # barcode: OFF fallback, unverified label
    b = client.get("/barcode/9300000000001").json()
    assert b["source"] == "from Open Food Facts, unverified" and b["per_100"]["sodium_mg"] == 4
    assert client.get("/barcode/1234567890123").status_code == 404
    # user types the pack's panel -> verified
    r = client.post("/barcode/9300000000001/label", headers=tok,
                    json={"name": "Test rolled oats", "energy_kj_100g": 1590, "protein_g_100g": 12})
    assert r.json()["verified"] and r.json()["source"] == "label (entered from pack)"
    client.post("/log", headers=tok, json={"day": "2026-12-07", "meal": "snack", "grams": 40,
                                           "barcode": "9300000000001"})
    log = client.get("/log", headers=tok, params={"day": "2026-12-07"}).json()
    assert len(log["entries"]) == 2 and log["energy"]["kj"] > 1200

    # plans need Plus
    assert client.post("/plans", headers=tok, json={"start": "2026-12-07"}).status_code == 402
    client.post("/me/plus", headers=tok)
    plan = client.post("/plans", headers=tok, json={"start": "2026-12-07"}).json()
    assert {c["check"] for c in plan["checks"] if not c["ok"]} <= {"ADG food group serves met on average across the week"}
    assert plan["days"][3]["hot"]

    # shopping list for the week, from the stored plan
    shop = client.get(f"/plans/{plan['id']}/shopping", headers=tok).json()
    assert shop["shop_date"] == "2026-12-06" and shop["main"]  # day before the plan starts
    assert all(it["text"] for a in shop["main"] for it in a["items"])
    later = client.get(f"/plans/{plan['id']}/shopping", headers=tok, params={"from_day": "2026-12-10"}).json()
    assert later["first_day"] == "2026-12-10" and later["shop_date"] == "2026-12-09"

    # my week changed
    r = client.post(f"/plans/{plan['id']}/changes", headers=tok,
                    json={"day": "2026-12-09", "kind": "eating_out"}).json()
    assert r["days"][0] == plan["days"][0] and r["days"][2]["eating_out"]
    assert r["diff"][0]["date"] == "2026-12-09"
    assert client.get("/plans/current", headers=tok, params={"day": "2026-12-09"}).json()["id"] == r["id"]

    # nudges: Monday is a 60 min training day
    n = client.get("/nudges", headers=tok, params={"day": "2026-12-07"}).json()
    kinds = [x["kind"] for x in n["nudges"]]
    assert kinds[:3] == ["water", "infused_water", "fruit"] and "shake" in kinds
    assert n["fluid"]["litres"] == 2.6
    hot = client.get("/nudges", headers=tok, params={"day": "2026-12-10"}).json()
    assert "heat" in [x["kind"] for x in hot["nudges"]]


def test_referral_user_can_track_but_not_plan(client):
    r = client.post("/users", json={**PROFILE, "age": 16}).json()
    tok = {"X-Token": r["token"]}
    assert r["referral"] == ["under 18"]
    client.post("/me/plus", headers=tok)
    res = client.post("/plans", headers=tok, json={"start": "2026-12-07"})
    assert res.status_code == 403 and "Accredited Practising Dietitian" in res.json()["detail"]["message"]
    assert client.post("/log", headers=tok, json={"day": "2026-12-07", "meal": "lunch", "grams": 100,
                                                  "food_key": "T027"}).status_code == 200
