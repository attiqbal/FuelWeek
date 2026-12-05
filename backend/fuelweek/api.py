"""Fuelweek HTTP API (FastAPI). Run: uvicorn fuelweek.api:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import secrets
from datetime import date, timedelta
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from . import barcode as bc
from . import weather as wx
from .db import Food, IngredientMap, LogEntry, Measure, Plan, Product, User, session_factory
from .nudges import nudges_for
from .nutrition import per_grams
from .planner import ReferralRequired, generate_week
from .shopping import shopping_list
from .rules import (APD_FIND, REFERRAL_MESSAGE, Profile, daily_targets, energy_display, referral)

app = FastAPI(title="Fuelweek API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def get_session():
    s = session_factory()()
    try:
        yield s
    finally:
        s.close()


def current_user(x_token: str = Header(...), s=Depends(get_session)) -> User:
    u = s.scalars(select(User).where(User.token == x_token)).first()
    if not u:
        raise HTTPException(401, "Unknown token")
    return u


class ProfileIn(BaseModel):
    sex: Literal["female", "male"]
    age: int = Field(ge=10, le=110)
    height_cm: float = Field(gt=100, lt=250)
    weight_kg: float = Field(gt=25, lt=350)
    activity: Literal["sedentary", "light", "moderate", "active"] = "light"
    goal: Literal["lose", "maintain", "gain"] = "lose"
    pattern: Literal["omnivore", "vegetarian", "vegan", "pescatarian", "halal"] = "omnivore"
    allergies: list[Literal["gluten", "dairy", "egg", "peanut", "tree_nut", "fish", "shellfish", "soy",
                            "sesame"]] = []
    training: dict[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], int] = {}
    city: str = "Sydney"
    lat: float | None = None
    lon: float | None = None
    pregnant_or_breastfeeding: bool = False
    eating_disorder: bool = False
    diabetes_meds: bool = False
    kidney_or_medical_diet: bool = False


def _forecast(s, p: Profile):
    try:
        lat, lon = wx.coords(p.city, p.lat, p.lon)
        return wx.forecast(s, lat, lon)
    except (httpx.HTTPError, LookupError, KeyError) as e:
        return {"source": "Open-Meteo", "error": f"forecast unavailable: {e}", "days": {}}


# ------------------------------------------------------------------ meta
@app.get("/health")
def health(s=Depends(get_session)):
    return {"ok": True, "foods": s.scalar(select(func.count()).select_from(Food)),
            "measures": s.scalar(select(func.count()).select_from(Measure)),
            "ingredients_resolved": s.scalar(select(func.count()).select_from(IngredientMap)),
            "products_cached": s.scalar(select(func.count()).select_from(Product))}


@app.get("/cities")
def cities():
    return [{"name": k, "lat": v[0], "lon": v[1]} for k, v in wx.CITIES.items()]


# ------------------------------------------------------------------ users
@app.post("/users")
def create_user(body: ProfileIn, s=Depends(get_session)):
    u = User(token=secrets.token_urlsafe(24), profile=body.model_dump(), plus=False)
    s.add(u)
    s.commit()
    p = Profile.from_dict(u.profile)
    why = referral(p)
    return {"id": u.id, "token": u.token, "plus": u.plus, "referral": why,
            "referral_message": REFERRAL_MESSAGE if why else None}


@app.get("/me")
def me(u: User = Depends(current_user)):
    p = Profile.from_dict(u.profile)
    return {"id": u.id, "plus": u.plus, "profile": u.profile, "referral": referral(p),
            "targets": daily_targets(p)}


@app.put("/me/profile")
def update_profile(body: ProfileIn, u: User = Depends(current_user), s=Depends(get_session)):
    u = s.merge(u)
    u.profile = body.model_dump()
    s.commit()
    return {"ok": True, "referral": referral(Profile.from_dict(u.profile))}


@app.post("/me/plus")
def set_plus(active: bool = True, u: User = Depends(current_user), s=Depends(get_session)):
    """Placeholder for the store subscription (RevenueCat webhook later)."""
    u = s.merge(u)
    u.plus = active
    s.commit()
    return {"plus": u.plus}


# ------------------------------------------------------------------ foods + barcode
@app.get("/foods/search")
def food_search(q: str = Query(min_length=2), limit: int = 20, s=Depends(get_session)):
    terms = [t for t in q.lower().split() if t]
    stmt = select(Food)
    for t in terms:
        stmt = stmt.where(func.lower(Food.name).like(f"%{t}%"))
    rows = s.scalars(stmt.order_by(func.length(Food.name)).limit(limit)).all()
    return [{"key": f.key, "name": f.name, "per": f.per, "energy": energy_display(f.energy_kj or 0),
             "protein_g": f.protein_g, "source": "AFCD"} for f in rows]


@app.get("/foods/{key}")
def food_detail(key: str, s=Depends(get_session)):
    f = s.get(Food, key)
    if not f:
        raise HTTPException(404, "Not in AFCD")
    stmt = select(Measure).where(Measure.food_key == f.key).order_by(Measure.id).limit(8)
    measures = [{"description": m.description, "grams": m.grams, "source": "AUSNUT 2023"}
                for m in s.scalars(stmt)]
    return {"key": f.key, "name": f.name, "per": f.per, "classification": f.classification,
            "per_100": per_grams(f, 100), "energy": energy_display(f.energy_kj or 0),
            "measures": measures, "source": "AFCD (FSANZ)"}


def _product_json(p: Product):
    return {"barcode": p.barcode, "name": p.name, "brand": p.brand, "serving_g": p.serving_g,
            "per_100": per_grams(p, 100), "energy": energy_display(p.energy_kj or 0),
            "verified": p.verified, "source": bc.source_label(p)}


@app.get("/barcode/{code}")
def barcode(code: str, s=Depends(get_session)):
    try:
        p = bc.lookup(s, code)
    except Exception as e:  # network/OFF errors
        import logging
        logging.getLogger("fuelweek").warning("Open Food Facts lookup failed: %s", e)
        raise HTTPException(502, "The barcode service isn't reachable right now. Try again, or enter the "
                                 "values from the pack's nutrition panel.")
    if not p:
        raise HTTPException(404, "We couldn't find this product. Please enter the values from its "
                                 "nutrition information panel.")
    return _product_json(p)


class LabelIn(BaseModel):
    name: str
    brand: str | None = None
    serving_g: float | None = None
    energy_kj_100g: float
    protein_g_100g: float
    fat_g_100g: float | None = None
    sat_fat_g_100g: float | None = None
    carb_g_100g: float | None = None
    sugars_g_100g: float | None = None
    fibre_g_100g: float | None = None
    sodium_mg_100g: float | None = None


@app.post("/barcode/{code}/label")
def barcode_label(code: str, body: LabelIn, s=Depends(get_session), _u: User = Depends(current_user)):
    """Values typed from the pack's nutrition panel replace any Open Food Facts values."""
    p = s.get(Product, code) or Product(barcode=code, name=body.name, source="label")
    p.name, p.brand, p.serving_g, p.source, p.verified = body.name, body.brand, body.serving_g, "label", True
    p.energy_kj, p.protein_g, p.fat_g = body.energy_kj_100g, body.protein_g_100g, body.fat_g_100g
    p.sat_fat_g, p.carb_g, p.sugars_g = body.sat_fat_g_100g, body.carb_g_100g, body.sugars_g_100g
    p.fibre_g, p.sodium_mg = body.fibre_g_100g, body.sodium_mg_100g
    s.add(p)
    s.commit()
    return _product_json(p)


