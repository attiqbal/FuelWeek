"""Weekly shopping list and freshness order for a meal plan.

Idea adapted from two MIT-licensed community projects (no code or data copied):
- cooklang/cooklang-skills: merge one ingredient across all recipes into one line and
  group the list by supermarket aisle.
- nativeName/nutrition-coach-skill: shop by how fast food spoils, so fresh food is bought
  close to when it is eaten and nothing is thrown out.

Nothing here is a nutrient value. Nutrients still come only from AFCD (nutrition.py).
The numbers below are shopping and storage guides:
- keeps_days: about how long the food keeps in the fridge after you buy it (raw, as
  bought). Raw meat, fish and seafood follow NSW Food Authority and FSANZ guidance
  (eat within 1 to 3 days, or freeze). Fresh produce figures are typical home-storage
  times. 0 = shelf-stable or frozen, keeps all week. [APD: food-safety review]
- buy_factor: as-bought weight per gram as eaten, for cooked foods (rice is bought dry,
  chicken raw) and foods with peel, shell or trimmings. Approximate, so the list says
  "about". It only sizes the shop; it never changes a nutrient figure.
- pack_g: one pack, can or item, to round the list up to something you can buy.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from .ingredients import INGREDIENTS

AISLES = ["Fruit and veg", "Meat and seafood", "Dairy and eggs", "Fridge", "Bakery", "Pantry", "Freezer"]
LEFTOVERS_NOTE = ("Cooked leftovers: cool and refrigerate within 2 hours and eat within 3 days. "
                  "Cooked rice and pasta: eat within 2 days, or freeze. (NSW Food Authority)")
THAW_NOTE = "Thaw frozen meat, chicken and fish in the fridge overnight, not on the bench."


@dataclass(frozen=True)
class Shop:
    aisle: str
    keeps_days: int  # 0 = shelf-stable or frozen
    buy_factor: float = 1.0
    buy_as: str = ""  # how it is bought, when different from how it is eaten
    pack_g: float = 0  # grams (or mL) per pack/can/item
    pack_name: str = ""
    per_use: bool = False  # count items per meal (one wrap per wrap meal), not from the total
    freezable: bool = False  # raw meat/fish: freeze on shopping day instead of a top-up shop


S = Shop
SHOP: dict[str, Shop] = {
    # grains
    "oats": S("Pantry", 0),
    "bread_wholemeal": S("Bakery", 7, pack_g=650, pack_name="loaf"),
    "wrap": S("Bakery", 14, pack_g=65, pack_name="wrap", per_use=True),  # AUSNUT regular wrap ~66 g
    "rice_brown": S("Pantry", 0, 0.4, "dry"),
    "rice_white": S("Pantry", 0, 0.4, "dry"),
    "pasta": S("Pantry", 0, 0.45, "dry"),
    "quinoa": S("Pantry", 0, 0.4, "dry"),
    # vegetables
    "broccoli": S("Fruit and veg", 5, 1.3),
    "carrot": S("Fruit and veg", 21, 1.1),
    "spinach": S("Fruit and veg", 3),
    "lettuce": S("Fruit and veg", 5, 1.2),
    "tomato": S("Fruit and veg", 5),
    "tomato_canned": S("Pantry", 0, pack_g=400, pack_name="400 g can"),
    "cucumber": S("Fruit and veg", 5),
    "capsicum": S("Fruit and veg", 7, 1.15),
    "zucchini": S("Fruit and veg", 5, 1.05),
    "corn": S("Freezer", 0, buy_as="frozen"),
    "onion": S("Fruit and veg", 30, 1.1),
    "sweet_potato": S("Fruit and veg", 21, 1.2),
    "potato": S("Fruit and veg", 21, 1.15),
    "mixed_veg": S("Freezer", 0, buy_as="frozen"),
    "peas": S("Freezer", 0, buy_as="frozen"),
    # fruit
    "banana": S("Fruit and veg", 5, 1.5, "with peel"),
    "strawberry": S("Fruit and veg", 3, 1.05),
    "blueberry": S("Fruit and veg", 5),
    "mango": S("Fruit and veg", 4, 1.45, "whole"),
    "apple": S("Fruit and veg", 21, 1.1),
    "orange": S("Fruit and veg", 14, 1.35, "with peel"),
    "watermelon": S("Fruit and veg", 5, 1.9, "with rind"),
    # protein foods
    "egg": S("Dairy and eggs", 28, pack_g=52, pack_name="egg"),
    "chicken": S("Meat and seafood", 2, 1.33, "raw", freezable=True),
    "beef_lean": S("Meat and seafood", 3, 1.33, "raw", freezable=True),
    "beef_mince": S("Meat and seafood", 2, 1.33, "raw", freezable=True),
    "salmon": S("Meat and seafood", 2, 1.2, "raw", freezable=True),
    "tuna_canned": S("Pantry", 0, pack_g=130, pack_name="185 g can"),
    # cooked prawns are usually sold already thawed: don't refreeze, buy them close to use
    "prawns": S("Meat and seafood", 2, 2.0, "cooked, in shell"),
    "tofu": S("Fridge", 10),
    "chickpeas": S("Pantry", 0, pack_g=240, pack_name="400 g can"),
    "lentils": S("Pantry", 0, pack_g=240, pack_name="400 g can"),
    "almonds": S("Pantry", 0),
    "peanut_butter": S("Pantry", 0),
    # dairy
    "milk": S("Dairy and eggs", 7, pack_g=1000, pack_name="1 L bottle"),
    "yoghurt": S("Dairy and eggs", 10),
    "cheese": S("Dairy and eggs", 28),
    "feta": S("Dairy and eggs", 10),
    # other
    "olive_oil": S("Pantry", 0),
    "avocado": S("Fruit and veg", 4, 1.4, "whole"),
    "hummus": S("Fridge", 7),
}


# When the AFCD food an ingredient resolved to is not canned, it is bought dry and cooked at home,
# so the list follows the food the nutrients come from.
DRY_IF_NOT_CANNED = {
    "lentils": S("Pantry", 0, 0.4, "dried"),
    "chickpeas": S("Pantry", 0, 0.4, "dried"),
}


# What to type into a supermarket search box. Most labels work as they are; these don't.
SEARCH = {
    "rice_brown": "brown rice", "rice_white": "white rice", "pasta": "pasta", "quinoa": "quinoa",
    "bread_wholemeal": "wholemeal bread", "wrap": "wholemeal wraps", "tomato_canned": "diced tomatoes no added salt",
    "corn": "frozen corn kernels", "mixed_veg": "frozen mixed vegetables", "peas": "frozen peas",
    "chicken": "chicken breast fillets", "beef_lean": "lean beef steak", "beef_mince": "lean beef mince",
    "salmon": "salmon fillets", "tuna_canned": "tuna in springwater", "prawns": "cooked prawns",
    "chickpeas": "chickpeas", "lentils": "lentils", "milk": "reduced fat milk", "yoghurt": "natural greek yoghurt",
    "cheese": "light cheddar cheese", "spinach": "baby spinach", "egg": "free range eggs",
}


def search_term(ing: str, sh: Shop | None = None) -> str:
    if ing in SEARCH:
        term = SEARCH[ing]
        if sh is not None and sh.buy_as == "dried" and ing in DRY_IF_NOT_CANNED:
            term = f"dried {term}"
        return term
    return _shop_label(ing)


def keeps_days(ingredient: str) -> int:
    return SHOP[ingredient].keeps_days


def out_of_date(ingredient: str, age_days: int) -> bool:
    """True when a food bought age_days before it is eaten won't still be fresh.
    The main shop is the day before the plan's first day, so day 1 of the plan is age 1."""
    k = SHOP[ingredient].keeps_days
    return k > 0 and age_days > k


