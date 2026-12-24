"""Look up historical reviews independently from the searchable product index."""
from functools import lru_cache

import pandas as pd

from src.product_snapshot import DATA, rows, build
from src.review_cache import SOURCE, aggregate


@lru_cache(maxsize=1)
def archive():
    indexed = {p["id"] for p in build()}
    tokens = {r["product_id"]: r["ingredient_tokens"] for r in rows(DATA / "interim/ingredient_features.csv")
              if r["parse_status"] == "ok"}
    import json
    return {
        r["product_id"]: dict(id=r["product_id"], name=r["product_name"], brand=r["brand_name"],
                              category=r["functional_category"], price=r["price_usd"], ml=r["size_ml"],
                              ingredients=", ".join(json.loads(tokens.get(r["product_id"]) or "[]")),
                              count=int(float(r["review_count"])))
        for r in rows(DATA / "labeled/products_labeled_v3.csv")
        if r["product_id"] not in indexed and float(r["review_count"] or 0) >= 10
    }


@lru_cache(maxsize=512)
def review_stats(product_id, classifier):
    frame = pd.read_parquet(SOURCE, columns=["product_id", "review_text"],
                            filters=[("product_id", "=", product_id), ("flag_invalid_rating", "=", False)])
    return aggregate({"sentiment": classifier}, frame).get(product_id)
