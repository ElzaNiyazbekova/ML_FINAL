"""Generate the local search index from available project snapshots."""
import csv
import json
import math
from collections import defaultdict, Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
EXTERNAL = DATA / "external/kbeauty_2024_2026"
OUTPUT = ROOT / "public/products.json"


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
    external = {r["product_id"]: r for r in rows(EXTERNAL / "features.csv")}
    for source, path in [
        ("K-beauty", EXTERNAL / "sources.csv"),
        ("Sephora", DATA / "labeled/products_labeled_v3.csv"),
    ]:
        for row in rows(path):
            key = row["product_id"]
            features = external.get(key, {}) if source == "K-beauty" else row
            tokens = ingredients.get(key) or features.get("tokens_text", "").split(" || ")
            price = float(features.get("price_usd") or 0)
            if not (features.get("functional_category") and tokens[0] and
                    math.isfinite(price) and price > 0):
                continue
            yield dict(id=key, source=source, name=row["product_name"],
                       brand=row["brand_name"], category=features["functional_category"],
                       price=price, ml=float(features.get("size_ml") or 0) or None,
                       ingredients=", ".join(tokens), tokens=tokens, ratings=ratings[key],
                       historical=row.get("verdict_strict") or None)


if __name__ == "__main__":
    products = list(build())
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(products, ensure_ascii=False, allow_nan=False), encoding="utf8")
    print(Counter(p["source"] for p in products), "with ratings:", sum(bool(p["ratings"]) for p in products))
