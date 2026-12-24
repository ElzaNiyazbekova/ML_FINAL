"""Product features and evaluation helpers for v6.

The saved v6 pipeline looks up RichDomainTransformer and split_inci here.
The versioned CSVs supply the frozen cohort and ingredient tokens.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC

from src.features.category_rubrics import (
    ANTIOXIDANTS,
    EMOLLIENTS,
    EXFOLIANTS_CHEMICAL,
    HUMECTANTS,
    OCCLUSIVES,
    SOOTHING_BARRIER,
    SURFACTANTS,
    UV_FILTERS,
)

SEED = 42
ROOT = Path(__file__).resolve().parents[2]
V4_DATA = ROOT / "data" / "labeled" / "products_labeled_v4.csv"
V2_DATA = ROOT / "data" / "labeled" / "products_labeled_v2.csv"

FRAGRANCE_IRRITANTS = {
    "fragrance", "parfum", "fragrance/parfum", "linalool", "limonene",
    "geraniol", "citronellol", "citral", "eugenol", "benzyl salicylate",
    "benzyl benzoate", "hexyl cinnamal", "coumarin",
}
DRYING_ALCOHOLS = {
    "alcohol denat.", "alcohol denat", "sd alcohol 40-b", "isopropyl alcohol", "ethanol",
}


def split_inci(text: str) -> list[str]:
    return [t for t in str(text).split(" || ") if t]


def parse_tokens(s: str) -> list[str]:
    if pd.isna(s):
        return []
    try:
        vals = json.loads(s)
        return [" ".join(str(t).lower().split()) for t in vals if str(t).strip()]
    except (ValueError, TypeError):
        return []


def parse_size_ml(val) -> float:
    if pd.isna(val):
        return np.nan
    s = str(val).lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(ml|milliliter)", s)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*fl\.?\s*oz", s)
    if m:
        return float(m.group(1)) * 29.5735
    return np.nan


class RichDomainTransformer(BaseEstimator, TransformerMixin):
    """Leak-free numeric + functional ingredient features fit strictly on train fold."""

    def fit(self, X: pd.DataFrame, y=None):
        self.cat_median_ = X.groupby("functional_category")["price_usd"].median().to_dict()
        self.global_median_ = float(X["price_usd"].median())
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        rows = []
        for row in X.itertuples(index=False):
            toks = row.tokens_list
            s = set(toks)
            n_tok = max(len(toks), 1)
            top5 = set(toks[:5])
            price = float(row.price_usd)
            sz = float(row.size_ml) if pd.notna(row.size_ml) else np.nan
            ppm = price / sz if (not np.isnan(sz) and sz > 0) else np.nan
            med = self.cat_median_.get(row.functional_category, self.global_median_)
            rel_price = price / max(med, 1e-6)
            rows.append([
                price,
                float(row.ingredient_count),
                sz,
                ppm,
                math.log1p(max(price, 0.0)),
                math.log1p(max(rel_price, 0.0)),
                math.log1p(len(toks)),
                len(s & HUMECTANTS) / n_tok,
                len(s & EMOLLIENTS) / n_tok,
                len(s & OCCLUSIVES) / n_tok,
                len(s & SOOTHING_BARRIER) / n_tok,
                len(s & ANTIOXIDANTS) / n_tok,
                len(s & EXFOLIANTS_CHEMICAL) / n_tok,
                len(s & SURFACTANTS) / n_tok,
                len(s & UV_FILTERS) / n_tok,
                1.0 if (s & FRAGRANCE_IRRITANTS) else 0.0,
                1.0 if (s & DRYING_ALCOHOLS) else 0.0,
                len(top5 & HUMECTANTS),
                len(top5 & EMOLLIENTS),
                len(top5 & SOOTHING_BARRIER),
                len(top5 & ANTIOXIDANTS),
                1.0 if ("water" in top5 or "aqua" in top5) else 0.0,
            ])
        return np.asarray(rows, dtype=np.float64)


def build_pipeline(estimator) -> Pipeline:
    num_pipe = Pipeline([
        ("domain", RichDomainTransformer()),
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("ohe", OneHotEncoder(handle_unknown="ignore")),
    ])
    inci_pipe = TfidfVectorizer(tokenizer=split_inci, token_pattern=None, lowercase=False)

    prep = ColumnTransformer([
        ("num", num_pipe, ["price_usd", "ingredient_count", "size_ml", "functional_category", "tokens_list"]),
        ("cat", cat_pipe, ["functional_category"]),
        ("inci", inci_pipe, "tokens_text"),
    ])
    return Pipeline([("prep", prep), ("model", estimator)])


def get_models() -> dict:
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


def load_v4() -> pd.DataFrame:
    v4 = pd.read_csv(V4_DATA, dtype={"product_id": str})
    v2_tok = pd.read_csv(V2_DATA, dtype={"product_id": str}, usecols=["product_id", "ingredient_tokens"])
    df = v4.merge(v2_tok, on="product_id", how="left", validate="one_to_one")
    df["tokens_list"] = df["ingredient_tokens"].apply(parse_tokens)
    df["tokens_text"] = df["tokens_list"].apply(lambda toks: " || ".join(toks))
    df["size_ml"] = df["size"].apply(parse_size_ml)

    if df.groupby("group_id")["fold"].nunique().max() != 1:
        raise ValueError("Group leakage detected in v4 folds!")
    return df


def score_vector(pipe: Pipeline, X: pd.DataFrame) -> np.ndarray:
    model = pipe.named_steps["model"]
    if hasattr(model, "predict_proba"):
        return pipe.predict_proba(X)[:, 1]
    return expit(pipe.decision_function(X))


def summarize(y_true, y_pred, scores, fold_f1s, name: str) -> dict:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "model": name,
        "mean_macro_f1": round(float(np.mean(fold_f1s)), 4),
        "std_macro_f1": round(float(np.std(fold_f1s)), 4),
        "oof_macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, scores)), 4),
        "pr_auc": round(float(average_precision_score(y_true, scores)), 4),
        "tp": int(tp), "tn": int(tn), "fp": int(fp), "fn": int(fn),
        "precision_1": round(float(tp / max(tp + fp, 1)), 4),
        "recall_1": round(float(tp / max(tp + fn, 1)), 4),
        "specificity_0": round(float(tn / max(tn + fp, 1)), 4),
        "fpr_0": round(float(fp / max(fp + tn, 1)), 4),
        "fnr_1": round(float(fn / max(fn + tp, 1)), 4),
    }
