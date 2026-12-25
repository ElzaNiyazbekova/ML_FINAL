"""Rank v6 Worth it products and unscored formula matches from the same snapshot used for web inference."""
from functools import lru_cache
import re

import pandas as pd

from src.preprocessing.model_inputs import add_features
from src.product_snapshot import DATA, build, rows
from src.recommender.similarity import MIN_SKIN_RATINGS, jaccard_similarity
from src.review_cache import catalog
from src.store import normalize


def family(item):
    return normalize(item["brand"] + " " + item["name"])


@lru_cache(maxsize=1)
def scored_products(pipeline, schema):
    stats = catalog()
    products = list(build())
    items = [item for item in products if item["id"] in stats]
    groups = {r["product_id"]: r["group_id"] for r in rows(DATA / "interim/cv_folds_v2.csv")}
    stock = {r["product_id"]: r["out_of_stock"] for r in rows(DATA / "processed/product_info.csv")}
    for item in products:
        key = item["id"]
        item.update(group=groups.get(key), available=stock.get(key) in ("0", "0.0"),
                    worth=None, positive=None, reviews=None)
    result = {item["id"]: item for item in products}
    if not items:
        return result
    frame = add_features(pd.DataFrame([
        dict(tokens_list=i["tokens"], price_usd=i["price"], functional_category=i["category"],
             size=f"{i['ml']} ml" if i["ml"] else "", **stats[i["id"]]) for i in items
    ]))
    probabilities = pipeline.predict_proba(frame[list(schema)])[:, list(pipeline.classes_).index(0)]
    for item, score in zip(items, probabilities):
        key = item["id"]
        item.update(worth=float(score),
                    reviews=int(stats[key]["usable"]), positive=1 - stats[key]["negative_share"])
    return result


def skin_rating(item, skin):
    rating, count = item.get("ratings", {}).get(skin, (None, 0))
    return rating if count >= MIN_SKIN_RATINGS else None


def eye_mask(item):
    return bool(re.search(r"\b(masks?|patch(?:es)?)\b", item["name"], re.I))


def recommend(source, items, budget, skin):
    ranked = []
    for item in items:
        if (item["category"] != source["category"]
                or (item["worth"] is not None and item["worth"] <= .5)
                or not item["available"] or item["id"] == source.get("id")
                or (budget is not None and item["price"] > budget)
                or (source.get("group") and item["group"] == source["group"])
                or (source["category"] == "eye_treatments" and eye_mask(item) != eye_mask(source))
                or family(item) == family(source)):
            continue
        overlap, shared = jaccard_similarity(source["tokens"], item["tokens"])
        if not overlap or overlap == 1:
            continue
        # Without a verdict, require more evidence than one common ingredient.
        if item["worth"] is None and (len(shared) < 2 or overlap < .1):
            continue
        ranked.append(dict(id=item["id"], name=item["name"], brand=item["brand"],
                           ml=item["ml"], price=item["price"], worth=item["worth"],
                           positive=item["positive"], reviews=item["reviews"],
                           rating=skin_rating(item, skin), overlap=overlap, shared=shared,
                           count=len(item["tokens"]), group=item["group"] or family(item)))
    ranked.sort(key=lambda r: (r["worth"] is None, -r["overlap"], -(r["rating"] or 0), r["price"], r["id"]))
    choices = []
    seen = set()
    for candidate in ranked:
        group = candidate.pop("group")
        if candidate["worth"] is not None and len(choices) >= 3:
            continue
        if group not in seen:
            choices.append(candidate)
            seen.add(group)
            if candidate["worth"] is None:
                break
    return choices