def _shop_for(ing: str, afcd_name: str | None) -> Shop:
    if ing in DRY_IF_NOT_CANNED and afcd_name and "canned" not in afcd_name.lower():
        return DRY_IF_NOT_CANNED[ing]
    return SHOP[ing]


def _shop_label(ing: str) -> str:
    return (INGREDIENTS[ing].label or ing).replace(", cooked", "").replace(", canned, drained", "")


PACK_SLACK = 0.15  # don't buy another whole can or bottle for the last 15% of one


def _amount(ing: str, grams_eaten: float, sh: Shop | None = None, uses: list[float] | None = None) -> dict:
    sh = sh or SHOP[ing]
    buy = grams_eaten * sh.buy_factor
    unit = "mL" if ing == "milk" else "g"
    out = {"grams_eaten": round(grams_eaten), "buy_amount": int(math.ceil(buy / 10) * 10), "unit": unit}
    if sh.pack_g:
        if sh.per_use and uses:
            n = sum(max(1, round(g * sh.buy_factor / sh.pack_g)) for g in uses)
        else:
            n = max(1, math.ceil(round(buy / sh.pack_g - PACK_SLACK, 2)))
        out["packs"] = n
        out["pack"] = sh.pack_name
        out["text"] = f"{n} x {sh.pack_name}" if not sh.pack_name.startswith(("egg", "wrap")) \
            else f"{n} {sh.pack_name}{'s' if n != 1 else ''}"
    else:
        approx = "about " if sh.buy_factor != 1.0 else ""
        out["text"] = f"{approx}{out['buy_amount']} {unit}" + (f" {sh.buy_as}" if sh.buy_as else "")
    return out


