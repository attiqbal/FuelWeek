"""Meal library. Ingredient weights are as eaten (cooked weights for cooked items).
Nutrients are never written here: they are summed from the AFCD rows each ingredient
resolved to (see ingredients.py)."""
from __future__ import annotations

from dataclasses import dataclass

from .ingredients import INGREDIENTS


@dataclass(frozen=True)
class Recipe:
    id: str
    name: str
    slot: str  # breakfast | lunch | dinner | snack
    items: tuple[tuple[str, float], ...]
    no_cook: bool = False  # cold / no-cook / light: preferred on hot days
    method: str = ""

    @property
    def allergens(self) -> set[str]:
        return set().union(*(INGREDIENTS[k].allergens for k, _ in self.items))

    @property
    def animals(self) -> set[str]:
        return {INGREDIENTS[k].animal for k, _ in self.items if INGREDIENTS[k].animal}

    def fits(self, pattern: str, allergies: set[str]) -> bool:
        if self.allergens & allergies:
            return False
        a = self.animals
        if pattern == "vegetarian":
            return not a & {"meat", "poultry", "fish", "shellfish", "pork"}
        if pattern == "vegan":
            return not a
        if pattern == "pescatarian":
            return not a & {"meat", "poultry", "pork"}
        if pattern == "halal":
            return "pork" not in a  # meat must still be bought halal; noted in the plan
        return True


def R(id, name, slot, items, no_cook=False, method=""):
    return Recipe(id, name, slot, tuple((k, float(g)) for k, g in items), no_cook, method)


