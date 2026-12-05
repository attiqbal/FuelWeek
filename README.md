# Fuelweek

Weekly meal plans that adapt to your routine, training and weather, with free food tracking and barcode
scanning. Australia first. Status: working prototype, nutrition rules are a **draft pending review by an
Accredited Practising Dietitian (APD)**.

## What's in here

| Part | What it does | Built on |
|---|---|---|
| `backend/fuelweek/data_import.py` | Downloads the FSANZ Excel files and loads them into the database | FSANZ AFCD (nutrients), AUSNUT 2023 (serving weights), openpyxl |
| `backend/fuelweek/ingredients.py`, `recipes.py` | 48 planner ingredients, each resolved to a real AFCD food key at import; 36 meals | AFCD |
| `backend/fuelweek/rules.py` | Dietitian rules: Mifflin-St Jeor, deficit, floors, protein, NRV fluids, ADG serves, referral, banned words | `dietitian-rules/SKILL.md` |
| `backend/fuelweek/planner.py` | Weekly plan search (hill-climbing over meal combinations), mid-week re-planning, rule checks | |
| `backend/fuelweek/shopping.py` | Weekly shopping list: merged by ingredient, grouped by aisle, as-bought amounts, top-up shops for food that won't keep, grouped into the fewest trips | Ideas from MIT-licensed cooklang-skills and nutrition-coach-skill (no code or data copied) |
| `backend/fuelweek/shoplist.py` | The household list people use: saved ticks, own items merged with plan items (units converted), pantry and staples, leftovers from bigger packs, prices you paid, store search links, text export, share link, offline-safe op log. See [docs/shopping-list.md](docs/shopping-list.md) | |
| `backend/fuelweek/barcode.py` | Barcode lookup: label first, Open Food Facts as unverified fallback | `openfoodfacts` Python SDK |
| `backend/fuelweek/weather.py` | 16-day forecast and geocoding | Open-Meteo (no key) |
| `backend/fuelweek/api.py` | HTTP API: users, tracking, barcode, nudges, plans and shopping list (Plus) | FastAPI, SQLAlchemy, SQLite (Postgres via `DATABASE_URL`) |
| `mobile/` | iOS/Android/web app: setup, Today, Plan, Track (search + camera barcode scan), Profile | Expo SDK 58, expo-camera |

## Run it (macOS)

Needs Python 3.10+ and Node 20+.

```bash
./run.sh setup      # venv, pip install, npm install, download + import FSANZ data
./run.sh test       # backend + app unit tests; ./run.sh live runs the live FSANZ / Open Food Facts / Open-Meteo checks
./run.sh api        # API on http://0.0.0.0:8000 (docs at /docs)
./run.sh app        # Expo: press w for web, or scan the QR code with Expo Go on your phone
```

The phone must be on the same Wi-Fi as the Mac; the app finds the API on the Mac automatically
(override with `EXPO_PUBLIC_API_URL=http://<mac-ip>:8000`).

## Not done yet

- Payments: "Start free trial" switches Plus on in test mode. RevenueCat + App Store/Play billing next.
- Accounts are a device token, no email login yet.
- Every `[APD]` number in the rules still needs a dietitian's sign-off.
- Recipes are a starter set of 36; AUSNUT mixed dishes aren't used for plans yet.
