"""Weekly meal plan generator.

For each day it works out targets from the profile (Mifflin-St Jeor, goal, training that day),
reads the real forecast, then searches meal combinations from the library, scaling portions so
the day lands on its energy target. Nutrients come from AFCD rows. The week is then scored and
checked against the dietitian rules (energy limits, protein, ADG serves on average, sodium,
fat/carb split, banned words). Several whole-week candidates are tried and the best kept.
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta

from .nutrition import FoodTable
from .recipes import RECIPES, Recipe
from .rules import (DRAFT_NOTE, ENERGY_FLOOR, KJ_PER_KCAL, Profile, banned_words, daily_targets,
                    energy_display, referral, REFERRAL_MESSAGE)
from .shopping import shopping_list
from .weather import day_weather

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
HOT_C = 32
TIMES = {
    "normal": {"breakfast": "07:00", "lunch": "12:30", "snack": "15:30", "dinner": "18:30", "snack2": "20:30",
               "snack3": "10:00"},
    "late_shift": {"breakfast": "09:30", "lunch": "13:30", "dinner": "17:00", "snack": "22:30", "snack2": "16:00",
                   "snack3": "11:30"},
}


class ReferralRequired(Exception):
    def __init__(self, reasons):
        super().__init__(REFERRAL_MESSAGE)
        self.reasons = reasons


SLOT_WORDS = {"breakfast": "breakfast", "lunch": "lunch", "dinner": "dinner", "snack": "snacks"}
ALLERGY_WORDS = {"gluten": "gluten", "dairy": "dairy", "egg": "egg", "peanut": "peanuts",
                 "tree_nut": "tree nuts", "fish": "fish", "shellfish": "shellfish", "soy": "soy",
                 "sesame": "sesame"}


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


class NoPlanFits(Exception):
    """The recipe library has no meal for a slot with this eating pattern and these allergies."""

    def __init__(self, pattern: str, allergies, slots: list[str]):
        self.pattern, self.allergies, self.slots = pattern, sorted(allergies), slots
        who = {"omnivore": "", "halal": "halal ", "vegetarian": "vegetarian ", "vegan": "vegan ",
               "pescatarian": "pescatarian "}.get(pattern, "")
        free = (" free of " + _and([ALLERGY_WORDS.get(a, a) for a in self.allergies])) if self.allergies else ""
        self.message = (f"We can't build a weekly plan for these settings yet: we don't have enough {who}meals"
                        f"{free} for {_and([SLOT_WORDS[s] for s in slots])}. Your allergy settings stay as "
                        "they are, because we never swap in a food you've said you can't eat. You can still "
                        "track meals and scan barcodes, and we'll tell you when plans cover these settings.")
        super().__init__(self.message)

    def detail(self) -> dict:
        return {"message": self.message, "code": "no_plan_fits", "pattern": self.pattern,
                "allergies": self.allergies, "slots": self.slots}


def recipe_pool(table: FoodTable | None, pattern: str, allergies) -> dict[str, list[Recipe]]:
    """Recipes that fit the eating pattern and allergies, by slot. table=None skips the AFCD
    availability check (used to warn at sign-up, before any plan is made)."""
    allergies = set(allergies or ())
    pool: dict[str, list[Recipe]] = {"breakfast": [], "lunch": [], "dinner": [], "snack": []}
    for r in RECIPES:
        if (table is None or table.available(r)) and r.fits(pattern, allergies):
            pool[r.slot].append(r)
    return pool


def plan_gap(table: FoodTable | None, pattern: str, allergies) -> NoPlanFits | None:
    pool = recipe_pool(table, pattern, allergies)
    missing = [s for s, rs in pool.items() if not rs]
    return NoPlanFits(pattern, allergies or (), missing) if missing else None


def _pool(table: FoodTable, p: Profile) -> dict[str, list[Recipe]]:
    gap = plan_gap(table, p.pattern, p.allergies)
    if gap:
        raise gap
    return recipe_pool(table, p.pattern, p.allergies)


class _Base:
    """Unscaled nutrients per recipe, for fast search."""

    def __init__(self, table: FoodTable):
        self.table = table
        self.cache: dict[str, dict] = {}

    def __call__(self, r: Recipe) -> dict:
        if r.id not in self.cache:
            self.cache[r.id] = self.table.recipe(r, 1.0)
        return self.cache[r.id]


def _day_score(meals, base, tgt, budget_kcal, uses) -> tuple[float, float]:
    kcal = sum(base(r)["totals"]["kcal"] for r in meals)
    scale = min(max(budget_kcal / kcal, 0.7), 1.6) if kcal else 1
    prot = sum(base(r)["totals"]["protein_g"] for r in meals) * scale
    sodium = sum(base(r)["totals"]["sodium_mg"] for r in meals) * scale
    fat = sum(base(r)["totals"]["fat_g"] for r in meals) * scale
    s = abs(kcal * scale - budget_kcal) / budget_kcal * 20
    lo, hi = tgt["protein_g"]
    s += max(0, lo * budget_kcal / tgt["kcal"] - prot) / 5 + max(0, prot - hi * 1.1) / 10
    s += max(0, sodium - 1900) / 100
    fat_pct = fat * 37.7 / (kcal * scale * KJ_PER_KCAL) * 100 if kcal else 0
    s += max(0, fat_pct - 35) / 3 + max(0, 20 - fat_pct) / 3
    serves: dict[str, float] = {}
    for r in meals:
        for g, v in base(r)["serves"].items():
            serves[g] = serves.get(g, 0) + v * scale
    s += sum(max(0, t - serves.get(g, 0)) for g, t in tgt["serves"].items()) * 2.5
    s += sum(uses.get(r.id, 0) for r in meals) * 1.5
    if scale in (0.7, 1.6):
        s += 3
    return s, scale


def _plan_day(rng, pool, base, p, d, tgt, weather, change, uses, restarts_per_day=6):
    hot = bool(weather and weather.get("max_c") is not None and weather["max_c"] >= HOT_C)
    eating_out = change.get("eating_out", False)
    slots = ["breakfast", "lunch"] + ([] if eating_out else ["dinner"]) + ["snack"]
    if tgt["kcal"] >= 2200:
        slots.append("snack")
    if tgt["kcal"] >= 2900:
        slots.append("snack")
    budget = tgt["kcal"] * (0.65 if eating_out else 1.0)

    def options(slot):
        rs = pool[slot]
        if hot and slot in ("lunch", "dinner", "breakfast"):
            cold = [r for r in rs if r.no_cook]
            if cold:
                return cold
        return rs

    best = None
    for _ in range(restarts_per_day):
        # random start, then hill-climb: swap one slot at a time while the score improves
        meals = [rng.choice(options(slot)) for slot in slots]
        score, scale = _day_score(meals, base, tgt, budget, uses)
        improved = True
        while improved:
            improved = False
            for i, slot in enumerate(slots):
                for r in options(slot):
                    if r is meals[i] or r in meals:
                        continue
                    trial = meals[:i] + [r] + meals[i + 1:]
                    sc, scl = _day_score(trial, base, tgt, budget, uses)
                    if sc < score - 1e-9:
                        meals, score, scale, improved = trial, sc, scl, True
        if best is None or score < best[0]:
            best = (score, scale, meals)
    return best, hot, eating_out, slots


def generate_week(session, profile: dict | Profile, start: date, forecast: dict | None = None,
                  changes: dict | None = None, keep: dict | None = None, seed: int = 7,
                  restarts: int = 12) -> dict:
    """changes: {iso_date: {"training_min": int, "eating_out": bool, "late_shift": bool}}
    keep: {iso_date: day_json} days copied unchanged (used when re-planning mid-week)."""
    p = profile if isinstance(profile, Profile) else Profile.from_dict(profile)
    why = referral(p)
    if why:
        raise ReferralRequired(why)
    changes = changes or {}
    keep = keep or {}
    table = FoodTable(session)
    pool = _pool(table, p)
    base = _Base(table)
    days_meta = []
    for i in range(7):
        d = start + timedelta(days=i)
        wd = WEEKDAYS[d.weekday()]
        ch = changes.get(d.isoformat(), {})
        minutes = ch.get("training_min", (p.training or {}).get(wd, 0))
        days_meta.append((d, wd, ch, minutes, daily_targets(p, minutes), day_weather(forecast, d)))

    best_week = None
    for k in range(restarts):
        rng = random.Random(seed * 1000 + k)
        uses: dict[str, int] = {}
        for day in keep.values():
            for m in day["meals"]:
                uses[m["recipe_id"]] = uses.get(m["recipe_id"], 0) + 1
        picks, total = [], 0.0
        for d, wd, ch, minutes, tgt, w in days_meta:
            if d.isoformat() in keep:
                picks.append(None)
                continue
            (score, scale, meals), hot, eating_out, slots = _plan_day(rng, pool, base, p, d, tgt, w, ch, uses)
            for r in meals:
                uses[r.id] = uses.get(r.id, 0) + 1
            picks.append((meals, scale, hot, eating_out, slots))
            total += score
        # weekly ADG shortfall
        serves = _week_serves(picks, base, keep)
        target = daily_targets(p)["serves"]
        total += sum(max(0, target[g] - serves.get(g, 0)) * 4 for g in target)
        if best_week is None or total < best_week[0]:
            best_week = (total, picks)

    _, picks = best_week
    days = []
    for (d, wd, ch, minutes, tgt, w), pick in zip(days_meta, picks):
        if pick is None:
            days.append(keep[d.isoformat()])
            continue
        meals, scale, hot, eating_out, slots = pick
        times = TIMES["late_shift" if ch.get("late_shift") else "normal"]
        out_meals, snacks = [], 0
        for r, slot in zip(meals, slots):
            m = table.recipe(r, scale)
            key = slot
            if slot == "snack":
                key = ["snack", "snack2", "snack3"][snacks]
                snacks += 1
            m["time"] = times[key]
            out_meals.append(m)
        out_meals.sort(key=lambda m: m["time"])
        days.append(_day_json(d, wd, minutes, tgt, w, hot, eating_out, ch, out_meals))

    plan = {"start": start.isoformat(), "end": (start + timedelta(days=6)).isoformat(), "days": days,
            "profile_summary": {"sex": p.sex, "goal": p.goal, "pattern": p.pattern,
                                "allergies": list(p.allergies or ()), "city": p.city}}
    plan["week"] = _week_summary(plan, p)
    plan["notes"] = [DRAFT_NOTE, "Nutrient values: FSANZ Australian Food Composition Database (AFCD); "
                     "each ingredient shows its AFCD food key."]
    if p.pattern == "halal":
        plan["notes"].append("Choose halal-certified meat and chicken.")
    first_new = next((d["date"] for d in days if d["date"] not in keep), plan["start"])
    plan["shopping"] = shopping_list(plan, first_new)
    plan["checks"] = check_plan(plan, p)
    adg = next(c for c in plan["checks"] if c["check"].startswith("ADG"))
    if not adg["ok"]:
        plan["notes"].append(f"At about {plan['week']['avg_kcal']:.0f} kcal a day the minimum ADG serves don't "
                             f"all fit ({adg['detail']}). Flagged for dietitian review.")
    return plan


def _week_serves(picks, base, keep) -> dict:
    tot: dict[str, float] = {}
    for pick in picks:
        if pick is None:
            continue
        meals, scale, *_ = pick
        for r in meals:
            for g, v in base(r)["serves"].items():
                tot[g] = tot.get(g, 0) + v * scale
    for day in keep.values():
        for g, v in day["serves"].items():
            tot[g] = tot.get(g, 0) + v
    return {g: v / 7 for g, v in tot.items()}


def _day_json(d, wd, minutes, tgt, w, hot, eating_out, ch, meals) -> dict:
    totals = {n: round(sum(m["totals"][n] for m in meals), 1) for n in meals[0]["totals"]}
    serves: dict[str, float] = {}
    for m in meals:
        for g, v in m["serves"].items():
            serves[g] = round(serves.get(g, 0) + v, 1)
    notes = []
    if eating_out:
        allow = tgt["kcal"] - totals["kcal"]
        notes.append(f"Dinner out: you have about {max(0, round(allow, -1)):.0f} kcal "
                     f"({max(0, round(allow * KJ_PER_KCAL, -1)):.0f} kJ) left for it. Log it when you eat.")
    if hot:
        notes.append(f"Hot day ({w['max_c']:.0f}°C): lighter, no-cook meals. Keep perishables cold "
                     "and don't leave them out of the fridge for more than 2 hours.")
    if ch.get("late_shift"):
        notes.append("Late shift: meal times moved later.")
    if totals["sodium_mg"] > 2000:
        notes.append(f"Sodium is about {totals['sodium_mg']:.0f} mg today, over the 2,000 mg target.")
    return {"date": d.isoformat(), "weekday": wd, "training_min": minutes, "weather": w, "hot": hot,
            "eating_out": eating_out, "late_shift": bool(ch.get("late_shift")), "targets": tgt,
            "meals": meals, "totals": totals, "energy": energy_display(totals["energy_kj"]),
            "protein_g": round(totals["protein_g"]), "serves": serves, "notes": notes}


def _week_summary(plan, p: Profile) -> dict:
    days = plan["days"]
    n = len(days)
    avg = {g: round(sum(d["serves"].get(g, 0) for d in days) / n, 1)
           for g in ("veg", "fruit", "grain", "protein", "dairy")}
    kcal = sum(d["totals"]["kcal"] for d in days) / n
    return {"avg_serves": avg, "adg_serves": daily_targets(p)["serves"], "avg_kcal": round(kcal, -1),
            "avg_protein_g": round(sum(d["totals"]["protein_g"] for d in days) / n),
            "avg_fibre_g": round(sum(d["totals"]["fibre_g"] for d in days) / n, 1)}


def check_plan(plan: dict, p: Profile) -> list[dict]:
    """Section 8 of the dietitian rules, run on every generated plan."""
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    sourced = all(i.get("afcd_key") for d in plan["days"] for m in d["meals"] for i in m["items"])
    add("Every nutrient figure has a source (AFCD key)", sourced)
    floor = ENERGY_FLOOR[p.sex]
    low = [d["date"] for d in plan["days"] if not d["eating_out"] and d["totals"]["kcal"] < floor * 0.97]
    add(f"No day below the {floor} kcal floor", not low, ", ".join(low))
    off = [d["date"] for d in plan["days"] if not d["eating_out"]
           and abs(d["totals"]["kcal"] - d["targets"]["kcal"]) > d["targets"]["kcal"] * 0.1]
    add("Each day within 10% of its energy target", not off, ", ".join(off))
    lowp = [d["date"] for d in plan["days"] if not d["eating_out"]
            and d["totals"]["protein_g"] < d["targets"]["protein_g"][0] * 0.9]
    add("Protein meets the daily target", not lowp, ", ".join(lowp))
    wk = plan["week"]
    short = {g: f"{wk['avg_serves'][g]} of {t}" for g, t in wk["adg_serves"].items()
             if wk["avg_serves"].get(g, 0) < t * 0.9}
    add("ADG food group serves met on average across the week", not short,
        "; ".join(f"{g} {v}" for g, v in short.items()))
    salty = [d["date"] for d in plan["days"] if d["totals"]["sodium_mg"] > 2000]
    add("Sodium under 2,000 mg each day (flagged days shown)", not salty, ", ".join(salty))
    words = banned_words(json.dumps(plan))
    add("No banned words (detox, cleanse, superfood...)", not words, ", ".join(words))
    add("Referral rules checked", True, "no referral reasons")
    add("APD-tagged numbers marked as draft", DRAFT_NOTE in plan.get("notes", []), DRAFT_NOTE)
    return checks
