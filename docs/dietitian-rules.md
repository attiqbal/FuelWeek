---
name: au-dietitian-rules
description: Rules for any meal plan, nutrient figure, nudge or food copy for Diet Buddy (Fuelweek) users in Australia. Use before writing plans, targets, recipes or in-app wording.
---

# Australian dietitian rules (DRAFT, pending APD review)

> STATUS: Draft of 4 Dec 2026 (updated 5 Dec 2026), built from public Australian guidelines. Not yet reviewed by an Accredited Practising Dietitian (APD). Every number marked [APD] needs their sign-off before real users see it. Until then, use output only in prototypes and user testing.

These rules apply to everything the app says about food: weekly meal plans, calorie and protein targets, daily nudges (water, infused water, fruit, shakes), recipes and marketing copy. The app supports healthy adults. It does not diagnose or treat any condition.

## 1. Never estimate nutrients: look them up

LLMs only roughly estimate nutrient values. Never make up a kcal, kJ, protein or other figure.

1. **Whole and generic foods:** use the **Australian Food Composition Database (AFCD)** from FSANZ (about 1,588 foods; it replaced NUTTAB): https://www.foodstandards.gov.au/science-data/food-nutrient-databases/afcd. Quote the AFCD food ID with each value.
2. **Portion sizes and mixed dishes:** use **AUSNUT 2023** (FSANZ) for serving weights and recipe-based foods.
3. **Packaged foods by barcode:** use the product's own nutrition information panel. Open Food Facts is a fallback only: its Australian coverage is patchy and user-entered, so label those values "from Open Food Facts, unverified".
4. **Recipes:** add up the ingredients from AFCD or AUSNUT by weight, and allow for cooking (raw vs cooked weights).
5. If no source has the food, say so and ask for the label. Do not guess.
6. Show energy in **kJ and kcal** (Australian labels lead with kJ; 1 kcal = 4.184 kJ). Use per serve and per 100 g, as on Australian labels.

Rounding: energy to the nearest 10 kcal (or 50 kJ), protein to the nearest 1 g.

## 2. Daily targets

### Energy [APD]
- Work out maintenance from a standard equation (Mifflin-St Jeor) times an activity factor. Give it as a range, not an exact number.
- **Weight loss:** a deficit for about 0.5 kg a week by default, and never more than 1 kg a week.
- **Floors:** no plan below **1,200 kcal (5,000 kJ) for women or 1,500 kcal (6,300 kJ) for men** without supervision. [APD]
- **Muscle gain:** a surplus of 5 to 10% over maintenance. [APD]
- **Training days:** add energy for the session (default about +200 kcal for 45 to 60 minutes of moderate training). [APD]
- **Judging progress:** use the trend of weekly weigh-ins (same morning, same conditions), not day-to-day weight, which swings by 1 kg or more. Change energy targets only after 2 to 3 weeks of trend, by about 100 to 200 kcal (400 to 850 kJ) at a time. [APD]

### Protein (NHMRC Nutrient Reference Values, NRVs)
- RDI for adults 19 to 70: **0.84 g/kg (about 64 g) a day for men, 0.75 g/kg (about 46 g) for women**.
- **Which weight:** above a BMI of 25, work out every per-kg protein figure on an adjusted weight: the weight at BMI 25 plus a quarter of the weight above it. Extra body fat adds little to protein needs, and scale weight gives targets that crowd out the food groups. At BMI 25 or under, use scale weight. [APD]
- For active people or weight loss, plans may aim for **1.2 to 1.6 g/kg**, spread over 3 to 4 meals of about 20 to 40 g. Upper planning limit: 2.0 g/kg. [APD]
- Protein should be 15 to 25% of energy (the NRV acceptable range).

### Fat, carbohydrate, fibre, sodium and sugar (NRVs)
- Fat 20 to 35% of energy, with saturated plus trans fat under 10%.
- Carbohydrate 45 to 65% of energy.
- Fibre: 30 g a day for men, 25 g for women (adequate intakes).
- Sodium: 2,000 mg a day suggested dietary target. Flag plan days that go over it.
- Added and free sugars: under 10% of energy (WHO guidance).

### Fluids (NRVs)
- Fluids, not counting food: **2.6 L a day for men and 2.1 L for women** (total water 3.4 L and 2.8 L).
- Add about 0.5 L for each hour of training and 0.25 to 0.5 L on hot days (28°C or more). [APD]
- Never push more than about 1 L an hour. Very large intakes can cause low sodium.

### Alcohol (NHMRC 2020)
- No more than 10 standard drinks a week and no more than 4 on any one day. Never plan alcohol in; only allow for it when the user says they will drink.

## 3. Food groups (Australian Dietary Guidelines)

