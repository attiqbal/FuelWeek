"""The household shopping list: saved, shared, editable, and aware of the pantry.

shopping.py works out what a week of meals needs. This module keeps it as a list people use:
- one list per household per week, built from every member's plan (one shop for the house);
- ticks, edited amounts, notes, moved aisles and hand-added items survive a re-plan;
- the pantry: staples are never listed, food already in the house comes off the list, and
  a bigger pack than needed ("bought 1 kg") goes into the pantry for later weeks;
- hand-added items merge with plan lines and convert units (2 kg + 400 g = 2.4 kg);
- prices are the household's own (what they paid), never scraped;
- supermarket search links, a plain-text export and a share link for people without the app;
- an op log with client ids, so an offline phone can replay its queue safely.
"""
from __future__ import annotations

import math
import re
import secrets
from datetime import date, datetime, timedelta
from urllib.parse import quote

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .db import (AppliedOp, Household, HouseholdMember, ListItem, PantryItem, PantryUse, Plan, Price,  # noqa: F401
                 ShoppingList, User)
from .ingredients import INGREDIENTS
from .shopping import AISLES, PACK_SLACK, SHOP, _shop_label, search_term, shopping_list

# Aisles for things a meal plan never makes, so hand-added items have somewhere to go.
ALL_AISLES = AISLES + ["Drinks", "Health and beauty", "Household", "Baby", "Pet", "Other"]

# Supermarket product search. These are the stores' own public search pages (the same URL their
# website search box opens); on a phone with the store's app, iOS/Android may open the app.
# Adding to a cart is not possible: Woolworths and Coles publish no cart API.
STORES = {
    "woolworths": {"name": "Woolworths", "search": "https://www.woolworths.com.au/shop/search/products?searchTerm={q}"},
    "coles": {"name": "Coles", "search": "https://www.coles.com.au/search/products?q={q}"},
    "aldi": {"name": "ALDI", "search": None},
    "iga": {"name": "IGA", "search": None},
    "other": {"name": "Other", "search": None},
}
ONLINE_STORES = [k for k, v in STORES.items() if v["search"]]

# Hand-added items that aren't plan foods: keyword -> aisle. First match wins.
AISLE_WORDS = [
    (("toilet", "tissue", "paper towel", "detergent", "dishwash", "cleaner", "bin bag", "garbage", "foil",
      "cling", "baking paper", "sponge", "laundry", "bleach", "battery", "batteries", "light bulb", "zip lock"),
     "Household"),
    (("shampoo", "conditioner", "toothpaste", "toothbrush", "deodorant", "soap", "razor", "sunscreen",
      "panadol", "paracetamol", "vitamin", "tampon", "pad", "floss", "moisturiser"), "Health and beauty"),
    (("nappy", "nappies", "wipes", "formula", "baby"), "Baby"),
    (("dog", "cat food", "kitty", "pet"), "Pet"),
    (("water", "soda", "juice", "coffee", "tea", "kombucha", "cola", "mineral", "cordial", "beer", "wine"), "Drinks"),
    (("ice cream", "frozen", "ice"), "Freezer"),
    (("chicken", "beef", "lamb", "pork", "mince", "sausage", "fish", "salmon", "prawn", "steak", "bacon", "ham",
      "turkey"), "Meat and seafood"),
    (("milk", "cheese", "yoghurt", "yogurt", "butter", "cream", "egg"), "Dairy and eggs"),
    (("bread", "roll", "bagel", "muffin", "croissant", "wrap", "pita", "sourdough"), "Bakery"),
    (("apple", "banana", "orange", "lemon", "lime", "berries", "berry", "grape", "pear", "kiwi", "melon", "mango",
      "tomato", "lettuce", "onion", "garlic", "ginger", "potato", "carrot", "broccoli", "spinach", "capsicum",
      "cucumber", "zucchini", "herb", "coriander", "parsley", "basil", "mint", "mushroom", "celery", "avocado",
      "pumpkin", "cabbage", "kale", "fruit", "veg", "salad"), "Fruit and veg"),
    (("tofu", "hummus", "dip", "tempeh"), "Fridge"),
]

# Words that describe a food without changing what it is: "2 kg free range chicken breast".
FILLER = {"fresh", "organic", "free", "range", "large", "small", "medium", "lean", "light", "reduced", "fat",
          "natural", "plain", "frozen", "canned", "can", "cans", "tin", "tins", "tinned", "of", "a", "an", "the",
          "some", "pack", "packs", "packet", "bag", "bottle", "bottles", "loaf", "loaves", "bunch", "punnet",
          "fillet", "fillets", "whole", "skinless", "boneless", "raw", "cooked", "dozen", "low", "no", "added",
          "salt", "australian", "aussie", "x", "and", "brand", "home", "dried", "dry", "kg", "g", "l", "ml"}
SYNONYMS = {
    "egg": ["egg"], "milk": ["milk"], "chicken": ["chicken", "chicken breast"], "beef_mince": ["mince", "beef mince"],
    "beef_lean": ["beef", "steak", "rump", "rump steak"], "rice_brown": ["brown rice"], "rice_white": ["white rice", "rice"],
    "pasta": ["pasta", "spaghetti", "penne"], "bread_wholemeal": ["bread", "wholemeal bread"],
    "wrap": ["wrap", "wholemeal wrap", "tortilla"], "tomato_canned": ["canned tomato", "diced tomato", "crushed tomato"],
    "tuna_canned": ["tuna"], "peanut_butter": ["peanut butter"], "olive_oil": ["olive oil", "oil"],
    "yoghurt": ["yoghurt", "yogurt", "greek yoghurt"], "cheese": ["cheese", "cheddar"], "mixed_veg": ["mixed veg", "mixed vegetable"],
    "peas": ["pea", "green pea"], "corn": ["corn", "corn kernel"], "sweet_potato": ["sweet potato"],
    "strawberry": ["strawberry", "strawberries"], "blueberry": ["blueberry", "blueberries"], "prawns": ["prawn"],
    "chickpeas": ["chickpea"], "lentils": ["lentil"], "almonds": ["almond"], "capsicum": ["capsicum", "red capsicum"],
}


