"""Day 10 (D5) audit of a fresh external benchmark before D6 evaluation."""
import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HIST_CATALOG = ROOT / "data/processed/product_info.csv"
PILOT_FILE = ROOT / "data/raw/pilot_products_2026-12-19.csv"


def _norm(value):
    if pd.isna(value):
        return ""
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _brand_col(df):
    return "brand_name" if "brand_name" in df.columns else "brand"


def _name_col(df):
    return "product_name" if "product_name" in df.columns else "name"


def _present(df, col):
    if col not in df.columns:
        return pd.Series(False, index=df.index)
    s = df[col]
    if s.dtype == object:
        return s.notna() & s.astype(str).str.strip().ne("")
    return s.notna()


def audit(products_path: Path, reviews_path: Path | None = None):
    fresh = pd.read_csv(products_path)
    hist = pd.read_csv(HIST_CATALOG)
    pilot = pd.read_csv(PILOT_FILE) if PILOT_FILE.exists() else pd.DataFrame(columns=["product_id"])

    n_collected = len(fresh)
    fresh["product_id"] = fresh["product_id"].astype(str).str.strip()
    dedup = fresh.drop_duplicates(subset=["product_id"], keep="first").copy()
    n_dup_ids = n_collected - len(dedup)

    hist_ids = set(hist["product_id"].astype(str).str.strip())
    pilot_ids = set(pilot["product_id"].astype(str).str.strip())
    hist_keys = {
        (_norm(b), _norm(n))
        for b, n in zip(hist[_brand_col(hist)], hist[_name_col(hist)])
        if _norm(b) and _norm(n)
    }
    hist_formulas = set()
    if "ingredients" in hist.columns:
        hist_formulas = {_norm(x) for x in hist["ingredients"] if _norm(x)}

    # Sequential exclusion so every collected product is counted exactly once.
    rem = dedup.copy()
    is_pilot = rem["product_id"].isin(pilot_ids)
    n_pilot = int(is_pilot.sum())
    rem = rem.loc[~is_pilot].copy()

    is_exact_id = rem["product_id"].isin(hist_ids)
    n_exact_id = int(is_exact_id.sum())
    rem = rem.loc[~is_exact_id].copy()

    b_col, n_col = _brand_col(rem), _name_col(rem)
    if b_col in rem.columns and n_col in rem.columns:
        fam_keys = list(zip(rem[b_col].map(_norm), rem[n_col].map(_norm)))
        is_fam = pd.Series([k in hist_keys for k in fam_keys], index=rem.index)
    else:
        is_fam = pd.Series(False, index=rem.index)
    n_fam = int(is_fam.sum())
    rem = rem.loc[~is_fam].copy()

    f_col = next((c for c in ["ingredients_raw", "ingredients", "tokens_text"] if c in rem.columns), None)
    if f_col and hist_formulas:
        is_formula = rem[f_col].map(_norm).isin(hist_formulas) & rem[f_col].map(_norm).ne("")
    else:
        is_formula = pd.Series(False, index=rem.index)
    n_formula = int(is_formula.sum())
    unseen = rem.loc[~is_formula].copy()

    # Field checks on unseen rows
    has_cat = _present(unseen, "functional_category") | _present(unseen, "tertiary_category")
    has_price = pd.to_numeric(unseen["price_usd"], errors="coerce").gt(0) if "price_usd" in unseen.columns else pd.Series(False, index=unseen.index)
    has_loves = pd.to_numeric(unseen["loves_count"], errors="coerce").ge(0) if "loves_count" in unseen.columns else pd.Series(False, index=unseen.index)
    has_formula = _present(unseen, f_col) if f_col else pd.Series(False, index=unseen.index)

    n_reviews_rows = 0
    n_ge10_usable = 0
    n_with_rec = 0
    n_with_skin = 0
    n_dated_ratings = 0
    eligible_review_ids = set()

    if reviews_path and reviews_path.exists():
        rev = pd.read_csv(reviews_path)
        n_reviews_rows = len(rev)
        rev["product_id"] = rev["product_id"].astype(str).str.strip()
        rev = rev.loc[rev["product_id"].isin(unseen["product_id"])].copy()
        if "review_id" in rev.columns:
            rev = rev.drop_duplicates(subset=["review_id"])
        rating_ok = pd.to_numeric(rev["rating"], errors="coerce").between(1, 5) if "rating" in rev.columns else pd.Series(False, index=rev.index)
        date_ok = pd.to_datetime(rev["submission_time"], errors="coerce").notna() if "submission_time" in rev.columns else pd.Series(False, index=rev.index)
        text_ok = _present(rev, "review_text")
        usable = rev.loc[rating_ok & date_ok & text_ok]
        counts = usable.groupby("product_id").size()
        eligible_review_ids = set(counts[counts >= 10].index)
        n_ge10_usable = len(eligible_review_ids)
        n_dated_ratings = int((rating_ok & date_ok).sum())
        if "is_recommended" in rev.columns:
            n_with_rec = int(rev["is_recommended"].notna().sum())
        if "skin_type" in rev.columns:
            n_with_skin = int(_present(rev, "skin_type").sum())

    base_ok = has_cat & has_price & has_loves & has_formula
    eligible = unseen.loc[base_ok & unseen["product_id"].isin(eligible_review_ids)]

    print("=== Day 10 (D5) Fresh Benchmark Reconciliation ===")
    print(f"Products file:              {products_path}")
    print(f"Reviews file:               {reviews_path if reviews_path and reviews_path.exists() else 'ABSENT'}")
    print(f"Collected rows:             {n_collected}")
    print(f"Duplicate product_ids:      {n_dup_ids}")
    print(f"Unique product_ids:         {len(dedup)}")
    print(f"Excluded - pilot IDs:       {n_pilot}")
    print(f"Excluded - exact hist ID:   {n_exact_id}")
    print(f"Excluded - brand+name fam:  {n_fam}")
    print(f"Excluded - exact formula:   {n_formula}")
    print(f"Remaining unseen products:  {len(unseen)}")
    print(f"  has category:             {int(has_cat.sum())}")
    print(f"  has positive price_usd:   {int(has_price.sum())}")
    print(f"  has formula text:         {int(has_formula.sum())}")
    print(f"  has loves_count:          {int(has_loves.sum())}")
    print(f"Review rows loaded:         {n_reviews_rows}")
    print(f"  dated ratings (1-5):      {n_dated_ratings}")
    print(f"  rows with is_recommended: {n_with_rec}")
    print(f"  rows with skin_type:      {n_with_skin}")
    print(f"  unseen w/ >=10 usable:    {n_ge10_usable}")
    print(f"Eligible (rule + v6):       {len(eligible)}")
    if len(eligible) == 0:
        print("STATUS: BLOCKED — keep external metrics pending and mark D6 deferred.")
    else:
        print("STATUS: READY FOR D6 — run frozen rule and saved v6 model once.")


def main():
    parser = argparse.ArgumentParser(description="Audit fresh benchmark CSVs for Day 10 D5.")
    parser.add_argument("--products", type=Path, required=True, help="Path to fresh_products_YYYY-MM-DD.csv")
    parser.add_argument("--reviews", type=Path, default=None, help="Optional path to fresh_reviews_YYYY-MM-DD.csv")
    args = parser.parse_args()
    audit(args.products, args.reviews)


if __name__ == "__main__":
    main()
