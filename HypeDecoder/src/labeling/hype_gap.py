'''C6: compare products within category and price band, without verdicts.'''
from pathlib import Path

import numpy as np
import pandas as pd

BANDS = ["under_30", "30_to_under_60", "60_plus"]
KEYS = ["tertiary_category", "price_band"]
METRICS = ["loves_count", "product_score"]
MIN_SIZE = 20


def product_score(ingredient_score, review_score):
    return 0.70 * ingredient_score + 0.30 * review_score


def gap(popularity_percentile, score_percentile):
    return popularity_percentile - score_percentile


def percentile(values):
    ranks = values.rank(method="average", ascending=True)
    return 100 * (ranks - 1) / (len(values) - 1)


def rank_products(products):
    out = products[["product_id", "tertiary_category", "price_usd", "loves_count",
                    "ingredient_score", "review_score"]].copy()
    if out.product_id.isna().any() or not out.product_id.is_unique:
        raise ValueError("Expected unique, nonmissing product IDs")
    for col in ["ingredient_score", "review_score"]:
        if not out[col].dropna().between(0, 100).all():
            raise ValueError(f"Invalid {col}")
    eligible = out.ingredient_score.notna() & out.review_score.notna()
    peers = out.loc[eligible]
    for col in ["price_usd", "loves_count"]:
        if peers[col].isna().any() or not np.isfinite(peers[col]).all():
            raise ValueError(f"Missing or nonfinite {col} for eligible products")
    if (peers.price_usd <= 0).any() or (peers.loves_count < 0).any() or (peers.loves_count % 1 != 0).any():
        raise ValueError("Expected positive prices and nonnegative integer loves")
    if peers.tertiary_category.fillna("").str.strip().eq("").any():
        raise ValueError("Missing eligible category")

    out["product_score"] = product_score(out.ingredient_score, out.review_score)
    out["price_band"] = pd.cut(out.price_usd, [0, 30, 60, np.inf], right=False, labels=BANDS)
    out["group_size"] = pd.Series(index=out.index, dtype="Int64")
    out["rank_status"] = "missing_component"
    out["popularity_percentile"] = np.nan
    out["score_percentile"] = np.nan
    summary = []
    for key, group in out.loc[eligible].groupby(KEYS, observed=True):
        n = len(group)
        idx = group.index
        status = "ranked"
        if n < MIN_SIZE:
            status = "too_small"
        elif (group[METRICS].nunique() < 2).any():
            status = "no_variation"
        out.loc[idx, "group_size"] = n
        out.loc[idx, "rank_status"] = status
        row = dict(zip(KEYS, key), size=n, status=status)
        for metric in METRICS:
            counts = group[metric].value_counts()
            tied = counts[counts > 1]
            row[metric + "_tied_values"] = len(tied)
            row[metric + "_tied_products"] = int(tied.sum())
        summary.append(row)
        if status == "ranked":
            out.loc[idx, "popularity_percentile"] = percentile(group.loves_count)
            out.loc[idx, "score_percentile"] = percentile(group.product_score)
    out["hype_gap"] = gap(out.popularity_percentile, out.score_percentile)
    return out, pd.DataFrame(summary)


def rank_catalog():
    folder = Path(__file__).resolve().parents[2] / "data" / "interim"
    products = pd.read_csv(folder / "products_scored.csv", dtype={"product_id": "string"},
                           float_precision="round_trip")
    ranked, summary = rank_products(products)
    ranked.to_csv(folder / "products_ranked.csv", index=False)
    return summary


if __name__ == "__main__":
    print(rank_catalog().to_string(index=False))
