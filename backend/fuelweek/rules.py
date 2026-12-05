"""Australian dietitian rules (draft, pending APD review). Source: dietitian-rules/SKILL.md.

Every number tagged APD below still needs an Accredited Practising Dietitian's sign-off.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

KJ_PER_KCAL = 4.184
APD_FIND = "https://dietitiansaustralia.org.au/find-an-apd"
DRAFT_NOTE = "Draft targets pending review by an Accredited Practising Dietitian."

ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725}  # lifestyle, excl. training
ENERGY_FLOOR = {"female": 1200, "male": 1500}  # kcal [APD]
WEEKLY_LOSS_KG = 0.5  # default [APD]
KCAL_PER_KG = 7700
TRAINING_KCAL_PER_MIN = 200 / 52.5  # about +200 kcal for 45 to 60 min [APD]

# ADG daily serves, adults 19 to 50.
ADG_SERVES = {
    "female": {"veg": 5, "fruit": 2, "grain": 6, "protein": 2.5, "dairy": 2.5},
    "male": {"veg": 6, "fruit": 2, "grain": 6, "protein": 3, "dairy": 2.5},
}
FIBRE_G = {"female": 25, "male": 30}
SODIUM_MG = 2000
FLUID_L = {"female": 2.1, "male": 2.6}

BANNED = ["detox", "cleanse", "flush toxins", "boost metabolism", "boosts metabolism", "fat-burning",
          "fat burning", "superfood", "cure", "cures", "treat", "treats", "prevent", "prevents",
          "dietitian-approved", "nutritionist"]
_BANNED_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED) + r")\b", re.I)


def banned_words(text: str) -> list[str]:
    return sorted({m.group(1).lower() for m in _BANNED_RE.finditer(text)})


def kcal_to_kj(kcal: float) -> float:
    return kcal * KJ_PER_KCAL


def round_kcal(kcal: float) -> int:
    return int(round(kcal / 10.0) * 10)


def round_kj(kj: float) -> int:
    return int(round(kj / 50.0) * 50)


def energy_display(kj: float) -> dict:
    return {"kj": round_kj(kj), "kcal": round_kcal(kj / KJ_PER_KCAL)}


@dataclass
class Profile:
    sex: str  # female | male
    age: int
    height_cm: float
    weight_kg: float
    activity: str = "light"
    goal: str = "lose"  # lose | maintain | gain
    pattern: str = "omnivore"  # omnivore | vegetarian | vegan | pescatarian | halal
    allergies: tuple[str, ...] = ()
    training: dict | None = None  # weekday name -> minutes, e.g. {"mon": 60}
    city: str = "Sydney"
    lat: float | None = None
    lon: float | None = None
    pregnant_or_breastfeeding: bool = False
    eating_disorder: bool = False
    diabetes_meds: bool = False
    kidney_or_medical_diet: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "Profile":
        fields = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        if "allergies" in fields:
            fields["allergies"] = tuple(fields["allergies"] or ())
        return cls(**fields)

    @property
    def bmi(self) -> float:
        return self.weight_kg / (self.height_cm / 100) ** 2


def referral(p: Profile) -> list[str]:
    """Reasons this person should be referred instead of given a plan (section 4)."""
    why = []
    if p.age < 18:
        why.append("under 18")
    if p.pregnant_or_breastfeeding:
        why.append("pregnant or breastfeeding")
    if p.eating_disorder:
        why.append("current or past eating disorder")
    if p.diabetes_meds:
        why.append("diabetes on insulin or sulfonylureas")
    if p.kidney_or_medical_diet:
        why.append("a condition or prescribed diet where food is part of treatment")
    if p.bmi < 18.5 and p.goal == "lose":
        why.append("BMI under 18.5 and asking to lose weight")
    return why


REFERRAL_MESSAGE = ("We can't build a meal plan for you, but you can still track what you eat. "
                    "Please talk to your GP or an Accredited Practising Dietitian: " + APD_FIND)


def bmr(p: Profile) -> float:
    """Mifflin-St Jeor."""
    base = 10 * p.weight_kg + 6.25 * p.height_cm - 5 * p.age
    return base + (5 if p.sex == "male" else -161)


def protein_ref_weight(p: Profile) -> float:
    """Weight that protein targets are worked out on. [APD]

    Above a BMI of 25, use an adjusted weight: the weight at BMI 25 plus a quarter of the
    weight above it. Extra body fat adds little to protein needs, and scale weight gives
    targets that don't fit inside the energy budget.
    """
    ideal = 25 * (p.height_cm / 100) ** 2
    if p.weight_kg <= ideal:
        return p.weight_kg
    return ideal + 0.25 * (p.weight_kg - ideal)


def training_kcal(minutes: float) -> float:
    return minutes * TRAINING_KCAL_PER_MIN


def daily_targets(p: Profile, training_minutes: float = 0) -> dict:
    maintenance = bmr(p) * ACTIVITY.get(p.activity, 1.375)
    if p.goal == "lose":
        kcal = maintenance - WEEKLY_LOSS_KG * KCAL_PER_KG / 7
    elif p.goal == "gain":
        kcal = maintenance * 1.075  # 5 to 10% surplus [APD]
    else:
        kcal = maintenance
    floor = ENERGY_FLOOR[p.sex]
    floored = kcal < floor
    kcal = max(kcal, floor)
    kcal += training_kcal(training_minutes)
    # Protein: RDI, or 1.2-1.6 g/kg when losing weight or active; cap 2.0 g/kg.
    # All per-kg figures use the adjusted weight above BMI 25 (protein_ref_weight). [APD]
    ref = protein_ref_weight(p)
    rdi = (0.84 if p.sex == "male" else 0.75) * ref
    if p.goal in ("lose", "gain") or p.activity in ("moderate", "active") or training_minutes:
        lo, hi = 1.2 * ref, 1.6 * ref
    else:
        lo, hi = rdi, 1.2 * ref
    hi = min(hi, 2.0 * ref)
    # Keep protein inside 15-25% of energy.
    lo = max(lo, 0.15 * kcal / 4)
    hi = min(hi, 0.25 * kcal / 4)
    if lo > hi:
        lo = hi
    return {
        "kcal": round_kcal(kcal),
        "kj": round_kj(kcal_to_kj(kcal)),
        "kcal_range": [round_kcal(kcal * 0.95), round_kcal(kcal * 1.05)],
        "maintenance_kcal": round_kcal(maintenance),
        "training_kcal": round_kcal(training_kcal(training_minutes)),
        "energy_floor_applied": floored,
        "protein_g": [round(lo), round(hi)],
        "protein_rdi_g": round(rdi),
        "protein_ref_kg": round(ref, 1),
        "fat_pct": [20, 35], "carb_pct": [45, 65], "sat_fat_pct_max": 10,
        "fibre_g": FIBRE_G[p.sex], "sodium_mg_max": SODIUM_MG,
        "serves": ADG_SERVES[p.sex],
        "note": DRAFT_NOTE,
    }


def fluid_target_l(p: Profile, training_minutes: float, max_temp_c: float | None) -> dict:
    base = FLUID_L[p.sex]
    extra_training = 0.5 * training_minutes / 60
    extra_heat = 0.0
    if max_temp_c is not None and max_temp_c >= 28:
        extra_heat = 0.5 if max_temp_c >= 32 else 0.25
    total = base + extra_training + extra_heat
    return {"litres": round(total, 1), "base": base, "training": round(extra_training, 2),
            "heat": extra_heat, "max_per_hour_l": 1.0}


# Southern-hemisphere seasonal fruit (AU), by month. [APD]
SEASONAL_FRUIT = {
    12: ["mango", "cherries", "watermelon", "berries", "stone fruit", "lychees", "passionfruit"],
    1: ["mango", "watermelon", "stone fruit", "berries", "passionfruit", "lychees"],
    2: ["mango", "watermelon", "grapes", "stone fruit", "passionfruit"],
    3: ["apples", "pears", "grapes", "figs", "passionfruit"],
    4: ["apples", "pears", "mandarins", "figs"],
    5: ["apples", "pears", "mandarins", "kiwifruit"],
    6: ["oranges", "mandarins", "apples", "kiwifruit"],
    7: ["oranges", "mandarins", "kiwifruit", "grapefruit"],
    8: ["oranges", "mandarins", "strawberries", "kiwifruit"],
    9: ["strawberries", "oranges", "pineapple"],
    10: ["strawberries", "pineapple", "mango"],
    11: ["mango", "strawberries", "cherries", "pineapple", "lychees"],
}

INFUSIONS = {
    "mango": "mango and mint", "cherries": "cherry and lime", "watermelon": "watermelon and mint",
    "berries": "strawberry and basil", "strawberries": "strawberry and basil", "stone fruit": "peach and lemon",
    "lychees": "lychee and lime", "passionfruit": "passionfruit and orange", "grapes": "grape and rosemary",
    "apples": "apple and cinnamon", "pears": "pear and ginger", "mandarins": "mandarin and ginger",
    "oranges": "orange and mint", "kiwifruit": "kiwifruit and lime", "grapefruit": "grapefruit and rosemary",
    "pineapple": "pineapple and mint", "figs": "orange and ginger",
}


def seasonal(d: date) -> list[str]:
    return SEASONAL_FRUIT[d.month]
