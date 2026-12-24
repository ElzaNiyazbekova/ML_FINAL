"""Descriptive audit of the web snapshot. Run python -m scripts.audit_web_v6."""
import numpy as np
import pandas as pd
from scipy.special import expit

from src.demo_api import Product, features, load_model
from src.product_snapshot import build
from src.review_cache import catalog


def main():
    cache = catalog()
    products = list(build())
    items = [x for x in products if x["id"] in cache]
    bundle = load_model()
    pipe = bundle["pipeline"]
    frames = []
    for item in items:
        product = Product(product_id=item["id"], ingredients=item["ingredients"],
                          tokens=item["tokens"], price_usd=item["price"],
                          size_ml=item["ml"], functional_category=item["category"])
        assert product.functional_category in bundle["supported_categories"]
        frames.append(features(product))
    stats = pd.DataFrame([cache[x["id"]] for x in items])
    data = pd.concat([pd.concat(frames, ignore_index=True), stats], axis=1)
    X = data[bundle["feature_schema"]]
    p = pipe.predict_proba(X)[:, 1]
    flag = p >= .5
    positive = 1 - stats.negative_share
    print("Eligible / all", len(p), len(products))
    for name, mask in [("All", p >= 0), ("Worth it", ~flag), ("Overhyped", flag)]:
        print(name, mask.sum(), "positive share mean", positive[mask].mean(),
              "median reviews", stats.usable[mask].median(), "median price", X.price_usd[mask].median())
    print("Class 1 probability bins [0,.1), ...", np.histogram(p, np.linspace(0, 1, 11))[0])
    print("Near cutoff", ((p >= .45) & (p < .55)).sum())
    for limit in [.7, .8, .9]:
        mask = positive >= limit
        print("Positive share >=", limit, "flagged / total", flag[mask].sum(), mask.sum())
    prep, model = pipe
    terms = prep.transform(X).multiply(model.coef_[0]).tocsr()
    np.testing.assert_allclose(terms.sum(axis=1).A1 + model.intercept_[0], pipe.decision_function(X))
    blocks = prep.output_indices_
    # RichDomainTransformer: USD, price/ml, log price, log relative price.
    price = terms[:, blocks["num"]][:, [0, 3, 4, 5]].sum(axis=1).A1
    sentiment = terms[:, blocks["reviews"]].toarray()
    for change in [.8, 1.2]:
        adjusted = pipe.predict_proba(X.assign(price_usd=X.price_usd * change))[:, 1]
        print("Price multiplier", change, "mean delta pp", (adjusted-p).mean()*100,
              "mean absolute pp", abs(adjusted-p).mean()*100, "flips", ((adjusted >= .5) != flag).sum())
    high = (positive >= .9) & flag
    for key, values in [("price", price), ("sentiment", sentiment[:, :3].sum(axis=1)),
                        ("volume", sentiment[:, 3])]:
        print("High-positive flagged with positive contribution from", key, (high & (values > 0)).sum())
    i = next(i for i, x in enumerate(items) if x["id"] == "P384537")
    print(items[i]["name"], p[i], stats.iloc[i].to_dict(), "price term", price[i])
    print("Review inputs", prep.named_transformers_["reviews"][-1].mean_, "terms", sentiment[i])
    print("Positive share percentile", (positive <= positive[i]).mean())
    logits = pipe.decision_function(X)
    for key, values in [("price", price), ("volume", sentiment[:, 3]),
                        ("all review inputs", sentiment.sum(axis=1))]:
        neutral = expit(logits - values)
        print("Training mean baseline for", key, "Algenist", neutral[i],
              "flag to worth", (flag & (neutral < .5)).sum(),
              "worth to flag", (~flag & (neutral >= .5)).sum(),
              "high positive flag to worth", (high & (neutral < .5)).sum())
    print(pd.crosstab(pd.Series([x["historical"] for x in items]).fillna("unknown"), flag))
    print("Blocks", {k: float(terms[i, s].sum()) for k, s in blocks.items()})


if __name__ == "__main__":
    main()