# ------------------------------------------------------------------ parsing and units
def _sing(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("oes") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _tokens(text: str) -> list[str]:
    return [_sing(t) for t in re.findall(r"[a-z]+", text.lower())]


def norm_name(text: str) -> str:
    return " ".join(t for t in _tokens(text) if t not in FILLER) or text.strip().lower()


UNIT_WORDS = {"g": ("g", 1), "gram": ("g", 1), "grams": ("g", 1), "kg": ("g", 1000), "kgs": ("g", 1000),
              "kilo": ("g", 1000), "kilos": ("g", 1000), "ml": ("mL", 1), "l": ("mL", 1000), "litre": ("mL", 1000),
              "litres": ("mL", 1000), "liter": ("mL", 1000), "liters": ("mL", 1000)}
QTY = r"(\d+(?:[.,]\d+)?|\d+/\d+)"


def _num(s: str) -> float:
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b)
    return float(s.replace(",", "."))


def parse_entry(text: str) -> dict:
    """'2 kg chicken', 'chicken 2kg', '1.5L milk', '3 apples', 'apples x3', 'a dozen eggs',
    '2 x 400g cans tomatoes' -> {"name", "qty", "unit"} with unit g | mL | item | None."""
    t = " ".join(text.strip().split())
    low = t.lower()
    qty, unit = None, None
    m = re.search(rf"\b{QTY}\s*x\s*{QTY}\s*(kg|g|ml|l)\b", low)  # 2 x 400g
    if m:
        u, f = UNIT_WORDS[m.group(3)]
        qty, unit = _num(m.group(1)) * _num(m.group(2)) * f, u
        low = (low[:m.start()] + low[m.end():])
    else:
        m = re.search(rf"(?<![\w.]){QTY}\s*(kg|kgs|kilos?|grams?|g|ml|litres?|liters?|l)\b", low)
        if m:
            u, f = UNIT_WORDS[m.group(2)]
            qty, unit = _num(m.group(1)) * f, u
            low = low[:m.start()] + low[m.end():]
        else:
            m = re.search(r"\b(a|one|half a|\d+)\s+dozen\b", low)
            if m:
                n = {"a": 1, "one": 1, "half a": 0.5}.get(m.group(1)) or float(m.group(1))
                qty, unit = n * 12, "item"
                low = low[:m.start()] + low[m.end():]
            else:
                m = re.search(rf"(?:^|\s)x\s*{QTY}\s*$|^\s*{QTY}\s*x?\s+|\s{QTY}\s*$", low)
                if m:
                    qty, unit = _num(next(g for g in m.groups() if g)), "item"
                    low = low[:m.start()] + " " + low[m.end():]
    name = re.sub(r"\s+", " ", re.sub(r"^\s*(of|x)\s+", "", low)).strip(" ,-x")
    if not name:
        name = t
    # keep the user's capitalisation for the label
    label = t if qty is None else re.sub(r"\s+", " ", name).strip()
    return {"name": name, "label": label[:1].upper() + label[1:], "qty": qty, "unit": unit}


def _aliases() -> list[tuple[frozenset, str]]:
    out = []
    for ing, spec in INGREDIENTS.items():
        names = {spec.label.split(",")[0], ing.replace("_", " ")} | set(SYNONYMS.get(ing, []))
        for n in names:
            toks = frozenset(t for t in _tokens(n) if t not in FILLER)
            if toks:
                out.append((toks, ing))
    return out


_ALIASES = _aliases()


def match_ingredient(name: str, prefer: set[str] = frozenset()) -> str | None:
    """The plan ingredient a typed name means, or None. Every meaningful word must belong to
    the ingredient's name, so 'almond milk' is not milk and 'chicken stock' is not chicken."""
    all_toks = set(_tokens(name))
    toks = {t for t in all_toks if t not in FILLER}
    if not toks:
        return None
    if toks == {"tomato"} and all_toks & {"can", "canned", "tin", "tinned", "diced", "crushed"}:
        return "tomato_canned"
    hits = [(len(a), ing) for a, ing in _ALIASES if a == toks]
    # "rice" when the list has brown rice: the one already on the list
    wider = sorted({ing for a, ing in _ALIASES if toks < a and ing in prefer})
    if len(wider) == 1 and not any(ing in prefer for _, ing in hits):
        return wider[0]
    if not hits:
        return None
    best = max(h[0] for h in hits)
    cands = sorted({ing for n, ing in hits if n == best})
    pref = [c for c in cands if c in prefer]
    return (pref or cands)[0] if len(pref or cands) == 1 or pref else cands[0]


def guess_aisle(name: str) -> str:
    low = f" {name.lower()} "
    for words, aisle in AISLE_WORDS:
        if any(re.search(rf"\b{re.escape(w)}", low) for w in words):
            return aisle
    return "Other"


def ing_unit(ing: str) -> str:
    sh = SHOP[ing]
    if sh.per_use or ing == "egg":
        return "item"
    return "mL" if ing == "milk" else "g"


