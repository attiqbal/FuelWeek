# AFCD foods snapshot (test data)

`afcd_r3_foods.csv.gz` is the foods table of the **Australian Food Composition Database – Release 3**
(Food Standards Australia New Zealand), as imported by `python -m fuelweek.data_import load` from the
FSANZ Excel nutrient file and exported with `python -m fuelweek.data_import snapshot`. It holds, per
100 g (or 100 mL for liquids): energy with dietary fibre (kJ), protein, total fat, saturated fat,
available carbohydrate, total sugars, dietary fibre and sodium. It lets the planner tests run on the
real AFCD numbers without a network connection. The app itself still imports AFCD from FSANZ.

**Changes made to the original work:** only these columns were kept; values are otherwise unchanged.

**Source and licence.** © Food Standards Australia New Zealand. Australian Food Composition Database,
https://www.foodstandards.gov.au/science-data/food-nutrient-databases/afcd. Used and redistributed
under the FSANZ Data User Licence Agreement (based on Creative Commons Attribution-ShareAlike 3.0
Australia): https://www.foodstandards.gov.au/science-data/monitoringnutrients/afcd/datauserlicenceagreement.
This file is distributed under that same licence agreement; the rest of the repository is not.
FSANZ does not endorse Fuelweek.

**Limitation of data.** There are limitations associated with food composition databases. Food
composition data used in the database or databases may represent an average of the nutrient content
of a particular sample of foods and ingredients, determined at a particular time. The nutrient
composition of foods and ingredients can vary substantially between batches and brands because of a
number of factors, including changes in season, processing practices and ingredient source, and
methods of calculation.

**Australian data.** This work is based on Australian data, and Australian data may not be
appropriate for use in other countries.
