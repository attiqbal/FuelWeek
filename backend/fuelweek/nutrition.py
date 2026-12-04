"""Nutrient maths on top of the AFCD rows in the database."""
from __future__ import annotations

from sqlalchemy import select

from .db import NUTRIENTS, Food, IngredientMap
from .ingredients import INGREDIENTS
from .recipes import Recipe
from .rules import KJ_PER_KCAL


class FoodTable:
    """Ingredient -> AFCD food, loaded once from the database."""

    def __init__(self, session):
        rows = session.execute(select(IngredientMap.ingredient, Food).join(Food, Food.key == IngredientMap.food_key))
        self.by_ingredient: dict[str, Food] = {ing: food for ing, food in rows}

    def available(self, recipe: Recipe) -> bool:
        return all(k in self.by_ingredient for k, _ in recipe.items)

    def item(self, ingredient: str, grams: float) -> dict:
        food = self.by_ingredient[ingredient]
        f = grams / 100.0
        out = {n: round((getattr(food, n) or 0) * f, 2) for n in NUTRIENTS}
        out["kcal"] = round(out["energy_kj"] / KJ_PER_KCAL, 1)
        ing = INGREDIENTS[ingredient]
        serves = grams / ing.serve_g if ing.serve_g else 0
        return {"ingredient": ingredient, "label": ing.label or food.name, "grams": round(grams),
                "afcd_key": food.key, "afcd_name": food.name, "group": ing.group,
                "serves": round(serves, 2), "nutrients": out}

    def recipe(self, recipe: Recipe, scale: float = 1.0) -> dict:
        items = [self.item(k, round(g * scale / 5) * 5 or 5) for k, g in recipe.items]
        totals = {n: round(sum(i["nutrients"][n] for i in items), 1) for n in NUTRIENTS + ["kcal"]}
        serves: dict[str, float] = {}
        for i in items:
            if i["group"] != "other":
                serves[i["group"]] = round(serves.get(i["group"], 0) + i["serves"], 2)
        return {"recipe_id": recipe.id, "name": recipe.name, "slot": recipe.slot, "no_cook": recipe.no_cook,
                "method": recipe.method, "scale": round(scale, 2), "items": items, "totals": totals,
                "serves": serves, "source": "AFCD (FSANZ), summed by ingredient weight"}


def per_grams(food_like, grams: float) -> dict:
    """Nutrients for a weight of an AFCD food or barcode product (values per 100 g)."""
    f = grams / 100.0
    out = {n: (round(getattr(food_like, n) * f, 2) if getattr(food_like, n) is not None else None)
           for n in NUTRIENTS}
    out["kcal"] = round(out["energy_kj"] / KJ_PER_KCAL, 1) if out["energy_kj"] is not None else None
    return out