def to_ing_unit(ing: str, qty: float | None, unit: str | None) -> float | None:
    """A typed amount in the ingredient's list unit (as bought), or None if it can't convert."""
    if qty is None:
        return None
    want = ing_unit(ing)
    sh = SHOP[ing]
    if unit == want or (unit in ("g", "mL") and want in ("g", "mL")):
        return qty
    if unit == "item" and want in ("g", "mL") and sh.pack_g:
        return qty * sh.pack_g  # "2 cans"
    if unit in ("g", "mL") and want == "item" and sh.pack_g:
        return round(qty / sh.pack_g)
    return None


def fmt_amount(v: float, unit: str) -> str:
    if unit == "item":
        return f"{v:g}"
    if v >= 1000:
        big = "kg" if unit == "g" else "L"
        return f"{round(v / 1000, 2):g} {big}"
    return f"{int(math.ceil(v / 10) * 10) if v >= 10 else round(v)} {unit}"


def line_text(it: ListItem) -> str:
    if it.qty_override:
        return it.qty_override
    total = (it.need or 0) + (it.extra or 0)
    extras = " + ".join(it.extra_texts or [])
    if total <= 0:
        return extras
    if it.unit == "item":
        n = int(math.ceil(total - 1e-9))
        if it.kind == "own" and not it.ingredient and n == 1 and not extras:
            return ""  # "toothpaste" means one; no need to say so
        name = it.pack_name or "item"
        base = f"{n} {name}{'s' if n != 1 and not name.endswith('s') else ''}" if it.pack_name else f"{n}"
    elif it.pack_g:
        n = max(1, math.ceil(round(total / it.pack_g - PACK_SLACK, 2)))
        base = f"{n} x {it.pack_name}"
    else:
        approx = "about " if it.approx else ""
        buy_as = f" {it.buy_as}" if it.buy_as else ""
        base = f"{approx}{fmt_amount(total, it.unit)}{buy_as}"
    return f"{base} + {extras}" if extras else base


def line_packs(it: ListItem) -> int | None:
    total = (it.need or 0) + (it.extra or 0)
    if it.unit == "item":
        return int(math.ceil(total - 1e-9)) if total > 0 else None
    if it.pack_g and total > 0:
        return max(1, math.ceil(round(total / it.pack_g - PACK_SLACK, 2)))
    return None


# ------------------------------------------------------------------ household
def household_of(s, user: User) -> Household:
    m = s.get(HouseholdMember, user.id)
    if m:
        return s.get(Household, m.household_id)
    try:
        h = Household(invite_code=_code(s), store="woolworths", aisle_orders={})
        s.add(h)
        s.flush()
        s.add(HouseholdMember(user_id=user.id, household_id=h.id))
        s.commit()
        return h
    except IntegrityError:  # the same person's other request made it first
        s.rollback()
        return s.get(Household, s.get(HouseholdMember, user.id).household_id)


def _code(s) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
    while True:
        c = "".join(secrets.choice(alphabet) for _ in range(6))
        if not s.scalars(select(Household).where(Household.invite_code == c)).first():
            return c


def members(s, h: Household) -> list[HouseholdMember]:
    return list(s.scalars(select(HouseholdMember).where(HouseholdMember.household_id == h.id)
                          .order_by(HouseholdMember.user_id)))


def join(s, user: User, code: str) -> Household:
    h = s.scalars(select(Household).where(Household.invite_code == code.strip().upper())).first()
    if not h:
        raise LookupError("No household has that code. Check it with the person who shared it.")
    m = s.get(HouseholdMember, user.id) or HouseholdMember(user_id=user.id, household_id=h.id)
    m.household_id = h.id
    s.add(m)
    s.commit()
    return h


def leave(s, user: User) -> Household:
    m = s.get(HouseholdMember, user.id)
    if m:
        s.delete(m)
        s.commit()
    return household_of(s, user)


def aisle_order(h: Household, store: str | None = None) -> list[str]:
    saved = (h.aisle_orders or {}).get(store or h.store) or []
    return [a for a in saved if a in ALL_AISLES] + [a for a in ALL_AISLES if a not in saved]


# ------------------------------------------------------------------ pantry
def finalise_pantry(s, h: Household, today: date) -> None:
    """Take finished weeks' planned use off the pantry."""
    rows = s.execute(select(PantryUse, ShoppingList).join(ShoppingList, PantryUse.list_id == ShoppingList.id)
                     .where(ShoppingList.household_id == h.id)).all()
    changed = False
    for use, lst in rows:
        if lst.week_start + timedelta(days=7) <= today:
            p = s.get(PantryItem, use.pantry_id)
            if p and p.amount is not None:
                p.amount = round(p.amount - use.amount, 1)
                if p.amount <= 0.5 and not p.staple:
                    s.delete(p)
            s.delete(use)
            changed = True
    if changed:
        s.commit()


def pantry_json(s, h: Household, today: date) -> dict:
    finalise_pantry(s, h, today)
    items = s.scalars(select(PantryItem).where(PantryItem.household_id == h.id)
                      .order_by(PantryItem.staple.desc(), PantryItem.name)).all()
    out = []
    for p in items:
        planned = sum(u.amount for u in s.scalars(select(PantryUse).where(PantryUse.pantry_id == p.id)))
        out.append({"id": p.id, "name": p.name, "ingredient": p.ingredient, "staple": p.staple,
                    "amount": p.amount, "unit": p.unit,
                    "text": "always have" if p.staple else (fmt_amount(p.amount, p.unit) if p.amount is not None else "some"),
                    "planned": round(planned, 1) or None,
                    "planned_text": fmt_amount(planned, p.unit) if planned else None,
                    "available_from": p.available_from.isoformat() if p.available_from else None,
                    "expires_on": p.expires_on.isoformat() if p.expires_on else None,
                    "expired": bool(p.expires_on and p.expires_on < today),
                    "source": p.source})
    return {"items": out, "staple_suggestions": [
        {"ingredient": i, "label": _shop_label(i)} for i in ("olive_oil", "peanut_butter", "oats", "rice_brown", "pasta")
        if not any(p.ingredient == i and p.staple for p in items)]}


