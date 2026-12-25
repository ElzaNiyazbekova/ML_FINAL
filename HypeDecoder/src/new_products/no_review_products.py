"""What can be said about external products that do not have enough reviews.

    python -m src.new_products.no_review_products

For each product: what its ingredients do, and the closest Sephora formulas in the same
category with their verdicts. No model is run and the product itself gets no verdict.
Writes data/new_products/no_reviews/ and reports/new_products/products_without_reviews.md.
"""
import json
from collections import Counter

import numpy as np
import pandas as pd

from src.models.train_v4 import ROOT, load_v4
from src.new_products.ingredient_functions import FUNCTIONS, KEY_FUNCTIONS, canonical, describe
from src.new_products.no_review_report import write_report, write_workbook
from src.new_products.train_fresh import PRODUCTS, REVIEWS
from src.recommender.similarity import jaccard_similarity, verdict_from_gap

EXTERNAL = ROOT / "data/external/kbeauty_2024_2026"
OUT = ROOT / "data/new_products/no_reviews"
REPORT = ROOT / "reports/new_products/products_without_reviews.md"

MIN_REVIEWS = 10  # same minimum as v6
PARTIAL, CLOSE = 0.20, 0.30  # ingredient overlap, see the report for the reasoning
MAX_MATCHES = 3

# The same product sold under another listing that already has 10+ collected reviews.
# Checked by hand from brand, name and size (external ID: name in the review collection).
OTHER_LISTING = {
    "SS_7263048990778": "Timeless Bloom Retinol Spot Cream",
    "SS_7405918158906": "PDRN Hyaluronic Acid Capsule 100 Serum Mini",
    "SS_7288174805050": "Micellar Makeup Removing Cleansing Pads",
    "SS_7367879163962": "Maple Energy Infusing Serum",
    "SS_4611688726586": "Green Plum Refreshing Toner: AHA + BHA",
    "SS_7431929856058": "Aqua Factory",
    "KS_15755342807389": "JIWOOGAE One Step Mild Cleansing Pad",
    "KS_15030351692125": "JIWOOGAE Cica BHA Blemish Toner Pad",
}

NO_REVIEWS = "Not enough reviews (none collected)"
FEW_REVIEWS = f"Not enough reviews (fewer than {MIN_REVIEWS})"
ELSEWHERE = "Reviews collected under another listing"
ENOUGH = f"{MIN_REVIEWS} or more reviews collected"
NO_FILTER = "no UV filter in the shop's list, so the list is probably incomplete"


def load_external():
    """The 500 external products with their ingredients and review status."""
    products = pd.read_csv(EXTERNAL / "sources.csv").merge(
        pd.read_csv(EXTERNAL / "products_external.csv", usecols=["product_id", "ingredient_tokens"]),
        on="product_id", validate="1:1")
    products["tokens"] = products.ingredient_tokens.map(
        lambda raw: list(dict.fromkeys(canonical(name) for name in json.loads(raw))))

    collected = pd.read_csv(PRODUCTS, dtype={"product_id": str}).dropna(subset=["matched_external_id"])
    counts = pd.read_csv(REVIEWS, dtype={"product_id": str}).product_id.value_counts()
    linked = collected.set_index("matched_external_id").product_id.map(counts)
    products["reviews_collected"] = products.product_id.map(linked).fillna(0).astype(int)
    products["other_listing"] = products.product_id.map(OTHER_LISTING)
    products["status"] = np.select(
        [products.reviews_collected.ge(MIN_REVIEWS), products.other_listing.notna(), products.reviews_collected.gt(0)],
        [ENOUGH, ELSEWHERE, FEW_REVIEWS], NO_REVIEWS)
    return products


def load_sephora():
    catalog = load_v4()
    catalog["verdict"] = catalog.hype_gap.map(verdict_from_gap)
    catalog["tokens"] = catalog.tokens_list.map(lambda tokens: {canonical(name) for name in tokens})
    return catalog


def ingredient_rows(products):
    """One row per ingredient, in label order."""
    rows = []
    for product in products.itertuples():
        for position, name in enumerate(product.tokens, 1):
            functions, source = describe(name)
            rows.append({
                "product_id": product.product_id,
                "brand_name": product.brand_name,
                "product_name": product.product_name,
                "position": position,
                "ingredient": name,
                "functions": "; ".join(functions) or "not recognised",
                "what_it_does": "; ".join(FUNCTIONS[f] for f in functions) or "Not in our list",
                "source": source,
            })
    return pd.DataFrame(rows)


def key_ingredients(product):
    """Short text with the main functions and up to three ingredients behind each one."""
    found = {}
    for name in product.tokens:
        for function in describe(name)[0]:
            found.setdefault(function, []).append(name)
    parts = []
    if product.functional_category != "sunscreens":
        found.pop("uv_filter", None)  # here these are mostly pigments or stabilisers
    elif "uv_filter" not in found:
        parts.append(NO_FILTER)
    for function in KEY_FUNCTIONS:
        if names := found.get(function):
            extra = f" +{len(names) - 3} more" if len(names) > 3 else ""
            parts.append(f"{function.replace('_', ' ')}: {', '.join(names[:3])}{extra}")
    return " | ".join(parts), "yes" if "fragrance" in found else "none found"