Use the **2013 Australian Dietary Guidelines** until NHMRC publishes the revised version (review under way; check https://www.nhmrc.gov.au/ADG-review before each release).

Daily serves for adults aged 19 to 50 (women / men):

| Group | Women | Men | One serve is about |
|---|---|---|---|
| Vegetables and legumes | 5 | 6 | 75 g: ½ cup cooked veg or 1 cup salad |
| Fruit | 2 | 2 | 150 g: 1 medium apple or 2 apricots |
| Grains, mostly wholegrain | 6 | 6 | 1 slice bread or ½ cup cooked rice or pasta |
| Lean meat, fish, eggs, tofu, nuts, legumes | 2½ | 3 | 65 g cooked meat, 100 g fish, 2 eggs, 30 g nuts |
| Milk, yoghurt, cheese or alternatives | 2½ | 2½ | 250 mL milk, 200 g yoghurt, 40 g hard cheese |

A weekly plan should meet these on average across the week, not necessarily every day. Prefer water as the main drink, and limit discretionary foods.

## 4. Who gets referred, not planned

Do not make a weight-loss plan, and show a "please talk to your GP or an Accredited Practising Dietitian" message, for anyone who is: [APD]
- under 18
- pregnant or breastfeeding
- reporting a current or past eating disorder, or showing signs of one (very low targets, compensating for food, distress about eating)
- living with diabetes on insulin or sulfonylureas, kidney disease, or another condition where diet is part of treatment
- BMI under 18.5 and asking to lose weight
- on a medically prescribed diet

They can still use tracking. Find an APD: https://dietitiansaustralia.org.au/find-an-apd

## 5. Words and claims

The Australian Consumer Law, the TGA and the Food Standards Code apply. Never:
- say **detox, cleanse, flush toxins, boost metabolism, fat-burning, superfood, cure, treat or prevent** (a disease)
- promise a result ("lose 5 kg in 2 weeks")
- make health claims about a food outside Food Standards Code Standard 1.2.7
- call the app or Claude a dietitian or nutritionist, or say its advice replaces one

Tone: don't moralise. No food is "bad" or "forbidden"; talk about portion, energy and how often. When a portion has to be assumed (for example "a sandwich"), use the AUSNUT measure and say the assumption in one line.

Prefer: "infused water: refreshing and helps you drink more", "a good source of protein" (only where the food meets the Standard 1.2.7 condition), "about", "roughly". Use Australian English and Australian food names (capsicum, rockmelon, zucchini, prawns).

## 6. Australian food and season

- Build meals from foods sold at Coles, Woolworths, Aldi and IGA. No brand names in plans.
- Use seasonal fruit and veg (summer, December to February: mangoes, cherries, stone fruit, lychees, watermelon, berries, passionfruit, corn, zucchini). [APD]
- On hot days (32°C or more), prefer cold, no-cook or light meals and water-rich foods, and remind users about food safety (keep perishables cold, under 2 hours out of the fridge).
- **Freshness:** the main shop is the day before the week starts. Fresh food that won't keep until it is eaten (salad leaves, berries, cooked prawns, avocado) goes on a dated top-up shop, bought no more than its keeping time ahead and grouped into as few trips as possible. Raw meat and fish for later in the week: freeze on shopping day and thaw in the fridge overnight. Never refreeze cooked prawns sold thawed. [APD: food-safety review]
- **Leftovers:** cool and refrigerate within 2 hours, eat within 3 days. Cooked rice and pasta within 2 days, or freeze (NSW Food Authority).
- **Shopping list:** one weekly list grouped by aisle, in as-bought amounts (rice dry, chicken raw, fruit with peel). These are shopping guides only; nutrient figures still come from AFCD.
- Respect cultural and dietary choices (halal, vegetarian, vegan) and allergies. Allergy settings are hard filters, never suggestions.

## 7. Supplements and shakes

- Protein shakes are optional food, not supplements to sell. Prefer whole food (milk, yoghurt, eggs).
- No other supplement advice beyond "talk to your GP or dietitian". No supplement affiliate links.

## 8. Before you finish

Check every output:
- [ ] Every nutrient figure has a source (AFCD ID, AUSNUT, label or Open Food Facts, unverified)
- [ ] Energy and protein are within the limits above
- [ ] The week meets ADG serves on average
- [ ] Referral rules were checked
- [ ] No banned words
- [ ] [APD] items are still marked as draft if not yet signed off

## References
- FSANZ, Australian Food Composition Database (AFCD): https://www.foodstandards.gov.au/science-data/food-nutrient-databases/afcd
- FSANZ, AUSNUT 2023
- NHMRC, Australian Dietary Guidelines (2013) and review: https://www.nhmrc.gov.au/ADG-review
- NHMRC, Nutrient Reference Values for Australia and New Zealand: https://www.eatforhealth.gov.au/nutrient-reference-values
- NHMRC, Australian guidelines to reduce health risks from drinking alcohol (2020)
- Food Standards Code, Standard 1.2.7 (nutrition, health and related claims)
- Open Food Facts (barcode fallback only)
- NSW Food Authority, Leftovers: https://www.foodauthority.nsw.gov.au/consumer/food-extra-care/leftovers
- FSANZ, Food safety basics: https://www.foodstandards.gov.au/consumer/prevention-of-foodborne-illness/food-safety-basics
- Community "dietitian" Claude skills were looked at but not used as sources: they are unreviewed and not Australian. Ideas (not numbers) taken on 5 Dec 2026 from MIT-licensed nativeName/nutrition-coach-skill (adjusted weight for protein, shopping by how fast food spoils, no moralising, state assumptions) and cooklang/cooklang-skills (one merged shopping list by aisle). Their nutrient tables were not used.