def add_pantry(s, h: Household, text: str, staple: bool = False, expires_on: date | None = None,
               source: str = "manual", available_from: date | None = None, from_item_id: int | None = None,
               ingredient: str | None = None, amount: float | None = None) -> PantryItem:
    e = parse_entry(text)
    ing = ingredient or match_ingredient(e["name"])
    unit = ing_unit(ing) if ing else (e["unit"] or "item")
    if amount is None:
        amount = to_ing_unit(ing, e["qty"], e["unit"]) if ing else e["qty"]
    name = _shop_label(ing) if ing else e["label"]
    if ing and not staple and source == "manual":  # one row per food: typing it again updates the amount
        p = s.scalars(select(PantryItem).where(PantryItem.household_id == h.id, PantryItem.ingredient == ing,
                                               PantryItem.source == "manual", PantryItem.staple.is_(False))).first()
        if p:
            p.amount = amount if amount is not None else p.amount
            p.expires_on = expires_on or p.expires_on
            p.updated_at = datetime.utcnow()
            h.pantry_version = (h.pantry_version or 0) + 1
            s.commit()
            return p
    p = PantryItem(household_id=h.id, ingredient=ing, name=name, amount=None if staple else amount, unit=unit,
                   staple=staple, expires_on=expires_on, source=source, available_from=available_from,
                   from_item_id=from_item_id)
    s.add(p)
    h.pantry_version = (h.pantry_version or 0) + 1
    s.commit()
    return p


def _have(s, h: Household, list_id: int | None) -> tuple[list[dict], set[str]]:
    items = s.scalars(select(PantryItem).where(PantryItem.household_id == h.id)).all()
    staples = {p.ingredient for p in items if p.staple and p.ingredient}
    have = []
    for p in items:
        if p.staple or not p.ingredient or p.amount is None:
            continue
        other = sum(u.amount for u in s.scalars(select(PantryUse).where(PantryUse.pantry_id == p.id,
                                                                         PantryUse.list_id != (list_id or -1))))
        amt = p.amount - other
        unit = ing_unit(p.ingredient)
        if unit == "item" and SHOP[p.ingredient].pack_g:
            amt *= SHOP[p.ingredient].pack_g  # shopping.py counts items in pack grams
        if amt > 0:
            have.append({"id": p.id, "ingredient": p.ingredient, "amount": amt,
                         "from": p.available_from.isoformat() if p.available_from else None,
                         "until": p.expires_on.isoformat() if p.expires_on else None})
    return have, staples


# ------------------------------------------------------------------ build and reconcile
def _plans_for(s, h: Household, week_start: date) -> dict[int, Plan]:
    out = {}
    for m in members(s, h):
        row = s.scalars(select(Plan).where(Plan.user_id == m.user_id, Plan.start >= week_start,
                                           Plan.start < week_start + timedelta(days=7))
                        .order_by(Plan.created_at.desc(), Plan.id.desc())).first()
        if row:
            out[m.user_id] = row
    return out


def _signature(s, h: Household, plans: dict[int, Plan]) -> dict:
    return {"plans": {str(k): v.id for k, v in sorted(plans.items())}, "pantry": h.pantry_version or 0}


def get_list(s, h: Household, week_start: date, today: date | None = None) -> ShoppingList:
    """The household's list for the week, rebuilt first if a plan or the pantry changed.
    Weeks that are over are left as they were."""
    today = today or date.today()
    finalise_pantry(s, h, today)
    lst = s.scalars(select(ShoppingList).where(ShoppingList.household_id == h.id,
                                               ShoppingList.week_start == week_start)).first()
    if not lst:
        try:
            lst = ShoppingList(household_id=h.id, week_start=week_start, version=0, built_from={}, meta={})
            s.add(lst)
            s.commit()
        except IntegrityError:  # another request opened this week's list at the same moment
            s.rollback()
            lst = s.scalars(select(ShoppingList).where(ShoppingList.household_id == h.id,
                                                       ShoppingList.week_start == week_start)).one()
    if week_start + timedelta(days=7) <= today and lst.version:
        return lst
    plans = _plans_for(s, h, week_start)
    sig = _signature(s, h, plans)
    if sig != lst.built_from or not lst.version:
        rebuild(s, h, lst, plans, sig)
    return lst


