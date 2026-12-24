"""Train text polarity and a product classifier on disjoint product families."""
from itertools import combinations

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.feature_extraction import DictVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from src.features.formula_patterns import family_patterns
from src.features.nlp_features import POLARITY, VOLUME, fit_sentiment, summarize_text, vectorize
from src.models.train_v4 import ROOT, build_pipeline, get_models, load_v4, score_vector, summarize

BASE = ["price_usd", "ingredient_count", "size_ml", "functional_category",
        "tokens_list", "tokens_text"]
LABELS = {0: "Worth it", 1: "Mixed or Overhyped"}

MODEL = ROOT / "models/v6/nlp_verdict.joblib"
REPORT = ROOT / "reports/nlp_evaluation.csv"


def load_inputs():
    products = load_v4()
    if products[["product_id", "fold", "group_id", "target_binary"]].isna().any().any():
        raise ValueError("Incomplete labels or groups")
    if not products.tokens_list.map(len).eq(products.ingredient_count).all():
        raise ValueError("Ingredient data differs from v4")
    reviews = pd.read_parquet(
        ROOT / "data/interim/reviews_clean.parquet",
        columns=["product_id", "review_text", "is_recommended"],
        filters=[("flag_invalid_rating", "=", False)],
    )
    reviews = reviews[reviews.product_id.isin(products.product_id)].copy()
    counts = reviews.groupby("product_id").size()
    if not products.product_id.map(counts).eq(products.review_count).all():
        raise ValueError("Review data differs from v4")
    products["log_review_count"] = np.log1p(products.product_id.map(counts))
    reviews = reviews.loc[reviews.review_text.fillna("").str.strip().ne("")].reset_index(drop=True)
    if not products.product_id.map(reviews.product_id.value_counts()).ge(10).all():
        raise ValueError("Insufficient review text")
    reviews["fold"] = reviews.product_id.map(products.set_index("product_id").fold)
    return products, reviews


def cross_fit(matrix, folds, responses):
    """For each outer test fold, exclude it from every text model used in that run."""
    keys = np.unique(folds)
    observed = np.isfinite(responses)
    if len(keys) < 3 or not np.isin(responses[observed], [0, 1]).all():
        raise ValueError("Expected at least three folds and binary recommendations")
    held_out = np.full(len(folds), np.nan)
    nested = {key: np.full(len(folds), np.nan) for key in keys}

    def predict(excluded):
        train = observed & ~excluded
        model = fit_sentiment(matrix[train], responses[train])
        return model.predict_proba(matrix[excluded])[:, 1]

    for key in keys:
        test = folds == key
        held_out[test] = predict(test)
        nested[key][test] = held_out[test]
    # A model excluding i and j can score training fold j when testing i, and vice versa.
    for i, j in combinations(keys, 2):
        pair = (folds == i) | (folds == j)
        scores = predict(pair)
        nested[i][folds == j] = scores[folds[pair] == j]
        nested[j][folds == i] = scores[folds[pair] == i]
    if not all(np.isfinite(v).all() for v in nested.values()):
        raise ValueError("Incomplete nested text scores")
    return held_out, nested


def product_model(estimator, signals, families=True):
    model = build_pipeline(clone(estimator))
    scaler = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    model.named_steps["prep"].transformers.append(("reviews", scaler, signals))
    if families:
        roles = make_pipeline(FunctionTransformer(family_patterns), DictVectorizer())
        model.named_steps["prep"].transformers.append(
            ("roles", roles, ["tokens_text", "functional_category"])
        )
    return model


def metrics(name, labels, scores, folds):
    preds = (scores >= 0.5).astype(int)
    f1s = [f1_score(labels[folds == i], preds[folds == i], average="macro")
           for i in np.unique(folds)]
    return summarize(labels, preds, scores, f1s, name)


def train(products, reviews, matrix):
    usable = matrix.getnnz(axis=1) > 0
    if not usable.all():
        reviews = reviews.loc[usable].reset_index(drop=True)
        matrix = matrix[usable]
    if not products.product_id.map(reviews.product_id.value_counts()).ge(10).all():
        raise ValueError("Each product needs at least ten usable reviews")
    print(f"{len(products)} products, {len(reviews)} usable texts")
    folds = reviews.fold.to_numpy()
    labels = reviews.is_recommended.to_numpy(dtype=float)
    known = np.isfinite(labels)
    oof, nested = cross_fit(matrix, folds, labels)
    results = [metrics("text_recommendation", labels[known], oof[known], folds[known])]
    print("Text evaluation", results[0], flush=True)

    estimators = get_models()
    full = POLARITY + VOLUME
    experiments = {
        "logreg_inci_volume": ("logreg", VOLUME, True),
        "logreg_inci_sentiment": ("logreg", POLARITY, True),
        "logreg_no_inci": ("logreg", full, False),
        "logreg_no_category_roles": ("logreg", full, False),
        **{name + "_nlp": (name, full, True) for name in estimators},
    }
    y = products.target_binary.to_numpy(dtype=int)
    product_folds = products.fold.to_numpy()
    scores = {name: np.empty(len(y)) for name in experiments}
    for fold, predictions in nested.items():
        test = product_folds == fold
        data = products.join(summarize_text(reviews.product_id, predictions), on="product_id")
        for name, (algorithm, signals, roles) in experiments.items():
            X = data[BASE + signals]
            pipe = product_model(estimators[algorithm], signals, roles)
            if name == "logreg_no_inci":
                X = X.copy()
                X["tokens_list"] = [[] for _ in range(len(X))]
                X["ingredient_count"] = 0
                pipe.set_params(prep__inci="drop")
            pipe.fit(X.loc[~test], y[~test])
            scores[name][test] = score_vector(pipe, X.loc[test])
    for name, values in scores.items():
        results.append(metrics(name, y, values, product_folds))
    report = pd.DataFrame(results)
    report.insert(0, "unit", ["review"] + ["product"] * len(experiments))
    print(report.to_string(index=False))
    report.to_csv(REPORT, index=False)

    # Training products receive cross-fitted polarity. New products use the final text model.
    data = products.join(summarize_text(reviews.product_id, oof), on="product_id")
    schema = BASE + full
    pipe = product_model(estimators["logreg"], full).fit(data[schema], y)
    bundle = {
        "model_version": "v6", "model_name": "logreg_nlp",
        "feature_schema": schema, "label_names": LABELS, "pipeline": pipe,
        "sentiment": fit_sentiment(matrix[known], labels[known]),
        "supported_categories": sorted(products.functional_category.unique()),
    }
    MODEL.parent.mkdir(exist_ok=True, parents=True)
    joblib.dump(bundle, MODEL)
    restored = joblib.load(MODEL)
    np.testing.assert_array_equal(pipe.predict(data[schema]), restored["pipeline"].predict(data[schema]))


if __name__ == "__main__":
    products, reviews = load_inputs()
    train(products, reviews, vectorize(reviews.review_text))
