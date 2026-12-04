"""Daily nudges: water, infused water, fruit and an optional training-day shake. Never meals."""
from __future__ import annotations

from datetime import date

from .nutrition import FoodTable
from .recipes import SHAKE
from .rules import INFUSIONS, Profile, banned_words, energy_display, fluid_target_l, seasonal
from .planner import WEEKDAYS


def nudges_for(session, p: Profile, d: date, weather: dict | None, training_min: float | None = None,
               fruit_serves_planned: float | None = None) -> dict:
    if training_min is None:
        training_min = (p.training or {}).get(WEEKDAYS[d.weekday()], 0)
    max_c = weather.get("max_c") if weather else None
    fluid = fluid_target_l(p, training_min, max_c)
    fruits = seasonal(d)
    out = []
    why = [f"{fluid['base']} L base (NHMRC)"]
    if fluid["training"]:
        why.append(f"+{fluid['training']} L for {training_min:.0f} min training")
    if fluid["heat"]:
        why.append(f"+{fluid['heat']} L for {max_c:.0f}°C")
    glasses = round(fluid["litres"] / 0.25)
    out.append({"kind": "water", "title": f"Drink about {fluid['litres']} L today",
                "body": f"That's about {glasses} glasses, spread through the day. " + ", ".join(why) + ".",
                "target_l": fluid["litres"], "times": ["08:00", "10:30", "13:00", "15:30", "18:00"]})
    pick = fruits[d.toordinal() % len(fruits)]
    out.append({"kind": "infused_water", "title": f"Try {INFUSIONS.get(pick, pick)} water",
                "body": f"Add sliced {pick} to a jug of cold water. Refreshing, and it helps you drink more water."})
    fruit_body = f"In season now: {', '.join(fruits[:4])}. Aim for 2 serves (a serve is about 150 g)."
    if fruit_serves_planned is not None:
        fruit_body += f" Your plan has about {fruit_serves_planned:.1f} serves today."
    out.append({"kind": "fruit", "title": "Two serves of fruit", "body": fruit_body})
    if training_min:
        table = FoodTable(session)
        if table.available(SHAKE) and SHAKE.fits(p.pattern, set(p.allergies or ())):
            s = table.recipe(SHAKE)
            e = energy_display(s["totals"]["energy_kj"])
            out.append({"kind": "shake", "title": "Optional after training: banana and yoghurt shake",
                        "body": f"300 mL milk, a banana and 100 g yoghurt, blended. About {e['kcal']} kcal "
                                f"({e['kj']} kJ) and {round(s['totals']['protein_g'])} g protein (AFCD). "
                                "Whole food works as well as any powder.",
                        "nutrients": s["totals"], "items": s["items"]})
    if max_c is not None and max_c >= 32:
        out.append({"kind": "heat", "title": f"Hot day: {max_c:.0f}°C",
                    "body": "Keep a water bottle with you, and keep food cold: under 2 hours out of the fridge."})
    for n in out:
        assert not banned_words(n["title"] + " " + n["body"]), n
    return {"date": d.isoformat(), "weather": weather, "fluid": fluid, "nudges": out}