def rebuild(s, h: Household, lst: ShoppingList, plans: dict[int, Plan], sig: dict) -> None:
    # Claim the list first: the UPDATE takes the write lock, so two requests can't rebuild at once.
    # The loser sees the version moved, and uses the winner's list.
    seen = lst.version or 0
    s.commit()
    got = s.execute(update(ShoppingList).where(ShoppingList.id == lst.id, ShoppingList.version == seen)
                    .values(version=seen + 1)).rowcount
    if not got:
        s.rollback()
        s.refresh(lst)
        return
    lst.version = seen  # set again below, after the rebuild
    days = sorted((d for p in plans.values() for d in p.body["days"]), key=lambda d: d["date"])
    have, staples = _have(s, h, lst.id)
    for u in s.scalars(select(PantryUse).where(PantryUse.list_id == lst.id)):
        s.delete(u)
    if days:
        first = min(d["date"] for d in days)
        raw = shopping_list({"days": days}, first, have=have, staples=staples)
    else:
        raw = {"shop_date": (lst.week_start - timedelta(days=1)).isoformat(), "first_day": lst.week_start.isoformat(),
               "main": [], "top_ups": [], "notes": [], "pantry_used": [], "from_pantry": [], "staples": []}
    per_pantry: dict[int, float] = {}
    for u in raw["pantry_used"]:
        if u["id"] is not None:
            per_pantry[u["id"]] = per_pantry.get(u["id"], 0) + u["amount"]
    for pid, amt in per_pantry.items():
        p = s.get(PantryItem, pid)
        if p.unit == "item" and p.ingredient and SHOP[p.ingredient].pack_g:
            amt = amt / SHOP[p.ingredient].pack_g
        s.add(PantryUse(list_id=lst.id, pantry_id=pid, amount=round(amt, 2)))

    fresh: dict[str, dict] = {}
    for a in raw["main"]:
        for ln in a["items"]:
            fresh[f"{ln['ingredient']}@main"] = {**ln, "trip": raw["shop_date"]}
    for t in raw["top_ups"]:
        for ln in t["items"]:
            fresh[f"{ln['ingredient']}@{t['date']}"] = {**ln, "trip": t["date"]}

    existing = {it.key: it for it in s.scalars(select(ListItem).where(ListItem.list_id == lst.id))}
    for key, ln in fresh.items():
        ing = ln["ingredient"]
        unit = ing_unit(ing)
        need = float(ln.get("packs") or 0) if unit == "item" else float(ln["grams_eaten"]) * ln["buy_factor"]
        it = existing.pop(key, None)
        if it is None:
            it = ListItem(list_id=lst.id, key=key, kind="plan", ingredient=ing, extra=0, extra_texts=[])
            s.add(it)
        elif it.checked and it.bought_need is not None and need > it.bought_need + _tolerance(it, unit):
            more_key = key + "#more"
            more = existing.pop(more_key, None) or ListItem(list_id=lst.id, key=more_key, kind="plan",
                                                            ingredient=ing, extra=0, extra_texts=[])
            _fill(more, ln, need - it.bought_need, unit)
            more.label, more.trip = f"{ln['label']} (more, plan changed)", ln["trip"]
            s.add(more)
        if not it.checked:
            _fill(it, ln, need, unit)
        else:  # bought already: keep what was bought, refresh which meals use it
            it.meals, it.last_used, it.stale = ln["meals"], ln["last_used"], False
        it.trip = ln["trip"]
    for key, it in existing.items():
        if it.kind != "plan":
            continue
        if it.checked:
            it.stale = True  # bought, and the new plan doesn't need it any more: keep it visible
        elif it.extra or it.extra_texts:  # the plan dropped it but the user added some: keep theirs
            it.kind, it.need, it.key = "own", 0, f"own:{norm_name(it.label)}"
        else:
            s.delete(it)
    lst.meta = {"shop_date": raw["shop_date"], "first_day": raw["first_day"], "notes": raw["notes"],
                "staples": raw["staples"], "from_pantry": raw["from_pantry"],
                "plans": {str(k): {"plan_id": v.id, "start": v.start.isoformat()} for k, v in plans.items()}}
    lst.built_from = sig
    lst.version = (lst.version or 0) + 1
    lst.updated_at = datetime.utcnow()
    s.commit()


def _tolerance(it: ListItem, unit: str) -> float:
    return 0.5 if unit == "item" else max(10.0, 0.05 * (it.bought_need or 0))


def _fill(it: ListItem, ln: dict, need: float, unit: str) -> None:
    ing = ln["ingredient"]
    sh = SHOP[ing]
    it.label, it.aisle, it.search = ln["label"], ln["aisle"], ln.get("search") or search_term(ing)
    it.unit, it.need = unit, round(need, 1)
    # pack size only when the plan line is sold in packs: dried lentils have no can size
    it.pack_g = sh.pack_g if (ln.get("pack") and sh.pack_g and unit != "item") else None
    it.pack_name = ln.get("pack") or None
    it.meals, it.last_used, it.note = ln["meals"], ln["last_used"], ln.get("note")
    it.keeps_days = ln.get("keeps_days")
    it.text = ln["text"]
    it.stale = False
    it.buy_as = ln.get("buy_as") or None
    it.approx = ln.get("buy_factor", 1.0) != 1.0


# ------------------------------------------------------------------ JSON, text, links
def links(search: str) -> dict:
    return {k: STORES[k]["search"].format(q=quote(search)) for k in ONLINE_STORES}


def _prices(s, h: Household) -> dict[tuple[str, str], Price]:
    return {(p.key, p.store): p for p in s.scalars(select(Price).where(Price.household_id == h.id))}


def _price_key(it: ListItem) -> str:
    return it.ingredient if it.ingredient else f"own:{norm_name(it.label)}"


def _qty_for_price(it: ListItem, unit: str) -> float | None:
    if it.qty_override:
        return None
    total = (it.need or 0) + (it.extra or 0)
    if unit == "pack":
        return line_packs(it)
    if unit == "item":
        return total if it.unit == "item" else (1 if total == 0 and it.kind == "own" else None)
    if unit == it.unit:
        return total or None
    return None


def estimate(s, h: Household, it: ListItem, prices=None) -> dict | None:
    prices = prices if prices is not None else _prices(s, h)
    key = _price_key(it)
    p = prices.get((key, h.store)) or next((v for (k, st), v in prices.items() if k == key), None)
    if not p:
        return None
    q = _qty_for_price(it, p.unit)
    if q is None:
        return None
    return {"cents": int(round(p.cents_per_unit * q)), "store": p.store, "other_store": p.store != h.store}


