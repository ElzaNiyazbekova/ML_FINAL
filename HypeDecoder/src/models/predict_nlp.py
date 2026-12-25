"""Verdict for one product: v6 when it has 10+ reviews, otherwise the ingredient-only model v3.2."""
import json
import math

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import ingredient_roles, summarize_text, vectorize
from src.models.train_nlp import MODEL, REVIEWS
from src.models.train_v4 import ROOT, V4_DATA, parse_size_ml
from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import add_features

CATALOG = ROOT / "data/interim/products_merged.csv"
FALLBACK_MODEL = ROOT / "models/unified_v3_2.joblib"
MIN_REVIEWS = 10


def _validated_tokens(price_usd, ingredients):
    """Check the price and split the ingredient text into names."""
    if not 0 < float(price_usd) < math.inf:
        raise ValueError("Expected a positive USD price")
    is_list = ingredients.lstrip().startswith("[")
    parsed = parse_ingredients(ingredients if is_list else json.dumps([ingredients]))
    if parsed["parse_status"] != "ok":
        raise ValueError(parsed["parse_reason"])
    return parsed["ingredient_tokens"]


def analyze_reviews(texts, *, bundle=None):
    """Return a score from 0 to 1 and a polarity for each English review, in the same order."""
    texts = [texts] if isinstance(texts, str) else list(texts)
    if not texts or any(not isinstance(t, str) or not t.strip() for t in texts):
        raise ValueError("Supply nonblank English review texts")
    bundle = bundle or joblib.load(MODEL)
    matrix = vectorize(texts)
    usable = matrix.getnnz(axis=1) > 0  # at least one word was recognised
    scores = np.full(len(texts), np.nan)
    if usable.any():
        scores[usable] = bundle["sentiment"].predict_proba(matrix[usable])[:, 1]
    polarity = np.where(scores >= 0.5, "positive", "negative")
    return pd.DataFrame({"positive_score": scores, "polarity": np.where(usable, polarity, "unavailable")})


def add_product(review_stats, price_usd, functional_category, size, tokens):
    """Add the product columns that v6 needs to a table of review statistics."""
    return review_stats.assign(
        price_usd=float(price_usd), functional_category=functional_category, size_ml=parse_size_ml(size),
        ingredient_count=len(tokens), tokens_list=[tokens] * len(review_stats), tokens_text=" || ".join(tokens),
    )


def _result(bundle, code, tokens, **details):
    return {"estimate": bundle["label_names"][code], "hype_flag": bool(code),
            "model_version": bundle["model_version"], **details, "ingredient_roles": ingredient_roles(tokens)}


def _check_category(bundle, functional_category):
    if functional_category not in bundle["supported_categories"]:
        raise ValueError("Unsupported functional category")


def _predict_without_reviews(price_usd, functional_category, tokens, size, found):
    bundle = joblib.load(FALLBACK_MODEL)
    _check_category(bundle, functional_category)
    row = add_features(pd.DataFrame([{
        "tokens_list": tokens, "functional_category": functional_category,
        "price_usd": float(price_usd), "size": size or "",
    }]))
    score = bundle["pipeline"].predict_proba(row[bundle["feature_schema"]])[0, 1]
    return _result(
        bundle, int(score >= bundle["threshold"]), tokens,
        used_reviews=False, review_count=0, positive_texts=0, negative_texts=0,
        note=f"Found {found} usable saved reviews (<{MIN_REVIEWS} needed for v6); used ingredient-only model.",
    )


def predict_nlp(product_id, price_usd, functional_category, ingredients, reviews=None, size=None):
    """Predict the verdict from the given reviews, or from the saved ones if reviews is None."""
    tokens = _validated_tokens(price_usd, ingredients)
    use_saved = reviews is None
    if use_saved:
        reviews = pd.read_parquet(REVIEWS, columns=["product_id", "review_text", "flag_invalid_rating"],
                                  filters=[("product_id", "=", product_id)])
    if not reviews.product_id.eq(product_id).all():
        raise ValueError("All reviews must match one product ID")
    if "flag_invalid_rating" in reviews:
        reviews = reviews[reviews.flag_invalid_rating.eq(False)]

    texts = reviews.review_text[reviews.review_text.fillna("").str.strip().ne("")]
    bundle = joblib.load(MODEL)
    sentiment = analyze_reviews(texts, bundle=bundle).dropna() if len(texts) else texts
    if len(sentiment) < MIN_REVIEWS:
        if use_saved:
            return _predict_without_reviews(price_usd, functional_category, tokens, size, len(sentiment))
        raise ValueError("At least ten nonblank usable review texts are required")

    _check_category(bundle, functional_category)
    stats = summarize_text([product_id] * len(sentiment), sentiment.positive_score.to_numpy())
    stats["log_review_count"] = np.log1p(len(reviews))
    row = add_product(stats, price_usd, functional_category, size, tokens)
    code = int(bundle["pipeline"].predict(row[bundle["feature_schema"]])[0])
    negative = int(sentiment.polarity.eq("negative").sum())
    return _result(
        bundle, code, tokens, used_reviews=True, review_count=len(reviews),
        positive_texts=len(sentiment) - negative, negative_texts=negative,
    )


def predict_by_product_id(product_id):
    """Take everything about a labelled Sephora product from the saved files."""
    products = pd.read_csv(V4_DATA, dtype={"product_id": str})
    formulas = pd.read_csv(CATALOG, dtype={"product_id": str}, usecols=["product_id", "ingredients"])
    match = products[products.product_id.eq(str(product_id))].merge(formulas, on="product_id")
    if match.empty:
        raise ValueError(f"Product ID not found in local catalog: {product_id}")
    row = match.iloc[0]
    return predict_nlp(row.product_id, row.price_usd, row.functional_category, row.ingredients, size=row["size"])