# ------------------------------------------------------------------ tracking (free)
class LogIn(BaseModel):
    day: date
    meal: Literal["breakfast", "lunch", "dinner", "snack"]
    grams: float = Field(gt=0, lt=5000)
    food_key: str | None = None
    barcode: str | None = None


@app.post("/log")
def add_log(body: LogIn, u: User = Depends(current_user), s=Depends(get_session)):
    if body.food_key:
        f = s.get(Food, body.food_key)
        if not f:
            raise HTTPException(404, "Not in AFCD")
        name, source = f.name, f"AFCD {f.key}"
        n = per_grams(f, body.grams)
    elif body.barcode:
        p = s.get(Product, body.barcode) or bc.lookup(s, body.barcode)
        if not p:
            raise HTTPException(404, "Unknown barcode: enter the label values first")
        name, source = p.name, bc.source_label(p)
        n = per_grams(p, body.grams)
    else:
        raise HTTPException(422, "food_key or barcode required")
    e = LogEntry(user_id=u.id, day=body.day, meal=body.meal, food_key=body.food_key, barcode=body.barcode,
                 name=name, grams=body.grams, source=source, nutrients=n)
    s.add(e)
    s.commit()
    return {"id": e.id, "name": name, "grams": body.grams, "source": source, "nutrients": n}