def item_json(s, h: Household, it: ListItem, names: dict[int, str], prices) -> dict:
    label = it.label[:1].upper() + it.label[1:] if it.label else it.label
    return {"id": it.id, "kind": it.kind, "ingredient": it.ingredient, "label": label,
            "text": line_text(it), "plan_text": it.text if it.kind == "plan" else None,
            "edited": bool(it.qty_override or it.extra or it.extra_texts),
            "aisle": it.user_aisle or it.aisle, "meals": it.meals or [], "note": it.note, "user_note": it.user_note,
            "keeps_days": it.keeps_days, "last_used": it.last_used, "trip": it.trip,
            "checked": it.checked, "checked_by": names.get(it.checked_by) if it.checked_by else None,
            "stale": it.stale, "removed": it.removed, "packs": line_packs(it),
            "links": links(it.search or it.label), "price": estimate(s, h, it, prices)}


def list_json(s, h: Household, lst: ShoppingList, viewer: int | None = None) -> dict:
    mem = members(s, h)
    names = {m.user_id: (m.name or ("You" if m.user_id == viewer else f"Member {i + 1}")) for i, m in enumerate(mem)}
    prices = _prices(s, h)
    items = s.scalars(select(ListItem).where(ListItem.list_id == lst.id).order_by(ListItem.position, ListItem.id)).all()
    order = aisle_order(h)
    meta = lst.meta or {}
    shop_date = meta.get("shop_date") or (lst.week_start - timedelta(days=1)).isoformat()
    trips: dict[str, dict] = {}
    removed = []
    for it in items:
        j = item_json(s, h, it, names, prices)
        if it.removed:
            removed.append(j)
            continue
        trip = it.trip if it.trip and it.trip > shop_date else shop_date
        t = trips.setdefault(trip, {"date": trip, "main": trip == shop_date, "aisles": {}})
        t["aisles"].setdefault(j["aisle"], []).append(j)
    trip_list = []
    for d in sorted(trips):
        t = trips[d]
        t["aisles"] = [{"aisle": a, "items": sorted(t["aisles"][a], key=lambda j: (j["checked"], j["label"].lower()))}
                       for a in order if a in t["aisles"]]
        trip_list.append(t)
    live = [i for i in items if not i.removed]
    est = [estimate(s, h, i, prices) for i in live if not i.stale]
    priced = [e for e in est if e]
    return {"id": lst.id, "week_start": lst.week_start.isoformat(), "version": lst.version,
            "shop_date": shop_date, "store": h.store, "stores": [{"id": k, "name": v["name"], "search": bool(v["search"])}
                                                                    for k, v in STORES.items()],
            "aisles": order, "trips": trip_list, "removed": removed,
            "staples": meta.get("staples", []), "from_pantry": meta.get("from_pantry", []),
            "notes": meta.get("notes", []), "planned_by": len(meta.get("plans", {})), "members": len(mem),
            "counts": {"total": len(live), "checked": sum(1 for i in live if i.checked)},
            "cost": {"cents": sum(e["cents"] for e in priced), "priced": len(priced),
                     "of": len([i for i in live if not i.stale]),
                     "source": "Prices you entered (what you paid). Supermarkets don't publish a price feed."},
            "share_token": lst.share_token}


def to_text(data: dict, include_checked: bool = False) -> str:
    """Plain-text list for the share sheet: Messages, WhatsApp, Notes, Reminders (paste)."""
    lines = [f"Shopping list, week of {data['week_start']}"]
    for t in data["trips"]:
        head = f"Main shop {t['date']}" if t["main"] else f"Top-up shop {t['date']}"
        body = []
        for a in t["aisles"]:
            rows = [i for i in a["items"] if include_checked or not i["checked"]]
            if not rows:
                continue
            body.append(f"\n{a['aisle']}")
            for i in rows:
                note = f" ({i['user_note']})" if i.get("user_note") else ""
                body.append(f"{'☑' if i['checked'] else '☐'} {i['label']}: {i['text']}{note}" if i["text"]
                            else f"{'☑' if i['checked'] else '☐'} {i['label']}{note}")
        if body:
            lines.append(f"\n== {head} ==")
            lines.extend(body)
    if data.get("staples"):
        lines.append("\nAlready in the pantry: " + ", ".join(x["label"] for x in data["staples"]))
    return "\n".join(lines).strip() + "\n"


# ------------------------------------------------------------------ ops (also replayed from offline phones)
class OpError(ValueError):
    pass


def apply_ops(s, h: Household, lst: ShoppingList, ops: list[dict], user_id: int | None,
              today: date | None = None) -> list[dict]:
    results = []
    for op in ops:
        if not isinstance(op, dict):
            results.append({"op_id": None, "ok": False, "error": "Each change must be an object."})
            continue
        oid = str(op.get("op_id") or "")[:64]
        if oid and s.scalars(select(AppliedOp).where(AppliedOp.list_id == lst.id, AppliedOp.op_id == oid)).first():
            results.append({"op_id": oid, "ok": True, "duplicate": True})
            continue
        try:
            r = _apply(s, h, lst, op, user_id, today or date.today())
            ok = {"op_id": oid, "ok": True, **(r or {})}
        except OpError as e:
            s.rollback()
            ok = {"op_id": oid, "ok": False, "error": str(e)}
        if oid:
            s.add(AppliedOp(op_id=oid, list_id=lst.id))
        lst.version = (lst.version or 0) + 1
        lst.updated_at = datetime.utcnow()
        try:
            s.commit()
        except IntegrityError:  # the same op arrived twice at once: the other copy was applied
            s.rollback()
            s.refresh(lst)
            ok = {"op_id": oid, "ok": True, "duplicate": True}
        results.append(ok)
    return results