def similar_rows(products, catalog):
    """Up to three Sephora product families per product, and the best overlap found."""
    # Rare shared names say more about a match than water or glycerin, so they are listed first.
    frequency = Counter(name for tokens in catalog.tokens for name in tokens)
    rows, best = [], {}
    for product in products.itertuples():
        pool = catalog[catalog.functional_category.eq(product.functional_category)]
        scored = [(*jaccard_similarity(product.tokens, match.tokens), match) for match in pool.itertuples()]
        scored.sort(key=lambda s: (-s[0], s[2].product_id))
        best[product.product_id] = scored[0][0]
        families = set()
        for overlap, shared, match in scored:
            if overlap < PARTIAL or len(families) == MAX_MATCHES:
                break
            if match.group_id in families:
                continue
            families.add(match.group_id)
            rows.append({
                "product_id": product.product_id,
                "brand_name": product.brand_name,
                "product_name": product.product_name,
                "functional_category": product.functional_category,
                "rank": len(families),
                "overlap": round(overlap, 3),
                "match_level": "close" if overlap >= CLOSE else "partial",
                "sephora_product_id": match.product_id,
                "sephora_brand": match.brand_name,
                "sephora_product": match.product_name,
                "sephora_verdict": match.verdict,
                "sephora_reviews": match.review_count,
                "sephora_mean_rating": round(match.mean_rating, 2),
                "sephora_price_usd": match.price_usd,
                "shared_count": len(shared),
                "shared_ingredients": "; ".join(sorted(shared, key=lambda n: (frequency[n], n))),
                "same_brand": match.brand_name.casefold() == product.brand_name.casefold(),
            })
    return pd.DataFrame(rows), best


def check_sephora(catalog):
    """Does the closest formula share a verdict? Test it on Sephora, where verdicts are known."""
    rows, pairs = [], []
    for _, group in catalog.groupby("functional_category"):
        families, brands, verdicts = (group[c].to_numpy() for c in ("group_id", "brand_name", "verdict"))
        share = group.verdict.value_counts(normalize=True)
        for i, own in enumerate(group.tokens):
            overlap = np.array([len(own & other) / len(own | other) for other in group.tokens])
            other_family = families != families[i]
            pairs.append(overlap[other_family])
            for scope, allowed in (("any", other_family), ("other", other_family & (brands != brands[i]))):
                j = np.where(allowed, overlap, -1).argmax()
                rows.append({"scope": scope, "overlap": overlap[j], "same": verdicts[i] == verdicts[j],
                             "chance": share[verdicts[i]]})
    return pd.DataFrame(rows), np.concatenate(pairs)


def summarize(products, ingredients, similar, best):
    """One row per product with its main ingredients and closest Sephora product."""
    summary = products[["product_id", "brand_name", "product_name", "functional_category", "price_usd", "size",
                        "reviews_collected", "status", "url"]].copy()
    ids = summary.product_id
    known = ingredients[ingredients.source.ne("unknown")]
    top = similar[similar["rank"].eq(1)].set_index("product_id")
    summary["own_verdict"] = "None (not enough reviews)"
    summary["ingredient_count"] = products.tokens.map(len)
    summary["ingredients_explained"] = ids.map(known.product_id.value_counts()).fillna(0).astype(int)
    summary[["key_ingredients", "scent_ingredients"]] = [key_ingredients(p) for p in products.itertuples()]
    summary["best_overlap"] = ids.map(best).round(3)
    summary["similar_sephora_products"] = ids.map(similar.product_id.value_counts()).fillna(0).astype(int)
    summary["match_level"] = ids.map(top.match_level).fillna("no similar product found")
    summary["closest_sephora_product"] = ids.map(top.sephora_brand + " " + top.sephora_product)
    summary["verdict_of_sephora_product"] = ids.map(top.sephora_verdict)
    return summary


def main():
    external = load_external()
    catalog = load_sephora()
    external["no_verdict"] = external.status.isin([NO_REVIEWS, FEW_REVIEWS])
    products = external[external.no_verdict].reset_index(drop=True)
    ingredients = ingredient_rows(products)
    similar, best = similar_rows(products, catalog)
    summary = summarize(products, ingredients, similar, best)

    external[["product_id", "brand_name", "product_name", "functional_category", "reviews_collected",
              "status", "other_listing"]].to_csv(OUT / "no_review_coverage.csv", index=False)
    summary.to_csv(OUT / "no_review_products.csv", index=False)
    ingredients.to_csv(OUT / "no_review_ingredients.csv", index=False)
    similar.to_csv(OUT / "no_review_similar.csv", index=False)
    write_workbook(OUT / "no_review_products.xlsx", summary, ingredients, similar)
    write_report(REPORT, external, summary, ingredients, similar, *check_sephora(catalog), len(catalog))
    print(summary.status.value_counts().to_string())
    print(summary.match_level.value_counts().to_string())


if __name__ == "__main__":
    main()