@app.delete("/log/{entry_id}")
def delete_log(entry_id: int, u: User = Depends(current_user), s=Depends(get_session)):
    e = s.get(LogEntry, entry_id)
    if not e or e.user_id != u.id:
        raise HTTPException(404, "Not found")
    s.delete(e)
    s.commit()
    return {"ok": True}


@app.get("/log")
def get_log(day: date, u: User = Depends(current_user), s=Depends(get_session)):
    rows = s.scalars(select(LogEntry).where(LogEntry.user_id == u.id, LogEntry.day == day)
                     .order_by(LogEntry.id)).all()
    totals = {}
    for r in rows:
        for k, v in r.nutrients.items():
            totals[k] = round(totals.get(k, 0) + (v or 0), 1)
    p = Profile.from_dict(u.profile)
    from .planner import WEEKDAYS
    tgt = daily_targets(p, (p.training or {}).get(WEEKDAYS[day.weekday()], 0))
    return {"day": day.isoformat(),
            "entries": [{"id": r.id, "meal": r.meal, "name": r.name, "grams": r.grams, "source": r.source,
                         "energy": energy_display(r.nutrients.get("energy_kj") or 0),
                         "protein_g": r.nutrients.get("protein_g")} for r in rows],
            "totals": totals, "energy": energy_display(totals.get("energy_kj", 0)), "targets": tgt}


# ------------------------------------------------------------------ weather + nudges (free)
@app.get("/weather")
def weather(u: User = Depends(current_user), s=Depends(get_session)):
    return _forecast(s, Profile.from_dict(u.profile))


def _latest_plan(s, user_id, d: date):
    return s.scalars(select(Plan).where(Plan.user_id == user_id, Plan.start <= d,
                                        Plan.start > d - timedelta(days=7))
                     .order_by(Plan.created_at.desc(), Plan.id.desc())).first()


@app.get("/nudges")
def nudges(day: date, u: User = Depends(current_user), s=Depends(get_session)):
    p = Profile.from_dict(u.profile)
    fc = _forecast(s, p)
    plan = _latest_plan(s, u.id, day)
    fruit, minutes = None, None
    if plan:
        pd = next((d for d in plan.body["days"] if d["date"] == day.isoformat()), None)
        if pd:
            fruit, minutes = pd["serves"].get("fruit", 0), pd["training_min"]
    return nudges_for(s, p, day, wx.day_weather(fc, day), minutes, fruit)


# ------------------------------------------------------------------ weekly plan (Plus)
def _require_plus(u: User):
    if not u.plus:
        raise HTTPException(402, "Weekly plans are part of Fuelweek Plus.")


def _referral_check(p: Profile):
    why = referral(p)
    if why:
        raise HTTPException(403, {"message": REFERRAL_MESSAGE, "reasons": why, "find_apd": APD_FIND})


class WeekIn(BaseModel):
    start: date