MAX_QTY = {"g": 100_000, "mL": 100_000, "item": 1000}  # 100 kg, 100 L, 1000 items


def _str(op: dict, key: str, limit: int = 120) -> str:
    v = op.get(key)
    if v is None:
        return ""
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise OpError(f"'{key}' must be text.")
    v = str(v).strip()
    if len(v) > limit:
        raise OpError(f"'{key}' is too long.")
    return v


def _item(s, lst: ShoppingList, item_id) -> ListItem:
    try:
        n = int(item_id)
    except (TypeError, ValueError):
        raise OpError("That item isn't on this list any more.")
    it = s.get(ListItem, n)
    if not it or it.list_id != lst.id:
        raise OpError("That item isn't on this list any more.")
    return it


def _apply(s, h, lst, op, user_id, today):
    kind = op.get("type")
    if kind == "check":
        it = _item(s, lst, op.get("item_id"))
        want = bool(op.get("checked", True))
        if want and not it.checked:
            it.checked, it.checked_by, it.checked_at = True, user_id, datetime.utcnow()
            it.bought_need = (it.need or 0) + (it.extra or 0)
            if op.get("bought"):
                return _leftover(s, h, lst, it, _str(op, "bought", 40))
        elif not want and it.checked:
            it.checked, it.checked_by, it.checked_at, it.bought_need = False, None, None, None
            for p in s.scalars(select(PantryItem).where(PantryItem.from_item_id == it.id)):
                for u in s.scalars(select(PantryUse).where(PantryUse.pantry_id == p.id)):
                    s.delete(u)
                s.delete(p)
                h.pantry_version = (h.pantry_version or 0) + 1
            if it.stale:
                s.delete(it)
        return None
    if kind == "add":
        trip = _str(op, "trip", 10) or None
        if trip:
            try:
                d = date.fromisoformat(trip)
            except ValueError:
                raise OpError("That shop date isn't a date.")
            if not (lst.week_start - timedelta(days=1) <= d <= lst.week_start + timedelta(days=6)):
                raise OpError("That shop date isn't in this list's week.")
        return {"item_id": add_item(s, h, lst, _str(op, "text"), user_id, trip).id}
    if kind == "edit":
        it = _item(s, lst, op.get("item_id"))
        if "qty" in op:
            it.qty_override = _str(op, "qty", 80) or None
        if "note" in op:
            it.user_note = _str(op, "note", 300) or None
        if "aisle" in op:
            a = _str(op, "aisle", 40)
            if a and a not in ALL_AISLES:
                raise OpError("Unknown aisle")
            it.user_aisle = a or None
        if "label" in op and it.kind == "own" and _str(op, "label"):
            it.label = _str(op, "label")
            it.search = it.label
        return None
    if kind in ("remove", "restore"):
        it = _item(s, lst, op.get("item_id"))
        if kind == "remove" and it.kind == "own" and not it.checked:
            s.delete(it)
        else:
            it.removed = kind == "remove"
        return None
    if kind == "have":  # "I already have this": it goes in the pantry and comes off the list
        it = _item(s, lst, op.get("item_id"))
        if it.kind != "plan" or not it.ingredient:
            it.removed = True
            return None
        amt = (it.need or 0) + (it.extra or 0)
        add_pantry(s, h, it.label, ingredient=it.ingredient, amount=amt + _existing(s, h, it.ingredient),
                   expires_on=None)
        s.flush()
        rebuild(s, h, lst, _plans_for(s, h, lst.week_start), _signature(s, h, _plans_for(s, h, lst.week_start)))
        return None
    if kind == "price":
        it = _item(s, lst, op.get("item_id"))
        try:
            cents = float(op.get("cents"))
        except (TypeError, ValueError):
            cents = -1
        if not (0 <= cents <= 100000) or cents != cents:
            raise OpError("Enter the price in cents, 0 to 100000.")
        store = _str(op, "store", 32) or h.store
        if store not in STORES:
            raise OpError("Unknown store")
        key = _price_key(it)
        if it.qty_override:
            unit, q = "item", 1.0
        elif line_packs(it) and it.unit != "item":
            unit, q = "pack", line_packs(it)
        elif it.unit == "item":
            unit, q = "item", (it.need or 0) + (it.extra or 0) or 1
        elif (it.need or 0) + (it.extra or 0) > 0:
            unit, q = it.unit, (it.need or 0) + (it.extra or 0)
        else:
            unit, q = "item", 1
        p = s.scalars(select(Price).where(Price.household_id == h.id, Price.key == key, Price.store == store)).first() \
            or Price(household_id=h.id, key=key, store=store)
        p.cents_per_unit, p.unit, p.updated_at = float(cents) / q, unit, datetime.utcnow()
        s.add(p)
        return None
    if kind == "clear_checked":
        for it in s.scalars(select(ListItem).where(ListItem.list_id == lst.id, ListItem.checked.is_(True))):
            if it.kind == "own":
                s.delete(it)
            else:
                it.removed = True
        return None
    if kind == "uncheck_all":
        for it in s.scalars(select(ListItem).where(ListItem.list_id == lst.id, ListItem.checked.is_(True))):
            _apply(s, h, lst, {"type": "check", "item_id": it.id, "checked": False}, user_id, today)
        return None
    raise OpError(f"Unknown change: {kind}")


def _existing(s, h, ing) -> float:
    p = s.scalars(select(PantryItem).where(PantryItem.household_id == h.id, PantryItem.ingredient == ing,
                                           PantryItem.source == "manual", PantryItem.staple.is_(False))).first()
    return p.amount or 0 if p else 0


