"""Apply the saved v6 model to all 1,613 products and count positive and negative reviews."""
from hashlib import sha256
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import summarize_text
from src.models.predict_nlp import analyze_reviews
from src.models.train_nlp import MODEL, REVIEWS
from src.models.train_v4 import ROOT, V2_DATA, V4_DATA, load_v4

CACHE = ROOT / ".cache/day12"
CACHE_INPUTS = [MODEL, V2_DATA, V4_DATA, REVIEWS, Path(__file__), ROOT / "src/features/nlp_features.py",
                ROOT / "src/features/formula_patterns.py", ROOT / "src/models/predict_nlp.py",
                ROOT / "src/models/train_v4.py"]


def count_texts(reviews, columns):
    """Number of positive and negative reviews in each group."""
    groups = reviews.groupby(columns).positive
    return pd.DataFrame({"positive_texts": groups.sum(), "negative_texts": groups.size() - groups.sum()})


def build(products):
    bundle = joblib.load(MODEL)
    reviews = pd.read_parquet(REVIEWS, columns=["product_id", "skin_type", "review_text"],
                              filters=[("flag_invalid_rating", "=", False)])
    reviews = reviews[reviews.product_id.isin(products.product_id)]
    counts = products.product_id.map(reviews.product_id.value_counts())
    if not counts.eq(products.review_count).all():
        raise ValueError("Review data differs from v4")

    reviews = reviews[reviews.review_text.fillna("").str.strip().ne("")]
    reviews = reviews.assign(score=analyze_reviews(reviews.review_text, bundle=bundle).positive_score.to_numpy())
    reviews = reviews.dropna(subset=["score"])
    reviews["positive"] = reviews.score.ge(0.5)

    data = products.join(summarize_text(reviews.product_id, reviews.score.to_numpy()), on="product_id")
    data["log_review_count"] = np.log1p(counts)
    flags = bundle["pipeline"].predict(data[bundle["feature_schema"]]).astype(bool)
    overall = count_texts(reviews, "product_id").join(pd.Series(flags, index=data.product_id, name="v6_flag"))
    return overall.reset_index(), count_texts(reviews, ["product_id", "skin_type"]).reset_index()


def load_evidence():
    """Return products with their v6 flag, and review counts by skin type.

    The result is cached. A change in the data, model or code gives a new cache folder.
    """
    products = load_v4()
    digest = sha256()
    for path in CACHE_INPUTS:
        digest.update(path.read_bytes())
    folder = CACHE / digest.hexdigest()
    if not (folder / "skin.csv").exists():
        folder.mkdir(parents=True, exist_ok=True)
        overall, skin = build(products)
        overall.to_csv(folder / "overall.csv", index=False)
        skin.to_csv(folder / "skin.csv", index=False)
    overall = pd.read_csv(folder / "overall.csv")
    return products.merge(overall, on="product_id", validate="1:1"), pd.read_csv(folder / "skin.csv")