def _use_pantry(ing: str, sh: Shop, rows: list, have: list[dict], used: list[dict]) -> list:
    """Take food the household already has (pantry, leftovers) off the rows it covers, earliest
    use first. A pantry entry only counts for meals eaten between its from and until dates
    (leftovers count from the week after they were bought, and not after they spoil).
    Amounts in `have` are as-bought (g or mL); counted foods (eggs, wraps) use pack_g per item."""
    stock = [h for h in have if h["ingredient"] == ing and h["amount"] > 0]
    if not stock:
        return rows
    left = {id(h): h["amount"] for h in stock}
    out = []
    for r in sorted(rows, key=lambda r: r[3]):
        age, grams, meal, day = r
        need = grams * sh.buy_factor  # as bought
        if sh.per_use:  # whole items only: a wrap meal needs whole wraps
            need = max(1, round(need / sh.pack_g)) * sh.pack_g
        for h in stock:
            if left[id(h)] <= 0 or (h.get("from") and day < h["from"]) or (h.get("until") and day > h["until"]):
                continue
            take = min(left[id(h)], need)
            if sh.per_use:
                take = math.floor(take / sh.pack_g + 1e-9) * sh.pack_g
            if take <= 0:
                continue
            left[id(h)] -= take
            need -= take
            used.append({"id": h.get("id"), "ingredient": ing, "amount": round(take, 1)})
            if need <= 1e-6:
                break
        if need > 1e-6:
            out.append((age, need / sh.buy_factor, meal, day))
    return out