def _leftover(s, h, lst, it: ListItem, bought_text: str) -> dict:
    """Ticked with what was actually bought ('1 kg'): what the week won't use goes in the
    pantry for next week, if it keeps that long."""
    e = _checked_entry(bought_text if re.search(r"[a-z]", bought_text.lower()) else bought_text + " " + it.unit)
    if not it.ingredient:
        return {"leftover": None}
    amt = to_ing_unit(it.ingredient, e["qty"], e["unit"])
    if amt is None:
        raise OpError("Couldn't read that amount. Try '1 kg', '500 g', '2 L' or '12'.")
    spare = amt - ((it.need or 0) + (it.extra or 0))
    if spare <= (0.5 if it.unit == "item" else 10):
        return {"leftover": None}
    keeps = it.keeps_days or 0
    nxt = lst.week_start + timedelta(days=7)
    trip = date.fromisoformat(it.trip)
    expires = trip + timedelta(days=keeps) if keeps else None
    if expires and expires < nxt:
        return {"leftover": None, "why": f"Won't keep until next week ({keeps} days)."}
    p = add_pantry(s, h, it.label, ingredient=it.ingredient, amount=round(spare, 1), source="leftover",
                   available_from=nxt, expires_on=expires, from_item_id=it.id)
    return {"leftover": {"pantry_id": p.id, "text": fmt_amount(spare, it.unit)}}


def _checked_entry(text: str) -> dict:
    """parse_entry, refusing amounts nobody buys: zero, negative or absurd."""
    if re.search(r"(^|\s)-\s*\d", text):
        raise OpError("Amounts can't be negative.")
    e = parse_entry(text)
    if e["qty"] is not None:
        if not (e["qty"] > 0):
            raise OpError("Amounts have to be more than zero.")
        if e["qty"] > MAX_QTY[e["unit"] or "item"]:
            raise OpError("That amount is too big for one shop.")
    if re.search(r"\d[eE]\d", text):
        raise OpError("Couldn't read that amount.")
    return e


def add_item(s, h: Household, lst: ShoppingList, text: str, user_id: int | None, trip: str | None = None) -> ListItem:
    if not text.strip():
        raise OpError("Type what to add, like '2 L milk' or 'dishwashing liquid'.")
    if len(text) > 120:
        raise OpError("That's a bit long for one item.")
    e = _checked_entry(text)
    items = s.scalars(select(ListItem).where(ListItem.list_id == lst.id)).all()
    shop_date = (lst.meta or {}).get("shop_date") or (lst.week_start - timedelta(days=1)).isoformat()
    trip = trip or shop_date
    in_list = {i.ingredient for i in items if i.ingredient}
    ing = match_ingredient(e["name"], in_list)
    if ing:
        key = f"{ing}@main" if trip == shop_date else f"{ing}@{trip}"
        it = next((i for i in items if i.key == key), None) or next(
            (i for i in items if i.key == f"own:{ing}"), None)
        amt = to_ing_unit(ing, e["qty"], e["unit"])
        if it is None:
            sh = SHOP[ing]
            it = ListItem(list_id=lst.id, key=f"own:{ing}", kind="own", ingredient=ing, trip=trip,
                          label=_shop_label(ing), aisle=sh.aisle, search=search_term(ing), unit=ing_unit(ing),
                          need=0, extra=0, extra_texts=[], pack_g=sh.pack_g if ing_unit(ing) != "item" and sh.pack_g else None,
                          pack_name=sh.pack_name or None, meals=[], added_by=user_id, text="")
            s.add(it)
        if it.removed:
            it.removed = False
        if it.checked:  # adding more of something already bought: it needs buying again
            it.checked, it.checked_by, it.bought_need = False, None, None
            it.need = 0 if it.kind == "plan" else it.need
        if amt is not None:
            it.extra = round((it.extra or 0) + amt, 1)
        elif e["qty"] is not None:
            it.extra_texts = [*(it.extra_texts or []), f"{e['qty']:g}{'' if e['unit'] == 'item' else ' ' + e['unit']}"]
        elif not (it.need or it.extra or it.extra_texts):
            it.extra = 1 if it.unit == "item" else 0
        s.flush()
        return it
    # not a plan food: merge with the same hand-added item, adding up amounts in the same unit
    key = f"own:{norm_name(e['name'])}"
    it = next((i for i in items if i.key == key), None)
    if it is None:
        unit = e["unit"] or "item"
        it = ListItem(list_id=lst.id, key=key, kind="own", ingredient=None, trip=trip, label=e["label"].strip() or text,
                      aisle=guess_aisle(e["name"]), search=e["name"], unit=unit, need=0,
                      extra=e["qty"] if e["qty"] is not None else 1, extra_texts=[], meals=[], added_by=user_id, text="")
        s.add(it)
    else:
        it.removed = False
        if it.checked:
            it.checked, it.checked_by, it.extra, it.extra_texts = False, None, 0, []
        q = e["qty"] if e["qty"] is not None else (1 if it.unit == "item" else None)
        if q is not None and (e["unit"] or "item") == it.unit:
            it.extra = round((it.extra or 0) + q, 1)
        elif e["qty"] is not None and it.extra == 0 and not it.extra_texts:
            it.unit, it.extra = e["unit"] or "item", e["qty"]
        elif e["qty"] is not None:
            it.extra_texts = [*(it.extra_texts or []), f"{e['qty']:g}{'' if e['unit'] == 'item' else ' ' + e['unit']}"]
    s.flush()
    return it


def ensure_share_token(s, lst: ShoppingList, reset: bool = False) -> str:
    if reset or not lst.share_token:
        lst.share_token = secrets.token_urlsafe(18)
        s.commit()
    return lst.share_token
