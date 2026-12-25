"""Train v6: a text model for reviews and a product model for the verdict.

    python -m src.models.train_nlp

Product families never cross folds, so every score below comes from models
that have not seen the product or its variants.
"""
from itertools import combinations

import joblib
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, average_precision_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from src.features.formula_patterns import family_patterns
from src.features.nlp_features import POLARITY, VOLUME, fit_sentiment, summarize_text, vectorize
from src.models.train_v4 import ROOT, RichDomainTransformer, get_models, load_v4, split_inci

BASE = ["price_usd", "ingredient_count", "size_ml", "functional_category",
        "tokens_list", "tokens_text"]
LABELS = {0: "Worth it", 1: "Mixed or Overhyped"}

MODEL = ROOT / "models/v6/nlp_verdict.joblib"
REVIEWS = ROOT / "data/interim/reviews_clean.parquet"
REPORT = ROOT / "reports/nlp_evaluation.csv"


def load_inputs():
    """Return products, their usable reviews and the reviews as a word matrix."""
    products = load_v4()
    reviews = pd.read_parquet(REVIEWS, columns=["product_id", "review_text", "is_recommended"],
                              filters=[("flag_invalid_rating", "=", False)])
    reviews = reviews[reviews.product_id.isin(products.product_id)]
    counts = products.product_id.map(reviews.product_id.value_counts())
    if not counts.eq(products.review_count).all():
        raise ValueError("Review data differs from v4")
    products["log_review_count"] = np.log1p(counts)

    reviews = reviews[reviews.review_text.fillna("").str.strip().ne("")]
    matrix = vectorize(reviews.review_text)
    usable = matrix.getnnz(axis=1) > 0  # at least one word was recognised
    reviews = reviews[usable].reset_index(drop=True)
    reviews["fold"] = reviews.product_id.map(products.set_index("product_id").fold)
    return products, reviews, matrix[usable]


def cross_fit(matrix, folds, answers):
    """Score reviews with text models that never saw their fold.

    held_out: one score per review, for text metrics and the final product model.
    nested[k]: scores for testing fold k. Its training reviews are also scored without fold k.
    """
    known = np.isfinite(answers)

    def predict(excluded):
        train = known & ~excluded
        return fit_sentiment(matrix[train], answers[train]).predict_proba(matrix[excluded])[:, 1]

    keys = np.unique(folds)
    held_out = np.empty(len(folds))
    nested = {key: np.empty(len(folds)) for key in keys}
    for key in keys:
        test = folds == key
        held_out[test] = nested[key][test] = predict(test)
    # A model without folds i and j scores fold j when testing i, and fold i when testing j.
    for i, j in combinations(keys, 2):
        pair = (folds == i) | (folds == j)
        scores = predict(pair)
        nested[i][folds == j] = scores[folds[pair] == j]
        nested[j][folds == i] = scores[folds[pair] == i]
    return held_out, nested


def product_model(estimator, signals, families=True):
    """Preprocessing and classifier in one pipeline. signals are the review columns to use."""
    numbers = make_pipeline(RichDomainTransformer(), SimpleImputer(strategy="median"), StandardScaler())
    names = TfidfVectorizer(tokenizer=split_inci, token_pattern=None, lowercase=False)
    blocks = [
        ("num", numbers, ["price_usd", "ingredient_count", "size_ml", "functional_category", "tokens_list"]),
        ("cat", OneHotEncoder(handle_unknown="ignore"), ["functional_category"]),
        ("inci", names, "tokens_text"),
        ("reviews", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), signals),
    ]
    if families:
        roles = make_pipeline(FunctionTransformer(family_patterns), DictVectorizer())
        blocks.append(("roles", roles, ["tokens_text", "functional_category"]))
    return Pipeline([("prep", ColumnTransformer(blocks)), ("model", estimator)])


def score_vector(pipe, X):
    """Probability of class 1. SVM has no probabilities, so its margin is squeezed into 0..1."""
    if hasattr(pipe, "predict_proba"):
        return pipe.predict_proba(X)[:, 1]
    return expit(pipe.decision_function(X))


