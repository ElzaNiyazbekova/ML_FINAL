"""Generate the local search index from available project snapshots."""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"


def rows(path):
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as file:
            yield from csv.DictReader(file)


def build():
    ratings = defaultdict(dict)
    for row in rows(DATA / "interim/reviews_by_skin_type.csv"):
        if row["skin_type"] in ("normal", "dry", "oily", "combination"):
            ratings[row["product_id"]][row["skin_type"]] = [
                round(float(row["mean_rating"]), 2), int(row["review_count"])
            ]
    ingredients = {
        r["product_id"]: json.loads(r["ingredient_tokens"] or "[]")
        for r in rows(DATA / "interim/ingredient_features.csv")
        if r["parse_status"] == "ok"
    }
    for row in rows(DATA / "labeled/products_labeled_v3.csv"):
        key = row["product_id"]
        tokens = ingredients.get(key)
        price = float(row.get("price_usd") or 0)
        if not (row.get("functional_category") and tokens and tokens[0] and
                math.isfinite(price) and price > 0):
            continue
        yield dict(id=key, source="Sephora", name=row["product_name"],
                   brand=row["brand_name"], category=row["functional_category"],
                   price=price, ml=float(row.get("size_ml") or 0) or None,
                   ingredients=", ".join(tokens), tokens=tokens, ratings=ratings[key],
                   historical=row.get("verdict_strict") or None)
