import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from matplotlib.colors import LinearSegmentedColormap
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC
from xgboost import XGBClassifier

SEED = 42
LABELS = ["Worth it", "Mixed", "Overhyped"]
LABEL_TO_IDX = {lbl: i for i, lbl in enumerate(LABELS)}
IDX_TO_LABEL = {i: lbl for i, lbl in enumerate(LABELS)}

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "labeled" / "products_labeled.csv"
FOLDS_PATH = ROOT / "data" / "interim" / "cv_folds.csv"
OOF_PATH = ROOT / "data" / "interim" / "oof_predictions.csv"
FIG_PATH = ROOT / "reports" / "figures" / "confusion_matrix.png"


def split_inci(text):
    """Treat each normalized INCI name as one exact token."""
    return [t for t in str(text).split(" || ") if t]


def build_pipeline(model, use_ingredients=True, use_category=False, *, use_size=False):
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    numeric = ["price_usd"]
    if use_size:
        numeric.extend(["size_oz", "usd_per_listed_oz"])
    transformers = [("price", num_pipe, numeric)]

    if use_category:
        cat_pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("ohe", OneHotEncoder(handle_unknown="ignore")),
        ])
        transformers.append(("cat", cat_pipe, ["tertiary_category"]))

    if use_ingredients:
        vec = TfidfVectorizer(
            tokenizer=split_inci,
            token_pattern=None,
            lowercase=False,
        )
        transformers.append(("inci", vec, "tokens_text"))

    return Pipeline([
        ("prep", ColumnTransformer(transformers)),
        ("model", model),
    ])


def per_class_metrics(y_true, y_pred):
    """One class vs the other two, using each held-out product exactly once."""
    if not len(y_true) or len(y_true) != len(y_pred):
        raise ValueError("Expected equal, nonempty sets of labels and predictions")
    if not set(y_true).union(y_pred).issubset(LABELS):
        raise ValueError("Missing or unknown verdict")

    cm = confusion_matrix(y_true, y_pred, labels=LABELS)
    rows = []
    for i, label in enumerate(LABELS):
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum()) - tp
        fn = int(cm[i, :].sum()) - tp
        tn = len(y_true) - tp - fp - fn
        # Use the same zero-denominator convention as classification_report.
        rows.append({
            "class": label, "support": tp + fn, "predicted": tp + fp,
            "TP": tp, "FP": fp, "FN": fn, "TN": tn,
            "precision": tp / max(tp + fp, 1),
            "recall": tp / max(tp + fn, 1),
            "specificity": tn / max(tn + fp, 1),
            "F1": 2 * tp / max(2 * tp + fp + fn, 1),
            "false_positive_rate": fp / max(fp + tn, 1),
            "false_negative_rate": fn / max(fn + tp, 1),
        })
    return pd.DataFrame(rows)


def validate_folds(df, folds):
    """Reject missing products, outdated targets or a broken group assignment."""
    if df.product_id.duplicated().any() or df.product_id.isna().any():
        raise ValueError("Expected one eligible row per ID")
    if folds.product_id.duplicated().any() or set(folds.product_id) != set(df.product_id):
        raise ValueError("Saved folds must cover every eligible product exactly once")
    if folds[["group_id", "fold"]].isna().any().any() or not folds.seed.eq(SEED).all():
        raise ValueError("Invalid fold metadata")
    expected = df.set_index("product_id")["verdict"]
    if not folds.product_id.map(expected).eq(folds.verdict).all():
        raise ValueError("Saved folds have stale labels")
    if folds.groupby("group_id").fold.nunique().max() != 1:
        raise ValueError("One group crosses a fold boundary")
    if set(folds.fold) != set(range(5)) or not folds.n_splits.eq(5).all():
        raise ValueError("Expected the five historical folds")
    for fold in sorted(folds.fold.unique()):
        valid = folds.fold == fold
        for mask in [valid, ~valid]:
            if set(folds.loc[mask, "verdict"]) != set(LABELS):
                raise ValueError(f"Missing class in fold {fold}")


