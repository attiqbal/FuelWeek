"""Download and import FSANZ data: AFCD nutrients (required) and AUSNUT 2023 measures (optional).

    python -m fuelweek.data_import fetch     # downloads the Excel files into data/raw/
    python -m fuelweek.data_import load      # parses them into the database

The parser finds the header row by the "Public Food Key" column (AFCD) and matches
nutrient columns by name, so small layout changes between FSANZ releases don't break it.
"""
from __future__ import annotations

import os
import re
import sys
from urllib.parse import urljoin

import httpx
from openpyxl import load_workbook
from sqlalchemy import delete, select

from .db import ROOT, Food, IngredientMap, Measure, session_factory
from .ingredients import INGREDIENTS, resolve_ingredient

RAW = os.path.join(ROOT, "data", "raw")
AFCD_PAGE = "https://www.foodstandards.gov.au/science-data/food-nutrient-databases/afcd"
AUSNUT_PAGE = "https://www.foodstandards.gov.au/science-data/food-nutrient-databases/ausnut"
UA = {"User-Agent": "Fuelweek/0.1 (food data import)"}


# ---------------------------------------------------------------- fetch
def _links(client: httpx.Client, url: str) -> list[str]:
    html = client.get(url).text
    return [urljoin(url, h) for h in re.findall(r'href="([^"]+)"', html)]


def find_excel_links(client: httpx.Client, start: str, must: str) -> list[str]:
    """Excel files linked from the start page or from its 'download' sub-pages."""
    found, seen = [], set()
    queue = [start]
    for depth in range(2):
        nxt = []
        for page in queue:
            if page in seen:
                continue
            seen.add(page)
            try:
                links = _links(client, page)
            except httpx.HTTPError:
                continue
            for link in links:
                low = link.lower()
                if low.split("?")[0].endswith((".xlsx", ".xls")):
                    found.append(link)
                elif must in low and ("download" in low or "excel" in low or "file" in low):
                    nxt.append(link)
        queue = nxt
    return list(dict.fromkeys(found))


def fetch(dest: str = RAW) -> list[str]:
    os.makedirs(dest, exist_ok=True)
    saved = []
    with httpx.Client(headers=UA, follow_redirects=True, timeout=60) as client:
        for start, must in ((AFCD_PAGE, "afcd"), (AUSNUT_PAGE, "ausnut")):
            for link in find_excel_links(client, start, must):
                name = re.sub(r"[^A-Za-z0-9._ -]", "_", httpx.URL(link).path.split("/")[-1])
                name = name.replace("%20", " ")
                path = os.path.join(dest, name)
                try:
                    r = client.get(link)
                    r.raise_for_status()
                except httpx.HTTPError as e:  # FSANZ pages list some dead files; `load` checks for what we need
                    print(f"skipped {name}: {e.__class__.__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}")
                    continue
                with open(path, "wb") as fh:
                    fh.write(r.content)
                saved.append(path)
                print(f"saved {path} ({len(r.content)//1024} KB)")
    if not saved:
        raise SystemExit("No Excel files found on the FSANZ pages; the page layout may have changed.")
    return saved


# ---------------------------------------------------------------- parse AFCD
def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


