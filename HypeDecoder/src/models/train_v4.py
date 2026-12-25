"""Training data, numeric product features and the compared algorithms.

The saved models look up RichDomainTransformer and split_inci here by name, so keep both names.
"""
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from src.features.category_rubrics import (
    ANTIOXIDANTS, EMOLLIENTS, EXFOLIANTS_CHEMICAL, HUMECTANTS,
    OCCLUSIVES, SOOTHING_BARRIER, SURFACTANTS, UV_FILTERS,
)
from src.preprocessing.model_inputs import split_inci  # noqa: F401

SEED = 42
ROOT = Path(__file__).resolve().parents[2]
V4_DATA = ROOT / "data/labeled/products_labeled_v4.csv"
V2_DATA = ROOT / "data/labeled/products_labeled_v2.csv"

FRAGRANCE_IRRITANTS = {
    "fragrance", "parfum", "fragrance/parfum", "linalool", "limonene",
    "geraniol", "citronellol", "citral", "eugenol", "benzyl salicylate",
    "benzyl benzoate", "hexyl cinnamal", "coumarin",
}
DRYING_ALCOHOLS = {
    "alcohol denat.", "alcohol denat", "sd alcohol 40-b", "isopropyl alcohol", "ethanol",
}
FAMILIES = [HUMECTANTS, EMOLLIENTS, OCCLUSIVES, SOOTHING_BARRIER,
            ANTIOXIDANTS, EXFOLIANTS_CHEMICAL, SURFACTANTS, UV_FILTERS]
TOP5_FAMILIES = [HUMECTANTS, EMOLLIENTS, SOOTHING_BARRIER, ANTIOXIDANTS]


def parse_size_ml(size):
    """Size in ml. The v6 models were trained with this version, so it stays separate
    from the stricter parse_size_ml in model_inputs."""
    text = str(size).lower()
    if match := re.search(r"(\d+(?:\.\d+)?)\s*(ml|milliliter)", text):
        return float(match[1])
    if match := re.search(r"(\d+(?:\.\d+)?)\s*fl\.?\s*oz", text):
        return float(match[1]) * 29.5735
    return np.nan


class RichDomainTransformer(BaseEstimator, TransformerMixin):
    """Turn price, size and ingredients into 22 numbers. Only fit() learns from the data."""

    def fit(self, X, y=None):
        self.cat_median_ = X.groupby("functional_category")["price_usd"].median().to_dict()
        self.global_median_ = float(X["price_usd"].median())
        return self

    def transform(self, X):
        rows = []
        for row in X.itertuples(index=False):
            price, size, tokens = row.price_usd, row.size_ml, row.tokens_list
            names, top5 = set(tokens), set(tokens[:5])
            usual_price = self.cat_median_.get(row.functional_category, self.global_median_)
            rows.append([
                price,
                row.ingredient_count,
                size,
                price / size if size > 0 else np.nan,
                math.log1p(price),
                math.log1p(price / usual_price),
                math.log1p(len(tokens)),
                *[len(names & family) / max(len(tokens), 1) for family in FAMILIES],
                bool(names & FRAGRANCE_IRRITANTS),
                bool(names & DRYING_ALCOHOLS),
                *[len(top5 & family) for family in TOP5_FAMILIES],
                bool(top5 & {"water", "aqua"}),
            ])
        return np.array(rows, dtype=float)


def get_models():
    # Imported here because the website loads this file without these two libraries.
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier

    return {
        "logreg": LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000, random_state=SEED),
        "svm": LinearSVC(C=0.5, class_weight="balanced", max_iter=5000, random_state=SEED),
        "rf": RandomForestClassifier(
            n_estimators=300, max_depth=12, min_samples_leaf=3,
            class_weight="balanced", random_state=SEED, n_jobs=-1,
        ),
        "xgb": XGBClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8, eval_metric="logloss",
            random_state=SEED, n_jobs=1,
        ),
        "lgbm": LGBMClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05, num_leaves=15,
            min_child_samples=15, class_weight="balanced",
            random_state=SEED, n_jobs=1, verbose=-1,
        ),
    }


def load_v4():
    """The 1,613 labelled products (v4) with their ingredient lists (v2)."""
    products = pd.read_csv(V4_DATA, dtype={"product_id": str})
    tokens = pd.read_csv(V2_DATA, dtype={"product_id": str}, usecols=["product_id", "ingredient_tokens"])
    products = products.merge(tokens, on="product_id", how="left", validate="one_to_one")
    products["tokens_list"] = products.ingredient_tokens.map(json.loads)
    products["tokens_text"] = products.tokens_list.map(" || ".join)
    products["size_ml"] = products["size"].map(parse_size_ml)
    if products.groupby("group_id").fold.nunique().max() != 1:
        raise ValueError("One product family is in several folds")
    return products
