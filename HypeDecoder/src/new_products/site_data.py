"""Prepare the new products for the website. The website files are not changed.

    python -m src.new_products.site_data

Writes data/new_products/site/:
  catalog.json       77 products with an experimental verdict
  similar.json       413 products without a verdict, usable only as similar products
  alternatives.json  for each Sephora and catalog product: up to three similar products
Items have the same fields as src/product_snapshot.py, plus a few new ones.
"""
import json
import re

import pandas as pd

from src.new_products.ingredient_functions import canonical
from src.new_products.no_review_products import CLOSE, EXTERNAL, FEW_REVIEWS, NO_FILTER, NO_REVIEWS, OUT, PARTIAL, load_external
from src.new_products.train_fresh import PRODUCTS, SIMPLE_SCORES
from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import parse_size_ml
from src.product_snapshot import build
from src.recommender.similarity import jaccard_similarity

SITE = OUT.parent / "site"
MAX_CHOICES = 3
SHOPS = {
    "sentisenti.com": "Senti Senti",
    "koreanskincare.com": "Korean Skincare",
    "www.skincarebyalana.com": "Skincare by Alana",
    "www.peachandlily.com": "Peach & Lily",
}


def item(row, tokens, ml, **extra):
    """One product in the website format. Review texts are never included."""
    return {
        "id": row.product_id, "source": SHOPS[row.url.split("/")[2]], "url": row.url,
        "name": row.product_name, "brand": row.brand_name, "category": row.functional_category,
        "price": row.price_usd, "ml": None if pd.isna(ml) else round(float(ml), 1),
        "ingredients": ", ".join(tokens), "tokens": tokens, "ratings": {}, "historical": None, **extra,
    }


def catalog_items(external):
    """Products scored by v6_no_count_simple. Price and size come from the collected review listing."""
    shop = external.set_index("product_id")
    scores = pd.read_csv(SIMPLE_SCORES, dtype={"product_id": str})
    collected = pd.read_csv(PRODUCTS, dtype={"product_id": str}).set_index("product_id")
    for score in scores.itertuples():
        row = collected.loc[score.product_id].copy()
        row["product_id"], row["url"] = score.product_id, shop.url[row.matched_external_id]
        tokens = parse_ingredients(row.ingredients)["ingredient_tokens"]
        yield item(row, tokens, parse_size_ml(row["size"]), verdict=score.estimate, verdict_status="experimental",
                   accuracy_measured=False, probability_flagged=round(score.prob_mixed_or_overhyped, 3),
                   verdict_stability=score.same_verdict_share, review_count=score.usable_texts)


def similar_items(external):
    """Products with fewer than ten collected reviews. They never get a verdict."""
    sizes = pd.read_csv(EXTERNAL / "features.csv").set_index("product_id").size_ml
    summary = pd.read_csv(OUT / "no_review_products.csv").set_index("product_id")
    for row in external[external.status.isin([NO_REVIEWS, FEW_REVIEWS])].itertuples():
        incomplete = NO_FILTER in str(summary.key_ingredients[row.product_id])
        yield item(row, row.tokens, sizes[row.product_id], verdict=None, verdict_status="not_enough_reviews",
                   review_count=row.reviews_collected, ingredients_incomplete=incomplete)


def family(product):
    return re.sub(r"\W", "", (product["brand"] + product["name"]).casefold())


def eye_mask(product):
    return bool(re.search(r"\b(masks?|patch(?:es)?)\b", product["name"], re.I))


def find_similar(source, products):
    """Same category, overlap of 0.20 or more, most similar first, then cheaper."""
    tokens = {canonical(name) for name in source["tokens"]}
    found = []
    for product in products:
        if (product["category"] != source["category"] or product["ingredients_incomplete"]
                or family(product) == family(source)
                or (source["category"] == "eye_treatments" and eye_mask(product) != eye_mask(source))):
            continue
        overlap, shared = jaccard_similarity(tokens, product["tokens"])
        if overlap and overlap >= PARTIAL:
            found.append({"id": product["id"], "overlap": round(overlap, 3),
                          "match_level": "close" if overlap >= CLOSE else "partial", "shared": shared,
                          "price": product["price"], "price_change": round(product["price"] - source["price"], 2)})
    return sorted(found, key=lambda f: (-f["overlap"], f["price"], f["id"]))[:MAX_CHOICES]


def main():
    external = load_external()
    catalog, similar = list(catalog_items(external)), list(similar_items(external))
    sephora = list(build())
    alternatives = {p["id"]: found for p in sephora + catalog if (found := find_similar(p, similar))}
    SITE.mkdir(parents=True, exist_ok=True)
    for name, data in (("catalog", catalog), ("similar", similar), ("alternatives", alternatives)):
        text = json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False)
        (SITE / f"{name}.json").write_text(text, encoding="utf-8")
    for name, items in (("catalog", catalog), ("similar", similar)):
        print(name, len(items), pd.Series([p["source"] for p in items]).value_counts().to_dict())
    print("Sephora products with a similar new product:", sum(p["id"] in alternatives for p in sephora), "of", len(sephora))
    print("Catalog products with one:", sum(p["id"] in alternatives for p in catalog), "of", len(catalog))


if __name__ == "__main__":
    main()
