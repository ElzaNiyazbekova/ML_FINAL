"""Day 12 local evidence for the frozen skincare cohort. No training or network access."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import summarize_text
from src.models.predict_nlp import analyze_reviews
from src.models.train_nlp import MODEL
from src.models.train_v4 import ROOT, V2_DATA, V4_DATA, load_v4

REVIEWS = ROOT / "data/interim/reviews_clean.parquet"
CACHE = ROOT / ".cache/day12"


def _cache_key():
    digest = sha256()
    for path in (
        MODEL,
        V2_DATA,
        V4_DATA,
        REVIEWS,
        Path(__file__),
        ROOT / "src/features/nlp_features.py",
        ROOT / "src/features/formula_patterns.py",
        ROOT / "src/models/predict_nlp.py",
        ROOT / "src/models/train_v4.py",
    ):
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()


def _build(products):
    bundle = joblib.load(MODEL)
    if bundle["model_version"] != "v6":
        raise ValueError("Expected the frozen v6 classifier")
    reviews = pd.read_parquet(
        REVIEWS,
        columns=["product_id", "skin_type", "review_text"],
        filters=[("flag_invalid_rating", "=", False)],
    )
    reviews = reviews[reviews.product_id.isin(products.product_id)].copy()
    counts = products.product_id.map(reviews.product_id.value_counts())
    if not counts.eq(products.review_count).all():
        raise ValueError("Review history differs from the frozen cohort")
    reviews = reviews.loc[reviews.review_text.fillna("").str.strip().ne("")].copy()
    scores = []
    for start in range(0, len(reviews), 20000):
        batch = reviews.review_text.iloc[start : start + 20000]
        scores.append(analyze_reviews(batch, bundle=bundle).positive_score.to_numpy())
    reviews["score"] = np.concatenate(scores)
    reviews = reviews.dropna(subset=["score"])
    reviews["positive"] = reviews.score.ge(0.5)

    def totals(columns):
        result = reviews.groupby(columns).positive.agg(["sum", "size"])
        return pd.DataFrame(
            {
                "positive_texts": result["sum"],
                "negative_texts": result["size"] - result["sum"],
            }
        )

    all_text = totals("product_id")
    by_skin = totals(["product_id", "skin_type"]).reset_index()
    by_skin = by_skin[by_skin.skin_type.isin(["dry", "normal", "combination", "oily"])]
    # Only full histories feed v6. The subgroup table is descriptive evidence.
    features = summarize_text(reviews.product_id, reviews.score.to_numpy())
    frame = products.join(features, on="product_id")
    frame["log_review_count"] = np.log1p(counts)
    usable = frame.product_id.map(all_text.sum(axis=1)).ge(10)
    usable &= frame.functional_category.isin(bundle["supported_categories"])
    usable &= frame.tokens_list.map(len).gt(0)
    ready = frame.loc[usable]
    predictions = bundle["pipeline"].predict(ready[bundle["feature_schema"]])
    flags = pd.Series(predictions.astype(bool), index=ready.product_id, name="v6_flag")
    return all_text.join(flags).reset_index(), by_skin


def load_evidence():
    """Cache only aggregate counts and flags. A changed input creates a new cache."""
    products = load_v4()
    folder = CACHE / _cache_key()
    if not folder.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        overall, skin = _build(products)
        with TemporaryDirectory(dir=CACHE) as tmp:
            overall.to_csv(Path(tmp) / "overall.csv", index=False)
            skin.to_csv(Path(tmp) / "skin.csv", index=False)
            if not folder.exists():
                Path(tmp).rename(folder)
    overall = pd.read_csv(folder / "overall.csv", dtype={"v6_flag": "boolean"})
    skin = pd.read_csv(folder / "skin.csv")
    return products.merge(overall, how="left", on="product_id", validate="1:1"), skin