@app.post("/plans")
def create_plan(body: WeekIn, u: User = Depends(current_user), s=Depends(get_session)):
    _require_plus(u)
    p = Profile.from_dict(u.profile)
    _referral_check(p)
    fc = _forecast(s, p)
    try:
        plan = generate_week(s, p, body.start, fc, seed=u.id)
    except ReferralRequired as e:
        raise HTTPException(403, {"message": str(e), "reasons": e.reasons})
    plan["weather_source"] = fc.get("error") or "Open-Meteo forecast"
    row = Plan(user_id=u.id, start=body.start, body=plan)
    s.add(row)
    s.commit()
    return {"id": row.id, **plan}


@app.get("/plans/current")
def current_plan(day: date, u: User = Depends(current_user), s=Depends(get_session)):
    _require_plus(u)
    row = _latest_plan(s, u.id, day)
    if not row:
        raise HTTPException(404, "No plan for this week yet")
    return {"id": row.id, **row.body}


@app.get("/plans/{plan_id}/shopping")
def plan_shopping(plan_id: int, from_day: date | None = None, u: User = Depends(current_user),
                  s=Depends(get_session)):
    """Shopping list for a plan: one main shop grouped by aisle, freshest-spoiling first, plus
    dated top-up shops for fresh food that won't keep. from_day = shop from this day on."""
    _require_plus(u)
    row = s.get(Plan, plan_id)
    if not row or row.user_id != u.id:
        raise HTTPException(404, "Not found")
    if from_day is None and "shopping" in row.body:
        return row.body["shopping"]
    return shopping_list(row.body, from_day.isoformat() if from_day else None)


class ChangeIn(BaseModel):
    day: date
    kind: Literal["skip_training", "add_training", "eating_out", "late_shift"]
    minutes: int | None = 60


@app.post("/plans/{plan_id}/changes")
def change_plan(plan_id: int, body: ChangeIn, u: User = Depends(current_user), s=Depends(get_session)):
    """'My week changed': re-plan from the changed day on; earlier days stay as they were."""
    _require_plus(u)
    row = s.get(Plan, plan_id)
    if not row or row.user_id != u.id:
        raise HTTPException(404, "Not found")
    old = row.body
    changes = dict(old.get("changes", {}))
    ch = dict(changes.get(body.day.isoformat(), {}))
    if body.kind == "skip_training":
        ch["training_min"] = 0
    elif body.kind == "add_training":
        ch["training_min"] = body.minutes or 60
    elif body.kind == "eating_out":
        ch["eating_out"] = True
    elif body.kind == "late_shift":
        ch["late_shift"] = True
    changes[body.day.isoformat()] = ch
    keep = {d["date"]: d for d in old["days"] if d["date"] < body.day.isoformat()}
    p = Profile.from_dict(u.profile)
    fc = _forecast(s, p)
    plan = generate_week(s, p, row.start, fc, changes=changes, keep=keep, seed=u.id + len(changes))
    plan["changes"] = changes
    plan["weather_source"] = fc.get("error") or "Open-Meteo forecast"
    before = {d["date"]: d["energy"] for d in old["days"]}
    plan["diff"] = [{"date": d["date"], "before": before.get(d["date"]), "after": d["energy"],
                     "meals_before": [m["name"] for m in next(x for x in old["days"] if x["date"] == d["date"])["meals"]],
                     "meals_after": [m["name"] for m in d["meals"]]}
                    for d in plan["days"] if d["date"] >= body.day.isoformat()]
    new = Plan(user_id=u.id, start=row.start, body=plan)
    s.add(new)
    s.commit()
    return {"id": new.id, **plan}


# ------------------------------------------------------------------ shopping list, pantry, household (free)
# The list is free: a Plus plan fills it, and anyone can add their own items, tick, share and use
# the pantry. One list per household per week, built from every member's plan.
from fastapi.responses import HTMLResponse, PlainTextResponse  # noqa: E402

from . import shoplist as sl  # noqa: E402


def _week(week: date | None) -> date:
    d = week or date.today()
    return d - timedelta(days=d.weekday())