# Ordered: first matching pattern for each field wins.
NUTRIENT_COLUMNS = {
    "energy_kj": [r"^energy with dietary fibre, equated.*\(kj\)", r"^energy, with dietary fibre.*\(kj\)",
                  r"^energy.*\(kj\)"],
    "protein_g": [r"^protein\b.*\(g\)"],
    "fat_g": [r"^fat,? total.*\(g\)", r"^total fat.*\(g\)"],
    "sat_fat_g": [r"^total saturated fatty acids.*\(g\)", r"^saturated fat.*\(g\)"],
    "carb_g": [r"^available carbohydrate, with sugar alcohols.*\(g\)", r"^available carbohydrate.*\(g\)"],
    "sugars_g": [r"^total sugars.*\(g\)"],
    "fibre_g": [r"^total dietary fibre.*\(g\)", r"^dietary fibre.*\(g\)"],
    "sodium_mg": [r"^sodium.*\(mg\)"],
}


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s in ("", "-", "NA", "N/A"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def parse_afcd_sheet(ws) -> list[dict]:
    rows = ws.iter_rows(values_only=True)
    header = None
    for _ in range(15):
        row = next(rows, None)
        if row is None:
            return []
        if any(_norm(c) == "public food key" for c in row):
            header = [_norm(c) for c in row]
            break
    if header is None:
        return []
    idx = {h: i for i, h in enumerate(header)}
    col = {}
    for field, patterns in NUTRIENT_COLUMNS.items():
        for p in patterns:
            hit = next((i for i, h in enumerate(header) if re.search(p, h)), None)
            if hit is not None:
                col[field] = hit
                break
    if "energy_kj" not in col or "protein_g" not in col:
        return []
    k, n = idx["public food key"], idx.get("food name")
    c = idx.get("classification")
    out = []
    for row in rows:
        if not row or row[k] in (None, ""):
            continue
        rec = {"key": str(row[k]).strip(), "name": str(row[n]).strip() if n is not None else "",
               "classification": str(row[c]) if c is not None and row[c] is not None else None}
        for field, i in col.items():
            rec[field] = _num(row[i]) if i < len(row) else None
        out.append(rec)
    return out


def parse_afcd(path: str) -> list[dict]:
    wb = load_workbook(path, read_only=True, data_only=True)
    foods: dict[str, dict] = {}
    for ws in wb.worksheets:
        per = "100 mL" if "ml" in ws.title.lower() and "solid" not in ws.title.lower() else "100 g"
        for rec in parse_afcd_sheet(ws):
            rec["per"] = per
            # Prefer the per-100 g sheet when a food is in both.
            if rec["key"] not in foods or foods[rec["key"]]["per"] != "100 g":
                foods[rec["key"]] = rec
    return list(foods.values())


# ---------------------------------------------------------------- parse AUSNUT measures
def parse_ausnut_measures(path: str) -> list[dict]:
    """Serving weights: columns Survey ID, Public food key, Food name, Quantity, Descriptor 1-4, Gram amount."""
    wb = load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        header = None
        for _ in range(15):
            row = next(rows, None)
            if row is None:
                break
            h = [_norm(x) for x in row]
            if "public food key" in h and "gram amount" in h:
                header = h
                break
        if not header:
            continue
        code, key, name = (header.index(c) for c in ("survey id", "public food key", "food name"))
        qty, grams = header.index("quantity"), header.index("gram amount")
        descs = [i for i, h in enumerate(header) if h.startswith("descriptor")]
        for row in rows:
            if not row or row[key] in (None, "") or not _num(row[grams]):
                continue
            words = [str(row[i]).strip() for i in descs if row[i] not in (None, "")]
            if not words or words[0].lower() == "density":  # density rows are g per mL, not a serving
                continue
            out.append({"ausnut_code": str(row[code]), "food_key": str(row[key]).strip(),
                        "food_name": str(row[name]).strip(),
                        "description": f"{row[qty] if row[qty] is not None else 1} {', '.join(words)}",
                        "grams": round(_num(row[grams]), 1)})
    return out


# ---------------------------------------------------------------- load
def _classify(path: str) -> str | None:
    low = os.path.basename(path).lower()
    if "measure" in low:
        return "measures"
    if "ausnut" in low:  # survey foods: also have a Public Food Key table, but they are not AFCD
        return None
    if "nutrient" in low or "afcd" in low or "release" in low:
        return "afcd"
    return None


def load(raw: str = RAW, db_url: str | None = None) -> dict:
    files = [os.path.join(raw, f) for f in sorted(os.listdir(raw)) if f.lower().endswith(".xlsx")]
    foods: list[dict] = []
    measures: list[dict] = []
    for f in files:
        kind = _classify(f)
        if kind == "measures":
            measures += parse_ausnut_measures(f)
        elif kind == "afcd":
            got = parse_afcd(f)
            if got and len(got) > len(foods):
                foods = got  # the nutrient file is the one with a full Public Food Key table
    if not foods:
        raise SystemExit(f"No AFCD nutrient table found in {raw}. Run `fetch` first.")
    return store(foods, measures, db_url)


def store(foods: list[dict], measures: list[dict], db_url: str | None = None) -> dict:
    """Replace the foods and measures tables and resolve every planner ingredient to an AFCD row."""
    Session = session_factory(db_url)
    with Session() as s:
        s.execute(delete(IngredientMap))
        s.execute(delete(Food))
        s.execute(delete(Measure))
        s.add_all(Food(source="AFCD", **f) for f in foods)
        s.add_all(Measure(**m) for m in measures)
        s.flush()
        all_foods = s.scalars(select(Food)).all()
        unresolved = []
        for key in INGREDIENTS:
            food = resolve_ingredient(key, all_foods)
            if food is None:
                unresolved.append(key)
            else:
                s.add(IngredientMap(ingredient=key, food_key=food.key))
        s.commit()
    report = {"foods": len(foods), "measures": len(measures),
              "ingredients_resolved": len(INGREDIENTS) - len(unresolved), "unresolved": unresolved}
    return report


SNAPSHOT_FIELDS = ["key", "name", "classification", "per", "energy_kj", "protein_g", "fat_g", "sat_fat_g",
                   "carb_g", "sugars_g", "fibre_g", "sodium_mg"]


def read_snapshot(path: str) -> list[dict]:
    """AFCD foods exported from an imported database (see tests/data/README.md). Same numbers as the
    FSANZ workbook; used so planner tests run on real AFCD values without a network connection."""
    import csv
    import gzip
    with gzip.open(path, "rt", newline="") as fh:
        out = []
        for row in csv.DictReader(fh):
            rec = {k: row[k] for k in ("key", "name", "classification", "per")}
            rec["classification"] = rec["classification"] or None
            for k in SNAPSHOT_FIELDS[4:]:
                rec[k] = _num(row[k])
            out.append(rec)
    return out


def write_snapshot(path: str, db_url: str | None = None) -> int:
    """Export the imported AFCD foods table to a gzipped CSV (the test snapshot)."""
    import csv
    import gzip
    with session_factory(db_url)() as s, gzip.open(path, "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(SNAPSHOT_FIELDS)
        rows = s.scalars(select(Food).order_by(Food.key)).all()
        for f in rows:
            w.writerow([getattr(f, k) if getattr(f, k) is not None else "" for k in SNAPSHOT_FIELDS])
    return len(rows)


def main(argv=None):
    argv = argv or sys.argv[1:]
    cmd = argv[0] if argv else "all"
    if cmd in ("fetch", "all"):
        fetch()
    if cmd in ("load", "all"):
        print(load())
    if cmd == "snapshot":
        out = argv[1] if len(argv) > 1 else os.path.join(ROOT, "backend", "tests", "data", "afcd_foods.csv.gz")
        print(f"wrote {write_snapshot(out)} foods to {out}")


if __name__ == "__main__":
    main()