def shopping_list(plan: dict, first_day: str | None = None, have: list[dict] | None = None,
                  staples: set[str] | frozenset[str] = frozenset()) -> dict:
    """Shopping list for a weekly plan.

    One main shop the day before the first planned day (so day-1 breakfast and overnight oats
    are covered). Fresh food that won't keep until it is eaten goes on dated top-up shops, each
    the day before it is first needed. Raw meat and fish for later in the week: freeze on
    shopping day instead.

    have: food already in the house [{id, ingredient, amount (as bought), from, until}];
    it comes off the list first. staples: ingredients the household always keeps (olive oil);
    they are left off and listed under "staples" so nothing is silently dropped.
    """
    days = plan["days"]
    first = date.fromisoformat(first_day or days[0]["date"])
    shop = first - timedelta(days=1)
    # ingredient -> list of (age at eating, grams, meal name, date)
    uses: dict[str, list[tuple[int, float, str, str]]] = {}
    afcd: dict[str, str] = {}
    for d in days:
        if d["date"] < first.isoformat():
            continue  # already eaten
        age = (date.fromisoformat(d["date"]) - shop).days
        for m in d["meals"]:
            for it in m["items"]:
                uses.setdefault(it["ingredient"], []).append((age, it["grams"], m["name"], d["date"]))
                afcd[it["ingredient"]] = it.get("afcd_name") or ""

    staple_rows = {ing: uses.pop(ing) for ing in list(uses) if ing in staples}
    used: list[dict] = []
    covered: dict[str, float] = {}
    for ing in list(uses):
        before = sum(r[1] for r in uses[ing])
        uses[ing] = _use_pantry(ing, _shop_for(ing, afcd[ing]), uses[ing], have or [], used)
        if not uses[ing]:
            del uses[ing]
        after = sum(r[1] for r in uses.get(ing, []))
        if before - after > 0.5:
            covered[ing] = round(before - after)

    # Each fresh use must be bought in a window: no earlier than `keeps` days before it is eaten,
    # and by the day before. Pick the fewest top-up trips that cover every window (greedy
    # interval stabbing), then buy each use on the latest trip in its window, so it's freshest.
    def window(ing, age):
        sh = _shop_for(ing, afcd[ing])
        if sh.freezable or not sh.keeps_days or age <= sh.keeps_days:
            return None  # main shop is fine
        return (age - sh.keeps_days, age - 1)

    need = sorted({w for ing, rows in uses.items() for r in rows if (w := window(ing, r[0]))},
                  key=lambda w: w[1])
    trips: list[int] = []
    for lo, hi in need:
        if not any(lo <= t <= hi for t in trips):
            trips.append(hi)

    main: dict[str, list] = {a: [] for a in AISLES}
    topups: dict[int, list] = {}
    froze = False
    for ing, rows in sorted(uses.items(), key=lambda kv: (SHOP[kv[0]].keeps_days or 999, kv[0])):
        sh = _shop_for(ing, afcd[ing])
        label = _shop_label(ing)
        batches: dict[int, list] = {}
        for r in rows:
            w = window(ing, r[0])
            bought = 0 if w is None else max(t for t in trips if w[0] <= t <= w[1])
            batches.setdefault(bought, []).append(r)
        for bought, rs in sorted(batches.items()):
            line = {"ingredient": ing, "label": label, "aisle": sh.aisle, "search": search_term(ing, sh),
                    "buy_factor": sh.buy_factor, "buy_as": sh.buy_as,
                    **_amount(ing, sum(r[1] for r in rs), sh, [r[1] for r in rs]),
                    "keeps_days": sh.keeps_days or None, "last_used": max(r[3] for r in rs),
                    "meals": sorted({r[2] for r in rs})}
            if covered.get(ing) and not any(l["ingredient"] == ing for l in main[sh.aisle]) \
                    and not any(l["ingredient"] == ing for t in topups.values() for l in t):
                line["from_pantry_g"] = covered[ing]  # grams as eaten, already in the house
            if bought == 0:
                if sh.freezable and any(out_of_date(ing, r[0]) for r in rs):
                    line["note"] = "Freeze what you won't eat in the next 2 days; thaw in the fridge overnight."
                    froze = True
                main[sh.aisle].append(line)
            else:
                topups.setdefault(bought, []).append(line)

    top_list = [{"date": (shop + timedelta(days=i)).isoformat(), "items": items}
                for i, items in sorted(topups.items())]
    notes = [LEFTOVERS_NOTE]
    if froze:
        notes.append(THAW_NOTE)
    notes.append("Amounts for cooked, peeled or shelled foods are approximate as-bought weights. "
                 "Nutrients in your plan are worked out from AFCD, not from this list.")
    pantry_only = [{"ingredient": ing, "label": _shop_label(ing), "grams_eaten": g}
                   for ing, g in sorted(covered.items())]
    return {"shop_date": shop.isoformat(), "first_day": first.isoformat(),
            "main": [{"aisle": a, "items": main[a]} for a in AISLES if main[a]],
            "top_ups": top_list, "notes": notes, "pantry_used": used, "from_pantry": pantry_only,
            "staples": [{"ingredient": ing, "label": _shop_label(ing),
                         "meals": sorted({r[2] for r in rows})} for ing, rows in sorted(staple_rows.items())]}