@app.get("/household")
def get_household(u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    mem = sl.members(s, h)
    return {"id": h.id, "invite_code": h.invite_code, "store": h.store,
            "members": [{"you": m.user_id == u.id, "name": m.name} for m in mem],
            "aisles": sl.aisle_order(h), "stores": [{"id": k, "name": v["name"]} for k, v in sl.STORES.items()]}


class JoinIn(BaseModel):
    code: str = Field(min_length=4, max_length=16)


@app.post("/household/join")
def join_household(body: JoinIn, u: User = Depends(current_user), s=Depends(get_session)):
    try:
        sl.join(s, u, body.code)
    except LookupError as e:
        raise HTTPException(404, str(e))
    return get_household(u, s)


@app.post("/household/leave")
def leave_household(u: User = Depends(current_user), s=Depends(get_session)):
    sl.leave(s, u)
    return get_household(u, s)


class HouseholdIn(BaseModel):
    name: str | None = Field(None, max_length=60)
    store: str | None = None
    aisles: list[str] | None = None


@app.put("/household")
def update_household(body: HouseholdIn, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    if body.name is not None:
        s.get(sl.HouseholdMember, u.id).name = body.name.strip() or None
    if body.store is not None:
        if body.store not in sl.STORES:
            raise HTTPException(422, "Unknown store")
        h.store = body.store
    if body.aisles is not None:
        if set(body.aisles) - set(sl.ALL_AISLES):
            raise HTTPException(422, "Unknown aisle")
        h.aisle_orders = {**(h.aisle_orders or {}), h.store: body.aisles}
    s.commit()
    return get_household(u, s)


def _list_for(u: User, s, week: date | None):
    h = sl.household_of(s, u)
    return h, sl.get_list(s, h, _week(week))


@app.get("/lists/current")
def current_list(week: date | None = None, since: int | None = None, u: User = Depends(current_user),
                 s=Depends(get_session)):
    """This week's household list. since=<version>: answers {"unchanged": true} when nothing changed,
    so phones can check every few seconds cheaply."""
    h, lst = _list_for(u, s, week)
    if since is not None and since == lst.version:
        return {"unchanged": True, "version": lst.version}
    return sl.list_json(s, h, lst, u.id)


class OpsIn(BaseModel):
    ops: list[dict] = Field(max_length=500)


@app.post("/lists/{list_id}/ops")
def list_ops(list_id: int, body: OpsIn, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    lst = s.get(sl.ShoppingList, list_id)
    if not lst or lst.household_id != h.id:
        raise HTTPException(404, "Not found")
    results = sl.apply_ops(s, h, lst, body.ops, u.id)
    lst = sl.get_list(s, h, lst.week_start)  # a pantry change can rebuild it
    return {"results": results, "list": sl.list_json(s, h, lst, u.id)}


@app.get("/lists/{list_id}/text", response_class=PlainTextResponse)
def list_text(list_id: int, checked: bool = False, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    lst = s.get(sl.ShoppingList, list_id)
    if not lst or lst.household_id != h.id:
        raise HTTPException(404, "Not found")
    return sl.to_text(sl.list_json(s, h, lst, u.id), include_checked=checked)


@app.post("/lists/{list_id}/share")
def list_share(list_id: int, reset: bool = False, u: User = Depends(current_user), s=Depends(get_session)):
    """A link anyone can open in a browser to see and tick the list (no app, no sign-in).
    reset=true makes a new link and stops the old one working."""
    h = sl.household_of(s, u)
    lst = s.get(sl.ShoppingList, list_id)
    if not lst or lst.household_id != h.id:
        raise HTTPException(404, "Not found")
    return {"token": sl.ensure_share_token(s, lst, reset), "path": f"/s/{lst.share_token}"}


@app.delete("/lists/{list_id}/share")
def list_unshare(list_id: int, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    lst = s.get(sl.ShoppingList, list_id)
    if not lst or lst.household_id != h.id:
        raise HTTPException(404, "Not found")
    lst.share_token = None
    s.commit()
    return {"ok": True}


def _shared(s, token: str):
    lst = s.scalars(select(sl.ShoppingList).where(sl.ShoppingList.share_token == token)).first()
    if not lst or not token:
        raise HTTPException(404, "This link has been turned off or never existed.")
    return s.get(sl.Household, lst.household_id), lst


@app.get("/s/{token}/data")
def shared_data(token: str, since: int | None = None, s=Depends(get_session)):
    h, lst = _shared(s, token)
    lst = sl.get_list(s, h, lst.week_start)
    if since is not None and since == lst.version:
        return {"unchanged": True, "version": lst.version}
    data = sl.list_json(s, h, lst)
    data.pop("share_token", None)
    return data


class SharedOpIn(BaseModel):
    op_id: str | None = Field(None, max_length=64)
    type: Literal["check", "add"]
    item_id: int | None = None
    checked: bool | None = None
    text: str | None = Field(None, max_length=120)


@app.post("/s/{token}/ops")
def shared_op(token: str, body: SharedOpIn, s=Depends(get_session)):
    """Someone with the link can tick items and add items, nothing else."""
    h, lst = _shared(s, token)
    res = sl.apply_ops(s, h, lst, [body.model_dump(exclude_none=True)], None)
    data = sl.list_json(s, h, lst)
    data.pop("share_token", None)
    return {"results": res, "list": data}


@app.get("/s/{token}", response_class=HTMLResponse)
def shared_page(token: str, s=Depends(get_session)):
    _shared(s, token)
    from .sharepage import PAGE
    return PAGE


# ------------------------------------------------------------------ pantry
@app.get("/pantry")
def get_pantry(u: User = Depends(current_user), s=Depends(get_session)):
    return sl.pantry_json(s, sl.household_of(s, u), date.today())


class PantryIn(BaseModel):
    text: str = Field(min_length=1, max_length=120)
    staple: bool = False
    expires_on: date | None = None


@app.post("/pantry")
def add_pantry(body: PantryIn, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    sl.add_pantry(s, h, body.text, staple=body.staple, expires_on=body.expires_on)
    return sl.pantry_json(s, h, date.today())


class PantryEditIn(BaseModel):
    amount: str | None = Field(None, max_length=40)  # "500 g", "2 L", "6", "" = some
    staple: bool | None = None
    expires_on: date | None = None


@app.put("/pantry/{pid}")
def edit_pantry(pid: int, body: PantryEditIn, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    p = s.get(sl.PantryItem, pid)
    if not p or p.household_id != h.id:
        raise HTTPException(404, "Not found")
    if body.amount is not None:
        if not body.amount.strip():
            p.amount = None
        else:
            e = sl.parse_entry(body.amount if any(c.isalpha() for c in body.amount) else f"{body.amount} {p.unit}")
            amt = sl.to_ing_unit(p.ingredient, e["qty"], e["unit"]) if p.ingredient else e["qty"]
            if amt is None:
                raise HTTPException(422, "Couldn't read that amount. Try '500 g', '2 L' or '6'.")
            p.amount = amt
    if body.staple is not None:
        p.staple = body.staple
        if body.staple:
            p.amount = None
    if "expires_on" in body.model_fields_set:
        p.expires_on = body.expires_on
    h.pantry_version = (h.pantry_version or 0) + 1
    s.commit()
    return sl.pantry_json(s, h, date.today())


@app.delete("/pantry/{pid}")
def delete_pantry(pid: int, u: User = Depends(current_user), s=Depends(get_session)):
    h = sl.household_of(s, u)
    p = s.get(sl.PantryItem, pid)
    if not p or p.household_id != h.id:
        raise HTTPException(404, "Not found")
    for x in s.scalars(select(sl.PantryUse).where(sl.PantryUse.pantry_id == p.id)):
        s.delete(x)
    s.delete(p)
    h.pantry_version = (h.pantry_version or 0) + 1
    s.commit()
    return sl.pantry_json(s, h, date.today())