def load_with_folds():
    df = pd.read_csv(DATA_PATH, dtype={"product_id": str})
    folds = pd.read_csv(FOLDS_PATH, dtype={"product_id": str})
    df = df[df.label_status == "eligible"]
    validate_folds(df, folds)
    merged = df.merge(
        folds[["product_id", "group_id", "fold", "seed"]],
        on="product_id",
        how="inner",
        validate="one_to_one",
    )
    merged["tokens_text"] = merged["ingredient_tokens"].apply(
        lambda s: " || ".join(t.strip().lower() for t in json.loads(s))
    )
    if merged.groupby("tokens_text").fold.nunique().max() != 1:
        raise ValueError("Identical formulas cross a fold boundary")
    use_category = merged["tertiary_category"].nunique(dropna=True) > 1
    return merged, use_category


def get_models():
    return {
        "majority_dummy": (DummyClassifier(strategy="most_frequent"), False),
        "logreg_price_only": (LogisticRegression(max_iter=1000, random_state=SEED), False),
        "svm_price_only": (LinearSVC(random_state=SEED, max_iter=5000), False),
        "xgb_price_only": (
            XGBClassifier(
                n_estimators=100,
                max_depth=3,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                eval_metric="mlogloss",
                random_state=SEED,
                n_jobs=1,
            ),
            False,
        ),
        "lgbm_price_only": (
            LGBMClassifier(
                n_estimators=100,
                max_depth=3,
                learning_rate=0.05,
                num_leaves=7,
                min_child_samples=10,
                random_state=SEED,
                n_jobs=1,
                verbose=-1,
            ),
            False,
        ),
        "logreg_with_inci": (LogisticRegression(max_iter=1000, random_state=SEED), True),
        "svm_with_inci": (LinearSVC(random_state=SEED, max_iter=5000), True),
        "xgb_with_inci": (
            XGBClassifier(
                n_estimators=100,
                max_depth=3,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                eval_metric="mlogloss",
                random_state=SEED,
                n_jobs=1,
            ),
            True,
        ),
        "lgbm_with_inci": (
            LGBMClassifier(
                n_estimators=100,
                max_depth=3,
                learning_rate=0.05,
                num_leaves=7,
                min_child_samples=10,
                random_state=SEED,
                n_jobs=1,
                verbose=-1,
            ),
            True,
        ),
    }