RECIPES: list[Recipe] = [
    # breakfast
    R("porridge_banana", "Porridge with banana", "breakfast",
      [("oats", 45), ("milk", 250), ("banana", 120)], method="Simmer oats in milk 4 to 5 min; top with sliced banana."),
    R("yoghurt_berries", "Natural yoghurt with berries and almonds", "breakfast",
      [("yoghurt", 200), ("strawberry", 100), ("blueberry", 50), ("almonds", 15), ("oats", 20)], no_cook=True),
    R("eggs_toast", "Boiled eggs on wholemeal toast with tomato", "breakfast",
      [("egg", 120), ("bread_wholemeal", 80), ("tomato", 80), ("spinach", 30)]),
    R("overnight_oats_mango", "Overnight oats with mango", "breakfast",
      [("oats", 45), ("milk", 200), ("yoghurt", 100), ("mango", 120)], no_cook=True,
      method="Mix the night before and keep in the fridge."),
    R("pb_banana_toast", "Peanut butter and banana toast", "breakfast",
      [("bread_wholemeal", 80), ("peanut_butter", 20), ("banana", 100)], no_cook=True),
    R("tofu_scramble", "Tofu scramble on toast", "breakfast",
      [("tofu", 150), ("spinach", 40), ("tomato", 80), ("capsicum", 50), ("bread_wholemeal", 80),
       ("olive_oil", 5)]),
    R("fruit_yoghurt_bowl", "Yoghurt bowl with banana and oats", "breakfast",
      [("yoghurt", 200), ("banana", 120), ("oats", 30), ("almonds", 10)], no_cook=True),
    R("porridge_berries", "Porridge with strawberries", "breakfast",
      [("oats", 45), ("milk", 250), ("strawberry", 120)], method="Simmer oats in milk 4 to 5 min."),
    # lunch
    R("chicken_wrap", "Chicken salad wrap", "lunch",
      [("wrap", 65), ("chicken", 100), ("lettuce", 30), ("tomato", 60), ("cucumber", 50), ("avocado", 30)],
      no_cook=True),
    R("tuna_chickpea_salad", "Tuna, chickpea and salad bowl", "lunch",
      [("tuna_canned", 95), ("chickpeas", 100), ("lettuce", 40), ("tomato", 80), ("cucumber", 60),
       ("capsicum", 50), ("olive_oil", 7)], no_cook=True),
    R("lentil_soup", "Lentil and vegetable soup with toast", "lunch",
      [("lentils", 150), ("carrot", 80), ("onion", 40), ("tomato_canned", 150), ("bread_wholemeal", 40),
       ("olive_oil", 5)]),
    R("egg_sandwich", "Egg and salad sandwich", "lunch",
      [("bread_wholemeal", 80), ("egg", 120), ("lettuce", 20), ("tomato", 50), ("cucumber", 40)], no_cook=True),
    R("hummus_wrap", "Hummus, chickpea and salad wrap", "lunch",
      [("wrap", 65), ("hummus", 50), ("chickpeas", 70), ("carrot", 60), ("lettuce", 30), ("cucumber", 50)],
      no_cook=True),
    R("quinoa_feta_salad", "Quinoa, feta and roast vegetable salad", "lunch",
      [("quinoa", 150), ("feta", 40), ("zucchini", 80), ("capsicum", 80), ("spinach", 30), ("olive_oil", 7)]),
    R("chicken_rice_bowl", "Chicken, brown rice and vegetable bowl", "lunch",
      [("chicken", 100), ("rice_brown", 150), ("broccoli", 80), ("carrot", 50), ("corn", 40)]),
    # dinner
    R("salmon_sweet_potato", "Salmon with sweet potato and broccoli", "dinner",
      [("salmon", 120), ("sweet_potato", 150), ("broccoli", 100), ("olive_oil", 5)]),
    R("beef_stirfry", "Beef and vegetable stir-fry with rice", "dinner",
      [("beef_lean", 100), ("rice_white", 150), ("broccoli", 80), ("capsicum", 60), ("carrot", 50),
       ("olive_oil", 5)]),
    R("spag_bol", "Spaghetti bolognese", "dinner",
      [("pasta", 180), ("beef_mince", 100), ("tomato_canned", 150), ("onion", 40), ("carrot", 50),
       ("cheese", 10)]),
    R("chicken_rice_veg", "Chicken with brown rice and vegetables", "dinner",
      [("chicken", 120), ("rice_brown", 150), ("mixed_veg", 150), ("olive_oil", 5)]),
    R("chickpea_curry", "Chickpea and spinach curry with rice", "dinner",
      [("chickpeas", 150), ("tomato_canned", 150), ("spinach", 50), ("onion", 50), ("rice_brown", 150),
       ("olive_oil", 5)]),
    R("tofu_stirfry", "Tofu and vegetable stir-fry with rice", "dinner",
      [("tofu", 150), ("broccoli", 80), ("capsicum", 60), ("peas", 50), ("rice_brown", 150), ("olive_oil", 5)]),
    R("prawn_pasta", "Prawn and zucchini pasta", "dinner",
      [("pasta", 160), ("prawns", 120), ("zucchini", 100), ("tomato", 80), ("olive_oil", 7)]),
    R("tuna_poke", "Tuna rice bowl with cucumber and corn", "dinner",
      [("rice_white", 150), ("tuna_canned", 95), ("cucumber", 60), ("avocado", 40), ("carrot", 50), ("corn", 40)],
      no_cook=True, method="Use cooked rice from the fridge; no stove needed."),
    R("chicken_corn_salad", "Chicken, potato and corn salad", "dinner",
      [("chicken", 120), ("potato", 150), ("corn", 60), ("lettuce", 40), ("tomato", 80), ("avocado", 30)],
      no_cook=True, method="Use pre-cooked chicken and potatoes cooked earlier and chilled."),
    R("lentil_bolognese", "Lentil bolognese", "dinner",
      [("pasta", 180), ("lentils", 150), ("tomato_canned", 150), ("onion", 40), ("carrot", 50)]),
    R("salmon_quinoa_salad", "Salmon and quinoa salad", "dinner",
      [("salmon", 110), ("quinoa", 150), ("spinach", 40), ("cucumber", 60), ("tomato", 80), ("olive_oil", 5)],
      no_cook=True, method="Use salmon cooked ahead and served cold."),
    # snacks
    R("apple_cheese", "Apple and cheese", "snack", [("apple", 150), ("cheese", 25)], no_cook=True),
    R("yoghurt_fruit", "Yoghurt with strawberries", "snack", [("yoghurt", 170), ("strawberry", 100)], no_cook=True),
    R("almonds_orange", "Almonds and an orange", "snack", [("almonds", 25), ("orange", 150)], no_cook=True),
    R("hummus_veg", "Hummus with carrot and cucumber sticks", "snack",
      [("hummus", 40), ("carrot", 100), ("cucumber", 60)], no_cook=True),
    R("banana_milk", "Banana and a glass of milk", "snack", [("banana", 120), ("milk", 250)], no_cook=True),
    R("watermelon_almonds", "Watermelon and almonds", "snack", [("watermelon", 250), ("almonds", 15)], no_cook=True),
    R("banana_toast", "Wholemeal toast with banana", "snack", [("bread_wholemeal", 40), ("banana", 120)],
      no_cook=True),
    R("milk_toast_cheese", "Cheese on wholemeal toast and a glass of milk", "snack",
      [("bread_wholemeal", 40), ("cheese", 20), ("milk", 200)]),
    R("mango_yoghurt", "Mango with yoghurt", "snack", [("mango", 150), ("yoghurt", 150)], no_cook=True),
]

RECIPES_BY_ID = {r.id: r for r in RECIPES}

# Optional training-day shake (a daily nudge, not part of the meal plan): whole food, no powders.
SHAKE = R("shake", "Banana and yoghurt milk shake", "snack",
          [("milk", 300), ("banana", 120), ("yoghurt", 100)], no_cook=True,
          method="Blend with ice.")
