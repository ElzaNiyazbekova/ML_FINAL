"""Optional Day 9 checks. Leave the original folds, predictions and fitted model intact."""
from io import BytesIO

import joblib
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from .evaluate import LABELS, SEED, OOF_PATH, build_pipeline, load_with_folds


def brand_groups(df):
    """Keep whole brands together, including transitive links via existing groups."""
    brands = df["brand_name"].str.strip().str.casefold()
    if brands.isna().any() or brands.eq("").any():
        raise ValueError("Missing brand in the brand holdout")
    parent = {b: b for b in brands}

    def root(b):
        while parent[b] != b:
            b = parent[b]
        return b

    for _, linked in brands.groupby(df["group_id"]):
        for b in linked:
            parent[root(b)] = root(linked.iloc[0])
    return brands.map(root)


def run_checks():
    df, use_category = load_with_folds()
    if use_category:
        raise ValueError("This diagnostic is for the moisturizer pilot")
    X = df[["price_usd", "tokens_text"]]
    y = df["verdict"]
    original = pd.read_csv(OOF_PATH).set_index("product_id").loc[df.product_id]
    if not original.fold.reset_index(drop=True).equals(df.fold):
        raise ValueError("Rerun evaluation with the current folds")

    groups = brand_groups(df)
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    brand_fold = pd.Series(-1, index=df.index)
    for fold, (train, test) in enumerate(splitter.split(X, y, groups)):
        assert set(groups.iloc[train]).isdisjoint(groups.iloc[test])
        brand_fold.iloc[test] = fold
    assert (brand_fold >= 0).all()
    assert brand_fold.groupby(df.group_id).nunique().max() == 1
    print("Brand holdout:", groups.nunique(), "linked groups")

    checks = df[["product_id", "fold", "verdict"]].copy()
    checks["brand_fold"] = brand_fold
    rows = []
    for name in ["svm", "svm_balanced", "logreg_balanced", "svm_nested", "svm_brand_holdout"]:
        folds = brand_fold if name == "svm_brand_holdout" else df.fold
        predictions = pd.Series(index=df.index, dtype=object)
        for fold in sorted(folds.unique()):
            train = folds != fold
            test = folds == fold
            assert set(y[train]) == set(y[test]) == set(LABELS)
            weight = "balanced" if name.endswith("_balanced") else None
            model = (LogisticRegression(max_iter=1000, random_state=SEED, class_weight=weight)
                     if name.startswith("logreg") else
                     LinearSVC(max_iter=5000, random_state=SEED, class_weight=weight))
            pipeline = build_pipeline(model)
            if name == "svm_nested":
                # Vocabulary, imputation and scaling are refitted on each inner train set.
                inner = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
                search = GridSearchCV(
                    pipeline, {"model__C": [0.1, 1, 10], "model__class_weight": [None, "balanced"],
                               "prep__inci__min_df": [1, 3]},
                    cv=inner, scoring="f1_macro", error_score="raise",
                )
                search.fit(X[train], y[train], groups=df.loc[train, "group_id"])
                pipeline = search.best_estimator_
            else:
                pipeline.fit(X[train], y[train])
            pred = pipeline.predict(X[test])
            if name == "svm":
                # Test serialization on products this fitted pipeline has never seen.
                buffer = BytesIO()
                joblib.dump(pipeline, buffer)
                buffer.seek(0)
                assert (joblib.load(buffer).predict(X[test]) == pred).all()
            predictions.loc[test] = pred
            rows.append({"experiment": name, "fold": fold,
                         "macro_f1": f1_score(y[test], pred, labels=LABELS, average="macro")})
        assert predictions.notna().all()
        checks[name] = predictions
    assert (checks.svm.to_numpy() == original.pred_svm_with_inci.to_numpy()).all()
    checks.to_csv(OOF_PATH.with_name("model_diagnostics.csv"), index=False)
    scores = pd.DataFrame(rows).pivot(index="experiment", columns="fold", values="macro_f1")
    scores["mean"] = scores.mean(axis=1)
    scores["std"] = scores.iloc[:, :5].std(axis=1, ddof=0)
    return scores


if __name__ == "__main__":
    print(run_checks().round(4).to_string())