def main():
    df, use_category = load_with_folds()
    feature_cols = ["tokens_text", "price_usd"] + (["tertiary_category"] if use_category else [])
    X = df[feature_cols].copy()
    y = df["verdict"]
    folds = df["fold"].values

    models = get_models()
    oof = df[["product_id", "group_id", "fold", "verdict", "price_usd", "hype_gap", "product_name"]].copy()
    summary = []
    details = []

    for name, (estimator, use_inci) in models.items():
        preds = pd.Series(index=df.index, dtype=object)
        fold_f1s = []
        is_xgb = name.startswith("xgb_")

        for f in sorted(np.unique(folds)):
            tr = folds != f
            va = folds == f
            pipe = build_pipeline(clone(estimator), use_ingredients=use_inci, use_category=use_category)

            y_tr = y.loc[tr].map(LABEL_TO_IDX) if is_xgb else y.loc[tr]
            pipe.fit(X.loc[tr], y_tr)
            p = pipe.predict(X.loc[va])
            if is_xgb:
                p = [IDX_TO_LABEL[int(i)] for i in p]

            preds.loc[va] = p
            fold_f1s.append(f1_score(y.loc[va], p, labels=LABELS, average="macro", zero_division=0))

        oof[f"pred_{name}"] = preds
        details.append(per_class_metrics(y, preds).assign(model=name))
        oof_f1 = f1_score(y, preds, labels=LABELS, average="macro", zero_division=0)
        oof_acc = accuracy_score(y, preds)
        oof_prec = precision_score(y, preds, labels=LABELS, average="macro", zero_division=0)
        oof_rec = recall_score(y, preds, labels=LABELS, average="macro", zero_division=0)
        summary.append({
            "model": name,
            "uses_ingredients": use_inci,
            "mean_macro_f1": round(float(np.mean(fold_f1s)), 4),
            "std_macro_f1": round(float(np.std(fold_f1s)), 4),
            "oof_macro_f1": round(float(oof_f1), 4),
            "accuracy": round(float(oof_acc), 4),
            "macro_precision": round(float(oof_prec), 4),
            "macro_recall": round(float(oof_rec), 4),
        })

    OOF_PATH.parent.mkdir(parents=True, exist_ok=True)
    oof.to_csv(OOF_PATH, index=False)

    summary_df = pd.DataFrame(summary).sort_values("mean_macro_f1", ascending=False)
    detail_df = pd.concat(details, ignore_index=True)
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    detail_df.to_csv(FIG_PATH.parent.parent / "per_class_metrics.csv", index=False)
    print("=== D3: Model Comparison (same 5 grouped folds) ===")
    print(summary_df.to_string(index=False))

    # Print effect of ingredient features
    for algo in ("logreg", "svm", "xgb", "lgbm"):
        with_i = summary_df.loc[summary_df["model"] == f"{algo}_with_inci", "mean_macro_f1"].iloc[0]
        no_i = summary_df.loc[summary_df["model"] == f"{algo}_price_only", "mean_macro_f1"].iloc[0]
        print(f"Delta macro F1 from ingredients ({algo}): {with_i - no_i:+.4f}")

    # D4: Classification report & confusion matrix for best model
    best_name = summary_df.iloc[0]["model"]
    best_col = f"pred_{best_name}"
    print(f"\n=== D4: Classification Report ({best_name}) ===")
    print(classification_report(y, oof[best_col], labels=LABELS, zero_division=0))

    print(detail_df.loc[detail_df.model == best_name].round(4).to_string(index=False))
    cm = confusion_matrix(y, oof[best_col], labels=LABELS)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    palette = LinearSegmentedColormap.from_list("lavender", ["#F8F6FF", "#B39BEB"])
    matrix = ConfusionMatrixDisplay(cm, display_labels=LABELS)
    matrix.plot(cmap=palette, ax=ax, colorbar=False, values_format="d",
                im_kw={"vmin": 0, "vmax": cm.max()})
    for i, j in np.ndindex(cm.shape):
        if i == j:
            ax.add_patch(plt.Rectangle((j - .5, i - .5), 1, 1, color="#B9E6C7"))
        matrix.text_[i, j].set(color="#322647", fontsize=14, fontweight="bold")
    ax.set_xlabel("Predicted verdict")
    ax.set_ylabel("Rule verdict")
    ax.set_title(f"Held-Out Confusion Matrix: {best_name} (n={len(df)})")
    plt.tight_layout()
    fig.savefig(FIG_PATH, dpi=150)
    plt.close(fig)

    # Borderline error inspection (|hype_gap| near 20)
    errors = oof[oof["verdict"] != oof[best_col]].copy()
    errors["dist_to_cutoff"] = (errors["hype_gap"].abs() - 20).abs()
    print(f"\nTotal errors: {len(errors)} / {len(oof)}")
    print("\n5 borderline mistakes closest to ±20 Hype Gap:")
    print(
        errors.sort_values("dist_to_cutoff")[["product_id", "product_name", "price_usd", "hype_gap", "verdict", best_col]]
        .head(5)
        .to_string(index=False)
    )
    print(f"\nSaved: {OOF_PATH.relative_to(ROOT)}")
    print(f"Saved: {FIG_PATH.relative_to(ROOT)}")
    return summary_df, detail_df


if __name__ == "__main__":
    main()