def metrics(name, labels, scores, folds):
    preds = (scores >= 0.5).astype(int)
    fold_f1 = [f1_score(labels[folds == i], preds[folds == i], average="macro") for i in np.unique(folds)]
    tn, fp, fn, tp = (int(n) for n in confusion_matrix(labels, preds, labels=[0, 1]).ravel())
    values = {
        "mean_macro_f1": np.mean(fold_f1),
        "std_macro_f1": np.std(fold_f1),
        "oof_macro_f1": f1_score(labels, preds, average="macro"),
        "accuracy": accuracy_score(labels, preds),
        "roc_auc": roc_auc_score(labels, scores),
        "pr_auc": average_precision_score(labels, scores),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "precision_1": tp / max(tp + fp, 1),
        "recall_1": tp / max(tp + fn, 1),
        "specificity_0": tn / max(tn + fp, 1),
        "fpr_0": fp / max(fp + tn, 1),
        "fnr_1": fn / max(fn + tp, 1),
    }
    return {"model": name, **{key: round(float(v), 4) if isinstance(v, float) else v for key, v in values.items()}}


def evaluate(products, reviews, nested):
    """Compare algorithms and feature sets on five folds."""
    models = get_models()
    signals = POLARITY + VOLUME
    # name: (algorithm, review columns, use ingredient families)
    experiments = {
        "logreg_inci_volume": ("logreg", VOLUME, True),
        "logreg_inci_sentiment": ("logreg", POLARITY, True),
        "logreg_no_inci": ("logreg", signals, False),
        "logreg_no_category_roles": ("logreg", signals, False),
        **{f"{name}_nlp": (name, signals, True) for name in models},
    }
    y, folds = products.target_binary.to_numpy(), products.fold.to_numpy()
    scores = {name: np.empty(len(y)) for name in experiments}
    for fold, text_scores in nested.items():
        test = folds == fold
        data = products.join(summarize_text(reviews.product_id, text_scores), on="product_id")
        for name, (algorithm, columns, families) in experiments.items():
            X = data[BASE + columns]
            pipe = product_model(models[algorithm], columns, families)
            if name == "logreg_no_inci":
                X = X.assign(tokens_list=[[]] * len(X), ingredient_count=0)
                pipe.set_params(prep__inci="drop")
            pipe.fit(X[~test], y[~test])
            scores[name][test] = score_vector(pipe, X[test])
    return [{"unit": "product", **metrics(name, y, s, folds)} for name, s in scores.items()]


def save_model(path, version, name, data, signals, sentiment):
    """Fit the product model on all rows and save it together with the text model."""
    schema = BASE + signals
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "model_version": version, "model_name": name, "feature_schema": schema, "label_names": LABELS,
        "pipeline": product_model(get_models()["logreg"], signals).fit(data[schema], data.target_binary),
        "sentiment": sentiment,
        "supported_categories": sorted(data.functional_category.unique()),
    }, path)


def main():
    products, reviews, matrix = load_inputs()
    print(f"{len(products)} products, {len(reviews)} usable texts")
    folds, answers = reviews.fold.to_numpy(), reviews.is_recommended.to_numpy(float)
    known = np.isfinite(answers)
    text_scores, nested = cross_fit(matrix, folds, answers)

    text = metrics("text_recommendation", answers[known], text_scores[known], folds[known])
    report = pd.DataFrame([{"unit": "review", **text}, *evaluate(products, reviews, nested)])
    print(report.to_string(index=False))
    report.to_csv(REPORT, index=False)

    # The product model learns from held-out text scores. New products get the final text model.
    data = products.join(summarize_text(reviews.product_id, text_scores), on="product_id")
    save_model(MODEL, "v6", "logreg_nlp", data, POLARITY + VOLUME, fit_sentiment(matrix[known], answers[known]))


if __name__ == "__main__":
    main()
