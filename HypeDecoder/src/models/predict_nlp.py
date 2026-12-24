"""Local predictions from saved review text or ingredient-only fallback."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import ingredient_roles, summarize_text, vectorize
from src.models.train_nlp import MODEL
from src.models.train_v4 import ROOT, parse_size_ml
from src.preprocessing.model_inputs import add_features

REVIEWS_PATH = ROOT / "data/interim/reviews_clean.parquet"
CATALOG_PATHS = (
    ROOT / "data/labeled/products_labeled_v4.csv",
    ROOT / "data/interim/products_merged.csv",
)
FALLBACK_MODEL = ROOT / "models/unified_v3_2.joblib"


def _validated_tokens(price_usd, ingredients):
    import json
    import math

    from src.preprocessing.ingredients_parser import parse_ingredients

    if isinstance(price_usd, bool) or not math.isfinite(float(price_usd)) or float(price_usd) <= 0:
        raise ValueError("Expected a positive USD price")
    if not isinstance(ingredients, str):
        raise ValueError("Provide one ingredient declaration")
    raw = ingredients if ingredients.lstrip().startswith("[") else json.dumps([ingredients])
    parsed = parse_ingredients(raw)
    if parsed["parse_status"] != "ok":
        raise ValueError(parsed["parse_reason"])

    return parsed["ingredient_tokens"]


def _load_saved_reviews(product_id, reviews_path: Path = REVIEWS_PATH):
    """Load saved cleaned reviews for one product without asking the user."""
    if not product_id or not reviews_path.exists():
        return pd.DataFrame(columns=["product_id", "review_text"])
    return pd.read_parquet(
        reviews_path,
        columns=["product_id", "review_text", "flag_invalid_rating"],
        filters=[("product_id", "=", product_id), ("flag_invalid_rating", "=", False)],
    )


def _predict_without_reviews(price_usd, functional_category, tokens, size=None, note=None):
    """Fallback to the ingredient-only v3.2 model when saved reviews are unavailable."""
    bundle = joblib.load(FALLBACK_MODEL)
    if functional_category not in bundle["supported_categories"]:
        raise ValueError("Unsupported functional category")
    frame = pd.DataFrame([{
        "tokens_list": tokens,
        "functional_category": functional_category,
        "price_usd": float(price_usd),
        "size": size or "",
    }])
    inputs = add_features(frame)[bundle["feature_schema"]]
    pipeline = bundle["pipeline"]
    scores = pipeline.predict_proba(inputs)[0]
    positive = float(scores[list(pipeline.classes_).index(1)])
    code = int(positive >= bundle["threshold"])
    return {
        "estimate": bundle["label_names"][code],
        "hype_flag": bool(code),
        "model_version": bundle["model_version"],
        "used_reviews": False,
        "review_count": 0,
        "positive_texts": 0,
        "negative_texts": 0,
        "ingredient_roles": ingredient_roles(tokens),
        "note": note or "No saved reviews available; used ingredient-only model.",
    }


def analyze_reviews(texts, *, bundle=None):
    """Return one polarity estimate per supplied English text in input order."""
    if isinstance(texts, str):
        texts = [texts]
    texts = list(texts)
    if not texts or any(not isinstance(t, str) or not t.strip() for t in texts):
        raise ValueError("Supply nonblank English review texts")
    matrix = vectorize(texts)
    usable = matrix.getnnz(axis=1) > 0
    if bundle is None:
        bundle = joblib.load(MODEL)
    scores = np.full(len(texts), np.nan)
    if usable.any():
        scores[usable] = bundle["sentiment"].predict_proba(matrix[usable])[:, 1]
    return pd.DataFrame({"positive_score": scores, "polarity": np.where(
        usable, np.where(scores >= 0.5, "positive", "negative"), "unavailable"
    )})


def predict_nlp(product_id, price_usd, functional_category, ingredients, reviews=None, size=None):
    """Predict verdict using v6 with saved/supplied reviews, or fallback to v3.2 if reviews=None."""
    tokens = _validated_tokens(price_usd, ingredients)
    auto_loaded = reviews is None
    if auto_loaded:
        reviews = _load_saved_reviews(product_id)
    if not isinstance(reviews, pd.DataFrame) or not {"product_id", "review_text"} <= set(reviews):
        raise ValueError("Expected cleaned product_id and review_text columns")
    if not product_id or reviews.product_id.isna().any() or (not reviews.empty and not reviews.product_id.eq(product_id).all()):
        raise ValueError("All reviews must match one product ID")
    if "flag_invalid_rating" in reviews:
        reviews = reviews.loc[reviews.flag_invalid_rating.eq(False)]
    texts = reviews.review_text.dropna()
    texts = texts.loc[texts.str.strip().ne("")]
    if len(texts) < 10:
        if auto_loaded:
            return _predict_without_reviews(
                price_usd, functional_category, tokens, size=size,
                note=f"Found {len(texts)} saved reviews (<10 needed for v6); used ingredient-only model.",
            )
        raise ValueError("At least ten nonblank review texts are required")
    bundle = joblib.load(MODEL)
    if functional_category not in bundle["supported_categories"]:
        raise ValueError("Unsupported functional category")
    sentiment = analyze_reviews(texts, bundle=bundle)
    sentiment = sentiment.dropna(subset=["positive_score"])
    if len(sentiment) < 10:
        if auto_loaded:
            return _predict_without_reviews(
                price_usd, functional_category, tokens, size=size,
                note=f"Found {len(sentiment)} usable saved reviews (<10 needed for v6); used ingredient-only model.",
            )
        raise ValueError("At least ten usable review texts are required")
    row = summarize_text([product_id] * len(sentiment), sentiment.positive_score.to_numpy())
    row["log_review_count"] = np.log1p(len(reviews))
    row["price_usd"] = float(price_usd)
    row["functional_category"] = functional_category
    row["size_ml"] = parse_size_ml(size)
    row["tokens_list"] = [tokens]
    row["tokens_text"] = " || ".join(tokens)
    row["ingredient_count"] = len(tokens)
    code = int(bundle["pipeline"].predict(row[bundle["feature_schema"]])[0])
    negative = int(sentiment.polarity.eq("negative").sum())
    return {
        "estimate": bundle["label_names"][code], "hype_flag": bool(code),
        "model_version": bundle["model_version"], "used_reviews": True,
        "review_count": len(reviews),
        "positive_texts": len(sentiment) - negative, "negative_texts": negative,
        "ingredient_roles": ingredient_roles(tokens),
    }


def predict_by_product_id(product_id):
    """Let the user simply pick a product_id; pull catalog fields and saved reviews automatically."""
    for path in CATALOG_PATHS:
        if not path.exists():
            continue
        df = pd.read_csv(path)
        hit = df.loc[df["product_id"].astype(str) == str(product_id)]
        if hit.empty:
            continue
        row = hit.iloc[0]
        size_val = row["size"] if "size" in row and pd.notna(row["size"]) else None
        return predict_nlp(
            product_id=str(row["product_id"]),
            price_usd=float(row["price_usd"]),
            functional_category=str(row["functional_category"]),
            ingredients=str(row["ingredients"]),
            reviews=None,
            size=size_val,
        )
    raise ValueError(f"Product ID not found in local catalog: {product_id}")
