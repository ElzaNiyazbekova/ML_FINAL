"""Local predictions from review text and an ingredient declaration."""
import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import ingredient_roles, summarize_text, vectorize
from src.models.train_nlp import MODEL
from src.models.train_v4 import parse_size_ml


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


def predict_nlp(product_id, price_usd, functional_category, ingredients, reviews, size=None):
    """Use the full available cleaned review history for a single skincare product."""
    tokens = _validated_tokens(price_usd, ingredients)
    if not isinstance(reviews, pd.DataFrame) or not {"product_id", "review_text"} <= set(reviews):
        raise ValueError("Expected cleaned product_id and review_text columns")
    if not product_id or reviews.product_id.isna().any() or not reviews.product_id.eq(product_id).all():
        raise ValueError("All reviews must match one product ID")
    if "flag_invalid_rating" in reviews:
        reviews = reviews.loc[reviews.flag_invalid_rating.eq(False)]
    texts = reviews.review_text.dropna()
    texts = texts.loc[texts.str.strip().ne("")]
    if len(texts) < 10:
        raise ValueError("At least ten nonblank review texts are required")
    bundle = joblib.load(MODEL)
    if functional_category not in bundle["supported_categories"]:
        raise ValueError("Unsupported functional category")
    sentiment = analyze_reviews(texts, bundle=bundle)
    sentiment = sentiment.dropna(subset=["positive_score"])
    if len(sentiment) < 10:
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
        "model_version": bundle["model_version"], "review_count": len(reviews),
        "positive_texts": len(sentiment) - negative, "negative_texts": negative,
        "ingredient_roles": ingredient_roles(tokens),
    }
