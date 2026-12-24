"""Minimal CLI demo for HypeDecoder Day 12 (E3 similarity & E4 cart budget)."""
import argparse
import json

from src.recommender.similarity import (
    find_alternatives,
    jaccard_similarity,
    load_catalog,
    optimize_cart,
)


def _pick_flagged(catalog, category=None, exclude_ids=()):
    df = catalog.loc[catalog["verdict"].isin(["Mixed", "Overhyped"]) & (~catalog["product_id"].isin(exclude_ids))]
    if category:
        df = df.loc[df["functional_category"] == category]
    return df.sort_values("price_usd", ascending=False).iloc[0]


def run_demos():
    catalog, skin_df = load_catalog()

    # Completion check: 2 shared ingredients and 4 unique in union => 0.5
    check_sim, check_shared = jaccard_similarity(["water", "glycerin", "niacinamide"], ["water", "glycerin", "squalane"])
    print(f"=== Jaccard unit check: {check_sim:.4f} (shared={check_shared}) ===")
    assert check_sim == 0.5

    # Scenario 1: Single replacement (Overhyped/Mixed -> Worth it)
    p1 = _pick_flagged(catalog, category="moisturizers")
    res1 = optimize_cart(
        [{"product_id": p1["product_id"], "quantity": 1}],
        budget=float(p1["price_usd"]),
        catalog=catalog,
        skin_df=skin_df,
        skin_type="oily",
    )
    print("\n=== Scenario 1: Single replacement ===")
    print(json.dumps({k: res1[k] for k in ["status", "strategy", "budget", "original_total", "revised_total", "savings", "remaining_budget_gap", "swaps", "explanation"]}, indent=2))

    # Scenario 2: Multiple items with quantities > 1
    p2 = _pick_flagged(catalog, category="face_serums", exclude_ids=(p1["product_id"],))
    cart2 = [
        {"product_id": p1["product_id"], "quantity": 2},
        {"product_id": p2["product_id"], "quantity": 1},
    ]
    budget2 = round(float(p1["price_usd"]) * 2 + float(p2["price_usd"]), 2)
    res2 = optimize_cart(cart2, budget=budget2, catalog=catalog, skin_df=skin_df, skin_type="combination")
    print("\n=== Scenario 2: Multiple quantities ===")
    print(json.dumps({k: res2[k] for k in ["status", "strategy", "budget", "original_total", "revised_total", "savings", "remaining_budget_gap", "swaps", "explanation"]}, indent=2))

    # Scenario 3: Sparse skin-type data (<10 ratings for selected skin type)
    sparse_counts = (
        skin_df.loc[(skin_df["skin_type"] == "oily") & (skin_df["review_count"] < 10)]
        .merge(catalog[["product_id", "functional_category", "verdict", "out_of_stock"]], on="product_id")
    )
    sparse_worth = sparse_counts.loc[(sparse_counts["verdict"] == "Worth it") & (~sparse_counts["out_of_stock"])]
    sparse_cat = str(sparse_worth.iloc[0]["functional_category"]) if not sparse_worth.empty else "moisturizers"
    p3 = _pick_flagged(catalog, category=sparse_cat)
    res3 = find_alternatives(p3["product_id"], catalog=catalog, skin_df=skin_df, skin_type="oily", top_k=3)
    print(f"\n=== Scenario 3: Sparse skin-type ratings ({sparse_cat}) ===")
    print(json.dumps({"product": f"{p3['brand_name']} - {p3['product_name']}", "status": res3["status"], "alternatives": res3["alternatives"]}, indent=2))

    # Scenario 4: Budget too small for any eligible cart
    res4 = optimize_cart(
        [{"product_id": p1["product_id"], "quantity": 2}],
        budget=5.00,
        catalog=catalog,
        skin_df=skin_df,
    )
    print("\n=== Scenario 4: Budget too small (no-match) ===")
    print(json.dumps({k: res4[k] for k in ["status", "budget", "original_total", "cheapest_possible_total", "shortfall", "remaining_budget_gap", "explanation"]}, indent=2))


def main():
    parser = argparse.ArgumentParser(description="HypeDecoder Day 12 cart & similarity demo.")
    parser.add_argument("--demo", action="store_true", help="Run all 4 E4 demo scenarios.")
    args = parser.parse_args()
    if args.demo or True:
        run_demos()


if __name__ == "__main__":
    main()
