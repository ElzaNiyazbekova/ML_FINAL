"""Reproduce skincare coverage and add low-review sensitivity labels locally."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.labeling.hype_gap_v2 import assign_verdict, FIXED_LABELS
from src.preprocessing.model_inputs import add_features

ROOT = Path(__file__).resolve().parents[2]
INTERIM = ROOT / "data/interim"
LABELED = ROOT / "data/labeled"
SCENARIOS = {"strict": 10, "moderate": 5, "expanded": 1}


def coverage(skin):
    """One mutually exclusive evidence group per product, retaining the v2 reason."""
    cols = [
        "product_id",
        "primary_category",
        "secondary_category",
        "tertiary_category",
        "functional_category",
        "review_count",
        "parse_status",
        "label_status",
        "exclusion_reason",
        "verdict",
        "target_binary",
    ]
    cov = skin[cols].copy()
    few = cov.review_count < 10
    bad = cov.parse_status.ne("ok")
    eligible = cov.label_status.eq("eligible")
    cov["coverage_group"] = np.select(
        [eligible, few | bad], ["v2_labeled", "insufficient_evidence"], "category_or_peer_gap"
    )
    cov["evidence_issue"] = np.select(
        [cov.review_count.eq(0), few & bad, few, bad],
        ["no_reviews", "low_reviews_and_formula_issue", "low_reviews_only", "formula_issue_only"],
        "",
    )
    cov["low_review_candidate"] = (
        cov.review_count.between(1, 9) & ~bad & cov.functional_category.notna()
    ).astype(int)
    return cov


def rank_grid(values):
    """Retain multiplicities. Each distinct value gets its average rank."""
    values = np.asarray(values, dtype=float)
    x, counts = np.unique(values, return_counts=True)
    if len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Invalid or constant reference distribution")
    ranks = np.cumsum(counts) - (counts + 1) / 2
    return x, 100 * ranks / (len(values) - 1)


def interp_percentile(value, values):
    x, y = rank_grid(values)
    return np.interp(value, x, y, left=0.0, right=100.0)


def restore_reference(skin, ref):
    """Older v2 JSON omitted duplicate values. Restore from the frozen rows only."""
    strict = skin[skin.label_status.eq("eligible")]
    checked = set()
    for (cat, band), rows in strict.groupby(["functional_category", "price_band"]):
        key = f"{cat}__{band}"
        group = ref["groups"][key]
        if len(rows) != group["size"] or len(rows) < ref["min_group_size"]:
            raise ValueError(f"Inconsistent reference group {key}")
        for field, stored, pct in [
            ("loves_count", "loves_values", "popularity_percentile"),
            ("product_score", "score_values", "score_percentile"),
        ]:
            values = rows[field].astype(float)
            np.testing.assert_allclose(np.unique(values), np.unique(group[stored]), rtol=0, atol=1e-10)
            group[stored] = sorted(values.tolist())
            np.testing.assert_allclose(
                interp_percentile(values, group[stored]), rows[pct], atol=1e-10, rtol=0
            )
        checked.add(key)
    if checked != set(ref["groups"]) or sum(g["size"] for g in ref["groups"].values()) != len(strict):
        raise ValueError("Reference does not cover the strict cohort")
    ref["version"] = "v3.1-frozen-v2-average-ranks"
    return ref


def price_band(meta, price):
    strategy = meta["strategy"]
    if strategy == "fixed_30_60":
        return FIXED_LABELS[int(np.searchsorted([30, 60], price, side="right"))]
    if strategy == "tertiles":
        return ["q1_low", "q2_mid", "q3_high"][
            int(np.searchsorted(meta["cutpoints"], price, side="right"))
        ]
    if "median" in strategy:
        return "low_half" if price < meta["median"] else "high_half"
    if strategy == "single_band":
        return "all_prices"
    raise ValueError(f"Unknown band strategy {strategy}")


def recover(row, ref):
    fields = [row.mean_rating, row.ingredient_score, row.loves_count, row.price_usd]
    if not np.isfinite(fields).all() or not (
        1 <= row.mean_rating <= 5
        and 0 <= row.ingredient_score <= 100
        and row.loves_count >= 0
        and row.price_usd > 0
    ):
        return None
    cat = row.functional_category
    band = price_band(ref["band_strategies"][cat], row.price_usd)
    group = ref["groups"].get(f"{cat}__{band}")
    if group is None:
        return None
    review = 25 * (row.mean_rating - 1)
    score = 0.7 * row.ingredient_score + 0.3 * review
    popularity = interp_percentile(row.loves_count, group["loves_values"])
    quality = interp_percentile(score, group["score_values"])
    return [band, review, score, popularity, quality, popularity - quality]


def build_v3_dataset():
    v2 = pd.read_csv(
        LABELED / "products_labeled_v2.csv", dtype={"product_id": str}, float_precision="round_trip"
    )
    skin = v2[v2.primary_category.eq("Skincare")].copy().reset_index(drop=True)
    if len(skin) != 2140 or not skin.product_id.is_unique or skin.review_count.isna().any():
        raise ValueError("Historical skincare snapshot changed")
    cov = coverage(skin)
    skin = skin.join(cov[["coverage_group", "evidence_issue", "low_review_candidate"]])
    ref = restore_reference(skin, json.loads((INTERIM / "rank_reference_v2.json").read_text()))
    skin["tokens_list"] = skin.ingredient_tokens.fillna("[]").map(
        lambda s: [t.strip().lower() for t in json.loads(s) if t.strip()]
    )
    skin = add_features(skin)
    for setting in SCENARIOS:
        skin["verdict_" + setting] = skin.verdict
        skin["target_" + setting] = skin.target_binary
    skin["recovery_status"] = np.where(
        skin.label_status.eq("eligible"), "v2_strict_original", "excluded"
    )
    evidence = [
        "price_band",
        "review_score",
        "product_score",
        "popularity_percentile",
        "score_percentile",
        "hype_gap",
    ]
    cols = [name + "_v3" for name in evidence]
    skin[cols] = skin[evidence].copy()
    skin["exclusion_expanded"] = skin.exclusion_reason
    for i, row in skin[skin.low_review_candidate.eq(1)].iterrows():
        result = recover(row, ref)
        if result is None:
            skin.loc[i, "exclusion_expanded"] = "invalid_inputs_or_missing_reference"
            continue
        skin.loc[i, cols] = result
        verdict = assign_verdict(result[-1])
        for setting, threshold in SCENARIOS.items():
            if row.review_count >= threshold:
                skin.loc[i, "verdict_" + setting] = verdict
                skin.loc[i, "target_" + setting] = int(verdict != "Worth it")
        skin.loc[i, "recovery_status"] = (
            "recovered_5_to_9_reviews" if row.review_count >= 5 else "recovered_1_to_4_reviews"
        )
        skin.loc[i, "exclusion_expanded"] = np.nan
    for setting, threshold in SCENARIOS.items():
        labeled = skin["target_" + setting].notna()
        assert (skin.loc[labeled, "review_count"] >= threshold).all()
        assert skin.loc[labeled, "ingredient_count"].gt(0).all()
        assert (
            skin.loc[labeled, "hype_gap_v3"]
            .map(assign_verdict)
            .equals(skin.loc[labeled, "verdict_" + setting])
        )
    assert skin.target_strict.equals(skin.target_binary)
    assert skin.target_expanded.isna().equals(skin.exclusion_expanded.notna())
    cov.to_csv(INTERIM / "skincare_coverage_v3.csv", index=False)
    (INTERIM / "rank_reference_v3.json").write_text(json.dumps(ref, indent=2))
    save = [
        "product_id",
        "primary_category",
        "secondary_category",
        "tertiary_category",
        "functional_category",
        "brand_name",
        "product_name",
        "price_usd",
        "size",
        "size_ml",
        "price_per_ml",
        "ingredient_count",
        "review_count",
        "parse_status",
        "coverage_group",
        "evidence_issue",
        "low_review_candidate",
        "recovery_status",
        "exclusion_reason",
        "exclusion_expanded",
        "hype_gap",
        "ingredient_score",
    ] + cols
    for setting in SCENARIOS:
        save.extend(["verdict_" + setting, "target_" + setting])
    skin[save].to_csv(LABELED / "products_labeled_v3.csv", index=False)
    print("Skincare coverage", len(skin), skin.recovery_status.value_counts().to_dict())
    return skin


if __name__ == "__main__":
    build_v3_dataset()
