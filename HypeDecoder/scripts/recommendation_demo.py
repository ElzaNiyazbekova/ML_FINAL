"""Four example recommendations. Run python -m scripts.recommendation_demo."""
import json

from src.recommender.similarity import find_alternatives, jaccard_similarity, load_catalog, optimize_cart


def most_expensive_flagged(catalog, category):
    """Example product: the most expensive one that the reference rule calls Mixed or Overhyped."""
    flagged = catalog[catalog.verdict.ne("Worth it") & catalog.functional_category.eq(category)]
    return flagged.sort_values("price_usd", ascending=False).iloc[0]


def show(title, result, keys):
    print(f"\n=== {title} ===")
    print(json.dumps({key: result[key] for key in keys}, indent=2))


def main():
    catalog, skin = load_catalog()
    cream = most_expensive_flagged(catalog, "moisturizers")
    serum = most_expensive_flagged(catalog, "face_serums")
    totals = ["status", "budget", "original_total", "revised_total", "savings", "remaining_budget_gap",
              "swaps", "explanation"]

    similarity, shared = jaccard_similarity(["water", "glycerin", "niacinamide"], ["water", "glycerin", "squalane"])
    print(f"=== Jaccard example: 2 shared of 4 = {similarity} {shared} ===")

    cart = [{"product_id": cream.product_id, "quantity": 1}]
    show("Scenario 1: Single replacement",
         optimize_cart(cart, cream.price_usd, catalog, skin, skin_type="oily"), totals)

    cart = [{"product_id": cream.product_id, "quantity": 2}, {"product_id": serum.product_id, "quantity": 1}]
    budget = round(2 * cream.price_usd + serum.price_usd, 2)
    show("Scenario 2: Multiple quantities",
         optimize_cart(cart, budget, catalog, skin, skin_type="combination"), totals)

    # A category with a Worth it product that has fewer than ten ratings from oily skin.
    few = skin[skin.skin_type.eq("oily") & skin.review_count.lt(10)].merge(catalog, on="product_id")
    category = few[few.verdict.eq("Worth it") & ~few.out_of_stock].functional_category.iloc[0]
    product = most_expensive_flagged(catalog, category)
    show(f"Scenario 3: Sparse skin-type ratings ({category})",
         find_alternatives(product.product_id, catalog, skin, "oily", top_k=3),
         ["brand_name", "product_name", "status", "alternatives"])

    cart = [{"product_id": cream.product_id, "quantity": 2}]
    show("Scenario 4: Budget too small", optimize_cart(cart, 5, catalog, skin),
         ["status", "budget", "original_total", "cheapest_possible_total", "shortfall",
          "remaining_budget_gap", "explanation"])


if __name__ == "__main__":
    main()
