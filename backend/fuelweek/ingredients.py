"""Planner ingredients and how they map to AFCD foods.

Each ingredient lists AFCD name searches in order of preference. At import time each
one is resolved to a real AFCD Public Food Key; nutrients always come from that row.
An ingredient that matches nothing is reported and any recipe that needs it is left
out of plans (the rules say: never guess a nutrient value).

group / serve_g: Australian Dietary Guidelines food group and the weight of one serve.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ingredient:
    queries: tuple[tuple[str, ...], ...]
    group: str  # veg | fruit | grain | protein | dairy | other
    serve_g: float = 0
    allergens: frozenset[str] = frozenset()
    animal: str | None = None  # meat | poultry | fish | shellfish | egg | dairy | pork | honey
    exclude: tuple[str, ...] = ()
    label: str = ""


def I(queries, group, serve_g=0, allergens=(), animal=None, exclude=(), label=""):
    return Ingredient(tuple(tuple(q) for q in queries), group, serve_g, frozenset(allergens),
                      animal, tuple(exclude), label)


COOKED_EXCL = ("raw",)
INGREDIENTS: dict[str, Ingredient] = {
    # grains (1 serve = 1 slice bread 40 g, ½ cup cooked rice/pasta ~90 g, 30 g oats)
    "oats": I([["oats", "rolled", "uncooked"], ["oats", "rolled"], ["oats"]], "grain", 30, ["gluten"],
              exclude=("cooked", "bar", "biscuit"), label="rolled oats"),
    "bread_wholemeal": I([["bread", "wholemeal"], ["bread", "wholegrain"], ["bread", "mixed grain"]],
                         "grain", 40, ["gluten"], exclude=("roll", "toasted", "crumbs", "garlic", "fruit"),
                         label="wholemeal bread"),
    "wrap": I([["wrap", "wholemeal"], ["bread", "flat", "wholemeal"], ["wrap"], ["tortilla", "wheat"], ["bread", "flat"], ["bread", "pita"]], "grain", 40,
              ["gluten"], label="wholemeal flatbread wrap"),
    "rice_brown": I([["rice", "brown", "boiled"], ["rice", "brown", "cooked"]], "grain", 90,
                    exclude=("raw", "uncooked", "flour", "cake", "cracker"), label="brown rice, cooked"),
    "rice_white": I([["rice", "white", "boiled"], ["rice", "white", "cooked"]], "grain", 90,
                    exclude=("raw", "uncooked", "flour", "cake", "cracker", "fried"), label="white rice, cooked"),
    "pasta": I([["pasta", "white wheat flour", "boiled from dry"], ["pasta", "white wheat", "boiled"], ["pasta", "boiled"], ["pasta", "cooked"],
                ["spaghetti", "boiled"]], "grain", 90, ["gluten"],
               exclude=("raw", "uncooked", "sauce", "canned"), label="pasta, cooked"),
    "quinoa": I([["quinoa", "boiled"], ["quinoa", "cooked"], ["quinoa"]], "grain", 90,
                exclude=("flake", "puffed"), label="quinoa, cooked"),
    # vegetables (1 serve = 75 g)
    "broccoli": I([["broccoli", "boiled"], ["broccoli", "steamed"], ["broccoli", "raw"], ["broccoli"]], "veg", 75,
                  exclude=("broccolini",), label="broccoli"),
    "carrot": I([["carrot", "mature", "raw"], ["carrot", "raw"], ["carrot"]], "veg", 75, exclude=("juice", "cake"), label="carrot"),
    "spinach": I([["spinach", "english", "raw"], ["spinach", "raw"], ["spinach"]], "veg", 75,
                 exclude=("silverbeet",), label="English spinach"),
    "lettuce": I([["lettuce", "raw"], ["lettuce"]], "veg", 75, label="lettuce"),
    "tomato": I([["tomato", "common", "raw"], ["tomato", "raw"]], "veg", 75,
                exclude=("paste", "sauce", "canned", "dried", "juice", "soup", "sun"), label="tomato"),
    "tomato_canned": I([["tomato", "whole", "canned", "no added salt"], ["tomato", "whole", "canned"]], "veg", 75,
                       exclude=("paste", "sauce", "soup"), label="canned tomatoes, no added salt"),
    "cucumber": I([["cucumber", "raw"], ["cucumber"]], "veg", 75, exclude=("pickled",), label="cucumber"),
    "capsicum": I([["capsicum", "red", "raw"], ["capsicum", "raw"], ["capsicum"]], "veg", 75,
                  exclude=("roasted", "pickled"), label="capsicum"),
    "zucchini": I([["zucchini", "green skin", "raw"], ["zucchini", "raw"], ["zucchini"]], "veg", 75, label="zucchini"),
    "corn": I([["corn", "kernels", "frozen", "boiled"], ["sweet corn", "kernels"], ["corn", "sweet", "kernels"], ["sweet corn"], ["corn", "sweet"]],
              "veg", 75, exclude=("creamed", "chips", "flour", "baby"), label="corn kernels"),
    "onion": I([["onion", "brown", "raw"], ["onion", "raw"]], "veg", 75,
               exclude=("spring", "pickled", "fried", "dried", "soup"), label="onion"),
    "sweet_potato": I([["sweet potato", "orange", "baked"], ["sweet potato", "baked"], ["sweet potato", "boiled"],
                       ["sweet potato"]], "veg", 75, exclude=("chips", "fries"), label="sweet potato"),
    "potato": I([["potato", "boiled"], ["potato", "steamed"], ["potato", "baked"]], "veg", 75,
                exclude=("sweet", "chips", "crisps", "fries", "mashed", "salad", "wedges"), label="potato"),
    "mixed_veg": I([["mixed vegetables", "frozen"], ["vegetables", "mixed", "frozen"], ["mixed vegetables"]],
                   "veg", 75, label="frozen mixed vegetables"),
    "peas": I([["pea", "green", "frozen", "boiled"], ["pea", "green", "boiled"]], "veg", 75,
              exclude=("snow", "sugar", "split", "dried"), label="green peas"),
    # fruit (1 serve = 150 g)
    "banana": I([["banana", "cavendish", "raw"], ["banana", "raw"], ["banana"]], "fruit", 150,
                exclude=("chips", "bread", "cake", "dried", "lady finger"), label="banana"),
    "strawberry": I([["strawberry", "raw"], ["strawberry"]], "fruit", 150,
                    exclude=("jam", "flavoured", "milk", "yoghurt"), label="strawberries"),
    "blueberry": I([["blueberry", "raw"], ["blueberry"]], "fruit", 150, exclude=("muffin", "dried"),
                   label="blueberries"),
    "mango": I([["mango", "raw"], ["mango"]], "fruit", 150, exclude=("dried", "juice", "chutney"), label="mango"),
    "apple": I([["apple", "red skin", "unpeeled", "raw"], ["apple", "unpeeled", "raw"], ["apple", "raw"]],
               "fruit", 150, exclude=("juice", "dried", "pie", "custard", "cider", "pineapple", "sauce"), label="apple"),
    "orange": I([["orange", "peeled", "raw"], ["orange", "raw"]], "fruit", 150,
                exclude=("juice", "drink", "marmalade", "roughy", "potato", "sweet potato", "cordial"), label="orange"),
    "watermelon": I([["watermelon", "raw"], ["watermelon"]], "fruit", 150, label="watermelon"),
    # protein foods (65 g cooked red meat, 80 g cooked poultry, 100 g fish, 2 eggs 120 g,
    # 150 g legumes, 170 g tofu, 30 g nuts)
    "egg": I([["egg", "chicken", "whole", "boiled"], ["egg", "chicken", "whole", "hard"],
              ["egg", "chicken", "whole", "raw"]], "protein", 120, ["egg"], "egg",
             exclude=("white", "yolk", "powder"), label="eggs"),
    "chicken": I([["chicken", "breast", "lean flesh", "grilled"], ["chicken", "breast", "lean", "baked"],
                  ["chicken", "breast", "lean", "cooked"], ["chicken", "breast", "flesh", "baked"],
                  ["chicken", "breast"]], "protein", 80, animal="poultry",
                 exclude=("raw", "crumbed", "nugget", "skin", "fried", "schnitzel", "processed"),
                 label="chicken breast, cooked"),
    "beef_lean": I([["beef", "rump steak", "lean", "grilled"], ["beef", "rump", "grilled"],
                    ["beef", "steak", "lean", "grilled"], ["beef", "lean", "grilled"]], "protein", 65,
                   animal="meat", exclude=("raw", "fat only", "mince", "corned"), label="lean beef, cooked"),
    "beef_mince": I([["beef", "mince", "lean", "cooked"], ["beef", "mince", "cooked"], ["beef", "mince", "fried"],
                     ["beef", "mince"]], "protein", 65, animal="meat", exclude=("raw",),
                    label="lean beef mince, cooked"),
    "salmon": I([["salmon", "atlantic", "baked"], ["salmon", "atlantic", "grilled"], ["salmon", "cooked"],
                 ["salmon", "baked"], ["salmon", "grilled"]], "protein", 100, ["fish"], "fish",
                exclude=("raw", "smoked", "canned"), label="salmon, cooked"),
    "tuna_canned": I([["tuna", "canned", "brine", "drained"], ["tuna", "canned", "water", "drained"],
                      ["tuna", "canned", "drained"], ["tuna", "canned"]], "protein", 100, ["fish"], "fish",
                     exclude=("oil", "flavoured", "mornay"), label="canned tuna, drained"),
    "prawns": I([["prawn", "cooked"], ["prawn", "boiled"], ["prawn"]], "protein", 100, ["shellfish"],
                "shellfish", exclude=("raw", "crumbed", "cracker"), label="prawns, cooked"),
    "tofu": I([["tofu", "firm"], ["tofu", "plain"], ["tofu"]], "protein", 170, ["soy"],
              exclude=("fried", "dessert", "silken"), label="firm tofu"),
    "chickpeas": I([["chickpea", "canned", "drained"], ["chickpea", "cooked"], ["chickpea", "canned"]],
                   "protein", 150, exclude=("flour", "raw", "dry"), label="chickpeas, canned, drained"),
    "lentils": I([["lentil", "canned", "drained"], ["lentil", "cooked"], ["lentil", "boiled"], ["lentil", "canned"]],
                 "protein", 150, exclude=("raw", "dry", "soup", "flour"), label="lentils, cooked"),
    "almonds": I([["almond", "with skin", "raw"], ["almond", "raw"], ["almond"]], "protein", 30, ["tree_nut"],
                 exclude=("milk", "meal", "oil", "chocolate", "butter", "sugar"), label="almonds"),
    "peanut_butter": I([["peanut butter"], ["peanut", "paste"], ["peanut", "spread"]], "protein", 30, ["peanut"],
                       exclude=("biscuit", "chocolate"), label="peanut butter"),
    # dairy (250 mL milk, 200 g yoghurt, 40 g hard cheese)
    "milk": I([["milk", "cow", "fluid", "reduced fat"], ["milk", "cow", "fluid", "regular fat"],
               ["milk", "cow", "fluid"]], "dairy", 250, ["dairy"], "dairy",
              exclude=("flavoured", "chocolate", "powder", "condensed", "evaporated", "lactose free"),
              label="reduced-fat milk"),
    "yoghurt": I([["yoghurt", "natural", "regular fat"], ["yoghurt", "natural"],
                  ["yoghurt", "plain"]], "dairy", 200, ["dairy"], "dairy",
                 exclude=("flavoured", "fruit", "frozen", "soy", "drink", "vanilla", "honey", "sheep", "goat"),
                 label="natural yoghurt"),
    "cheese": I([["cheese", "cheddar", "reduced fat"], ["cheese", "cheddar"]], "dairy", 40, ["dairy"], "dairy",
                exclude=("processed", "spread", "sauce"), label="cheddar"),
    "feta": I([["cheese", "feta"], ["feta"]], "dairy", 40, ["dairy"], "dairy", label="feta"),
    # other
    "olive_oil": I([["oil", "olive"]], "other", allergens=(), label="olive oil"),
    "avocado": I([["avocado", "raw"], ["avocado"]], "other", label="avocado"),
    "hummus": I([["dip", "hummus"], ["hummus"], ["hommus"], ["dip", "chickpea"]], "other", allergens=["sesame"],
                label="hummus"),
}


def _has(low: str, term: str) -> bool:
    # word-start match: "raw" must not hit "prawn", "cooked" must not hit "uncooked"
    return re.search(r"(?<![a-z])" + re.escape(term), low) is not None


def _match(name: str, tokens: tuple[str, ...], exclude: tuple[str, ...]) -> bool:
    low = name.lower()
    return all(_has(low, t) for t in tokens) and not any(_has(low, e) for e in exclude)


def resolve_ingredient(key: str, foods) -> object | None:
    """Pick the AFCD food for an ingredient: first query with a match, then the shortest name."""
    ing = INGREDIENTS[key]
    for q in ing.queries:
        hits = [f for f in foods if _match(f.name, q, ing.exclude) and f.energy_kj is not None
                and f.protein_g is not None]
        if hits:
            return sorted(hits, key=lambda f: (len(f.name), f.name))[0]
    return None
