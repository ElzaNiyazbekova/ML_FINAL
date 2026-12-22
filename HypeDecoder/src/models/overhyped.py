"""Binary extension of Day 9. Mixed and Overhyped are Yes, Worth it is No."""
import json

import joblib
import sklearn
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import RandomizedSearchCV, StratifiedGroupKFold

from .evaluate import LABELS, ROOT, SEED, build_pipeline, get_models, load_with_folds

MODEL_PATH = ROOT / "models/overhyped_binary.joblib"
REPORTS = ROOT / "reports"
INTERIM = ROOT / "data/interim"

# Same search dimensions as the recommendation example, evaluated on grouped folds.
SEARCH = {
    "model__n_estimators": [100, 200],
    "model__max_depth": [3, 5, 7, 9],
    "model__learning_rate": [0.01, 0.1],
    "model__subsample": [0.8, 1.0],
    "model__colsample_bytree": [0.8, 1.0],
    "model__min_child_weight": [1, 3],
    "model__gamma": [0, 0.1],
    "model__scale_pos_weight": [0.5, 1],
}


def package_features(products):
    """Use the listed ounces only. Do not assume grams and mL are interchangeable."""
    X = products[["price_usd", "tokens_text"]].copy()
    sizes = products["size"].astype("string").str.lower()
    matches = sizes.str.findall(r"(?<![\d.-])(?:\d*\.\d+|\d+)\s*(?=oz\b)")
    oz = pd.to_numeric(matches.str[0], errors="coerce").astype(float)
    X["size_oz"] = oz.where(matches.str.len().eq(1) & oz.gt(0))
    X["usd_per_listed_oz"] = X.price_usd / X.size_oz
    return X


def binary_target(verdict):
    """Only map eligible, known rule labels. Missing evidence is never a No."""
    if not verdict.isin(LABELS).all():
        raise ValueError("Only eligible v1.1 verdicts can be used")
    return verdict.isin(["Mixed", "Overhyped"]).astype(int)


def binary_metrics(y, pred):
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "accuracy": accuracy_score(y, pred),
        "pooled_macro_f1": f1_score(y, pred, average="macro", zero_division=0),
        "precision_yes": precision_score(y, pred, zero_division=0),
        "recall_yes": recall_score(y, pred, zero_division=0),
        "f1_yes": f1_score(y, pred, zero_division=0),
        "f1_no": f1_score(y, pred, pos_label=0, zero_division=0),
        "specificity": recall_score(y, pred, pos_label=0, zero_division=0),
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
    }


def candidates():
    models = get_models()
    for name in ("majority_dummy", "svm_price_only", "logreg_with_inci",
                 "svm_with_inci", "lgbm_with_inci", "xgb_with_inci"):
        estimator, use_inci = models[name]
        if name.startswith("xgb"):
            estimator.set_params(eval_metric="logloss")
        yield name, build_pipeline(clone(estimator), use_ingredients=use_inci)
        if use_inci:
            yield name + "_size", build_pipeline(clone(estimator), use_size=True)
            if name.startswith(("logreg", "svm")):
                weighted = clone(estimator).set_params(class_weight="balanced")
                yield name + "_balanced", build_pipeline(weighted)
    yield "xgb_search_size", build_pipeline(clone(models["xgb_with_inci"][0]), use_size=True)


def fit_candidate(name, pipeline, X, y, groups):
    if name != "xgb_search_size":
        return clone(pipeline).fit(X, y), {}
    # Inner validation never sees the outer test products or their linked variants.
    inner = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
    search = RandomizedSearchCV(
        pipeline, SEARCH, n_iter=20, scoring="f1_macro", cv=inner,
        random_state=SEED, n_jobs=1, error_score="raise",
    )
    search.fit(X, y, groups=groups)
    return search.best_estimator_, search.best_params_


def run_experiment():
    df, use_category = load_with_folds()
    if use_category or set(df.tertiary_category) != {"Moisturizers"} or set(df.rubric_version) != {"v1.1"}:
        raise ValueError("Expected the historical v1.1 moisturizer pilot")
    X = package_features(df)
    y = binary_target(df.verdict)
    print("No / Yes:", y.value_counts().sort_index().tolist(), "| Sizes available:", X.size_oz.count())
    predictions = df[["product_id", "group_id", "fold", "verdict"]].copy()
    predictions["mixed_or_overhyped"] = y
    scores, settings = [], []
    models = dict(candidates())
    for name, pipeline in models.items():
        pred = pd.Series(-1, index=y.index)
        fold_scores = []
        for fold in sorted(df.fold.unique()):
            test = df.fold == fold
            train = ~test
            fitted, params = fit_candidate(name, pipeline, X[train], y[train], df.group_id[train])
            if params:
                settings.append({"fold": int(fold), "parameters": params})
            pred.loc[test] = fitted.predict(X[test])
            fold_scores.append(f1_score(y[test], pred[test], average="macro"))
        if not pred.isin([0, 1]).all():
            raise ValueError("Missing held-out predictions")
        predictions["pred_" + name] = pred
        scores.append({
            "model": name, "mean_macro_f1": np.mean(fold_scores), "fold_sd": np.std(fold_scores),
            **binary_metrics(y, pred),
            **{f"fold_{i}": f1 for i, f1 in enumerate(fold_scores)},
        })
        print(name, round(scores[-1]["mean_macro_f1"], 4), flush=True)

    summary = pd.DataFrame(scores).set_index("model").sort_values("mean_macro_f1", ascending=False)
    winner = summary.index[0]
    final, params = fit_candidate(winner, models[winner], X, y, df.group_id)
    artifact = {
        "pipeline": final, "model_name": winner, "feature_schema": list(X.columns),
        "category": "Moisturizers", "target": {0: ["Worth it"], 1: ["Mixed", "Overhyped"]},
        "rubric_version": "v1.1", "seed": SEED, "sklearn_version": sklearn.__version__,
        "selection_metric": "mean grouped macro F1", "search_parameters": params,
    }
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(artifact, MODEL_PATH)
    np.testing.assert_array_equal(joblib.load(MODEL_PATH)["pipeline"].predict(X), final.predict(X))
    predictions.to_csv(INTERIM / "overhyped_oof.csv", index=False)
    (INTERIM / "overhyped_search.json").write_text(json.dumps(settings, indent=2) + "\n")
    summary.to_csv(REPORTS / "overhyped_metrics.csv")
    return summary


def predict_overhyped(price_usd, ingredient_tokens, size=None, category="Moisturizers"):
    """Yes means Mixed or Overhyped. No means Worth it. Use only for moisturizers."""
    if category != "Moisturizers" or not np.isfinite(price_usd) or price_usd <= 0:
        raise ValueError("Expected a moisturizer with positive USD price")
    if not isinstance(ingredient_tokens, list) or not ingredient_tokens or not all(
        isinstance(t, str) and t.strip() for t in ingredient_tokens
    ):
        raise ValueError("Expected a nonempty list of parsed ingredients")
    product = pd.DataFrame([{"price_usd": price_usd, "size": size,
                             "tokens_text": " || ".join(t.strip().lower() for t in ingredient_tokens)}])
    model = joblib.load(MODEL_PATH)["pipeline"]
    return "Yes" if model.predict(package_features(product))[0] == 1 else "No"


if __name__ == "__main__":
    print(run_experiment().round(4).to_string())
