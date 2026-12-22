"""v2.0 multi-category ranking, Hype Gap, weak labels, and rank reference.

Preserves frozen v1.1 fixed price bands (<$30, $30-<$60, >=$60) for
moisturizers (exact parity with v1.1). For other categories where fixed bands
yield <20 peers in a band, uses within-category quantile bands (tertiles for
n>=60, median split for 40<=n<60, single band for 20<=n<40). Never merges
unrelated categories.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

MIN_SIZE = 20
FIXED_BAND_CATEGORIES = {"moisturizers", "face_serums", "face_masks"}
FIXED_LABELS = ["under_30", "30_to_under_60", "60_plus"]


def percentile_avg_tie(values: pd.Series) -> pd.Series:
    ranks = values.rank(method="average", ascending=True)
    return 100.0 * (ranks - 1.0) / (len(values) - 1.0)


def assign_price_bands(df: pd.DataFrame) -> tuple[pd.Series, dict]:
    bands = pd.Series("", index=df.index, dtype=object)
    band_meta = {}
    elig_mask = df["eligibility_status"] == "eligible_for_ranking"

    for cat, g in df.loc[elig_mask].groupby("functional_category"):
        n = len(g)
        if cat in FIXED_BAND_CATEGORIES:
            b = pd.cut(g["price_usd"], [0, 30, 60, np.inf], right=False, labels=FIXED_LABELS).astype(str)
            bands.loc[g.index] = b
            band_meta[cat] = {"strategy": "fixed_30_60", "edges": [0, 30, 60, "inf"], "counts": b.value_counts().to_dict()}
        elif n >= 60:
            q1, q2 = float(g["price_usd"].quantile(1 / 3)), float(g["price_usd"].quantile(2 / 3))
            b = pd.Series("q2_mid", index=g.index)
            b.loc[g["price_usd"] < q1] = "q1_low"
            b.loc[g["price_usd"] >= q2] = "q3_high"
            # If quantile ties leave any band < MIN_SIZE, fall back to median split
            if b.value_counts().min() < MIN_SIZE:
                med = float(g["price_usd"].median())
                b = np.where(g["price_usd"] < med, "low_half", "high_half")
                b = pd.Series(b, index=g.index)
                band_meta[cat] = {"strategy": "median_split_tie_fallback", "median": round(med, 2), "counts": b.value_counts().to_dict()}
            else:
                band_meta[cat] = {"strategy": "tertiles", "cutpoints": [round(q1, 2), round(q2, 2)], "counts": b.value_counts().to_dict()}
            bands.loc[g.index] = b
        elif n >= 40:
            med = float(g["price_usd"].median())
            b = pd.Series(np.where(g["price_usd"] < med, "low_half", "high_half"), index=g.index)
            bands.loc[g.index] = b
            band_meta[cat] = {"strategy": "median_split", "median": round(med, 2), "counts": b.value_counts().to_dict()}
        else:
            b = pd.Series("all_prices", index=g.index)
            bands.loc[g.index] = b
            band_meta[cat] = {"strategy": "single_band", "counts": b.value_counts().to_dict()}

    return bands, band_meta


def assign_verdict(gap: float) -> str:
    if gap <= -20.0:
        return "Worth it"
    if gap >= 20.0:
        return "Overhyped"
    return "Mixed"


def build_labels_v2() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    root = Path(__file__).resolve().parents[2]
    scored = pd.read_csv(root / "data/interim/products_scored_v2.csv", dtype={"product_id": str}, float_precision="round_trip")
    assert len(scored) == 4092 and scored["product_id"].is_unique

    scored["price_band"] = ""
    scored["price_band"], band_meta = assign_price_bands(scored)
    scored["group_size"] = pd.Series(index=scored.index, dtype="Int64")
    scored["rank_status"] = "missing_component"
    scored["popularity_percentile"] = np.nan
    scored["score_percentile"] = np.nan
    scored["hype_gap"] = np.nan

    reference = {"version": "v2.0", "min_group_size": MIN_SIZE, "band_strategies": band_meta, "groups": {}}
    elig_mask = scored["eligibility_status"] == "eligible_for_ranking"

    for (cat, band), g in scored.loc[elig_mask].groupby(["functional_category", "price_band"]):
        n = len(g)
        idx = g.index
        scored.loc[idx, "group_size"] = n
        if n < MIN_SIZE:
            scored.loc[idx, "rank_status"] = "too_small"
            continue
        if g["loves_count"].nunique() < 2 or g["product_score"].nunique() < 2:
            scored.loc[idx, "rank_status"] = "no_variation"
            continue

        pop_pct = percentile_avg_tie(g["loves_count"])
        scr_pct = percentile_avg_tie(g["product_score"])
        scored.loc[idx, "rank_status"] = "ranked"
        scored.loc[idx, "popularity_percentile"] = pop_pct
        scored.loc[idx, "score_percentile"] = scr_pct
        scored.loc[idx, "hype_gap"] = pop_pct - scr_pct

        # Repeated observations are needed to reproduce average ranks for ties.
        reference["groups"][f"{cat}__{band}"] = {
            "functional_category": cat,
            "price_band": band,
            "size": int(n),
            "loves_min": float(g["loves_count"].min()),
            "loves_max": float(g["loves_count"].max()),
            "score_min": float(g["product_score"].min()),
            "score_max": float(g["product_score"].max()),
            "loves_values": sorted(float(v) for v in g["loves_count"]),
            "score_values": sorted(float(v) for v in g["product_score"]),
        }

    # Save ranked table
    ranked_cols = [
        "product_id", "primary_category", "secondary_category", "tertiary_category",
        "functional_category", "rubric_version", "price_usd", "price_band", "group_size",
        "loves_count", "ingredient_score", "review_score", "product_score",
        "rank_status", "popularity_percentile", "score_percentile", "hype_gap",
    ]
    ranked = scored[ranked_cols].copy()
    ranked.to_csv(root / "data/interim/products_ranked_v2.csv", index=False)

    # Save labels (3-class + binary; missing/unsupported stay empty/NaN!)
    scored["verdict"] = ""
    scored["target_binary"] = pd.Series(index=scored.index, dtype="Int64")
    scored["label_status"] = "insufficient_data"

    ranked_mask = scored["rank_status"] == "ranked"
    scored.loc[ranked_mask, "verdict"] = scored.loc[ranked_mask, "hype_gap"].apply(assign_verdict)
    scored.loc[ranked_mask, "target_binary"] = np.where(scored.loc[ranked_mask, "verdict"] == "Worth it", 0, 1)
    scored.loc[ranked_mask, "label_status"] = "eligible"

    # Populate exclusion reason for newly too_small / no_variation rows
    unranked_elig = elig_mask & (~ranked_mask)
    scored.loc[unranked_elig, "exclusion_reason"] = scored.loc[unranked_elig, "rank_status"]

    scored.to_csv(root / "data/labeled/products_labeled_v2.csv", index=False)
    (root / "data/interim/rank_reference_v2.json").write_text(json.dumps(reference, indent=2), encoding="utf-8")

    # Summary print
    elig = scored[scored["label_status"] == "eligible"]
    print(f"Saved products_ranked_v2.csv, products_labeled_v2.csv, rank_reference_v2.json")
    print(f"Total rows: {len(scored)} | Eligible labeled v2.0: {len(elig)}")
    print("\nVerdict distribution (v2.0):")
    print(elig["verdict"].value_counts().to_string())
    print("\nBinary target (0=Worth it, 1=Mixed/Overhyped):")
    print(elig["target_binary"].value_counts().sort_index().to_string())
    print("\nBy category:")
    print(pd.crosstab(elig["functional_category"], elig["verdict"], margins=True).to_string())
    return ranked, scored, reference


if __name__ == "__main__":
    build_labels_v2()
