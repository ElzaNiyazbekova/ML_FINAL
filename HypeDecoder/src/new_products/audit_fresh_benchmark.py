"""Check which newly collected products are really new and have enough data to evaluate.

    python -m src.new_products.audit_fresh_benchmark --products FILE --reviews FILE
"""
import argparse
import re

import pandas as pd

from src.models.train_v4 import ROOT

HIST_CATALOG = ROOT / "data/processed/product_info.csv"
PILOT_FILE = ROOT / "data/raw/pilot_products_2026-12-19.csv"


def _norm(value):
    """Lowercase letters and digits only, so spelling and punctuation do not matter."""
    return "" if pd.isna(value) else re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _filled(column):
    return column.fillna("").astype(str).str.strip().ne("")


def audit(products_path, reviews_path):
    collected = pd.read_csv(products_path, dtype={"product_id": str})
    history = pd.read_csv(HIST_CATALOG, low_memory=False)
    pilot = pd.read_csv(PILOT_FILE, dtype={"product_id": str})
    products = collected.drop_duplicates("product_id")
    print("=== Day 10 (D5) Fresh Benchmark Reconciliation ===")
    print(f"Collected rows:             {len(collected)}")
    print(f"Unique product_ids:         {len(products)}")

    # Remove known products step by step, so each one is counted once.
    names = products.brand_name.map(_norm) + "|" + products.product_name.map(_norm)
    formulas = products.ingredients.map(_norm)
    known_names = set(history.brand_name.map(_norm) + "|" + history.product_name.map(_norm))
    known_formulas = set(history.ingredients.map(_norm)) - {""}
    for label, known in [
        ("pilot IDs:      ", products.product_id.isin(pilot.product_id)),
        ("exact hist ID:  ", products.product_id.isin(history.product_id)),
        ("brand+name fam: ", names.isin(known_names)),
        ("exact formula:  ", formulas.isin(known_formulas)),
    ]:
        known = known[products.index]
        print(f"Excluded - {label} {known.sum()}")
        products = products[~known]
    print(f"Remaining unseen products:  {len(products)}")

    checks = {
        "has category:            ": _filled(products.functional_category),
        "has positive price_usd:  ": products.price_usd.gt(0),
        "has formula text:        ": _filled(products.ingredients),
        "has loves_count:         ": products.loves_count.ge(0),
    }
    for label, passed in checks.items():
        print(f"  {label} {passed.sum()}")

    reviews = pd.read_csv(reviews_path, dtype={"product_id": str})
    print(f"Review rows loaded:         {len(reviews)}")
    reviews = reviews[reviews.product_id.isin(products.product_id)].drop_duplicates("review_id")
    dated = reviews.rating.between(1, 5) & pd.to_datetime(reviews.submission_time, errors="coerce").notna()
    counts = reviews[dated & _filled(reviews.review_text)].product_id.value_counts()
    enough = products.product_id.isin(counts[counts >= 10].index)
    print(f"  dated ratings (1-5):      {dated.sum()}")
    print(f"  rows with is_recommended: {reviews.is_recommended.notna().sum()}")
    print(f"  rows with skin_type:      {_filled(reviews.skin_type).sum()}")
    print(f"  unseen w/ >=10 usable:    {enough.sum()}")

    eligible = enough & pd.DataFrame(checks).all(axis=1)
    print(f"Eligible (rule + v6):       {eligible.sum()}")
    if eligible.any():
        print("STATUS: READY FOR D6 — run frozen rule and saved v6 model once.")
    else:
        print("STATUS: BLOCKED — keep external metrics pending and mark D6 deferred.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--products", required=True)
    parser.add_argument("--reviews", required=True)
    args = parser.parse_args()
    audit(args.products, args.reviews)
