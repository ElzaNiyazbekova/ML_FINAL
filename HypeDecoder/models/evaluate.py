import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC

SEED = 42
LABELS = ["Worth it", "Mixed", "Overhyped"]

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "labeled" / "products_labeled.csv"
FOLDS_PATH = ROOT / "data" / "interim" / "cv_folds.csv"
OOF_PATH = ROOT / "data" / "interim" / "oof_predictions.csv"
FIG_PATH = ROOT / "reports" / "figures" / "confusion_matrix.png"


def split_inci(text):
    """Treat each normalized INCI name as one exact token."""
    return [t for t in str(text).split(" || ") if t]


def build_pipeline(model, use_ingredients=True, use_category=False):
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    transformers = [("price", num_pipe, ["price_usd"])]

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


def load_with_folds():
    df = pd.read_csv(DATA_PATH, dtype={"product_id": str})
    folds = pd.read_csv(FOLDS_PATH, dtype={"product_id": str})
    merged = df.merge(
        folds[["product_id", "group_id", "fold", "seed"]],
        on="product_id",
        how="inner",
        validate="one_to_one",
    )
    merged["tokens_text"] = merged["ingredient_tokens"].apply(
        lambda s: " || ".join(t.strip().lower() for t in json.loads(s))
    )
    use_category = merged["tertiary_category"].nunique(dropna=True) > 1
    return merged, use_category


def main():
    df, use_category = load_with_folds()
    feature_cols = ["tokens_text", "price_usd"] + (["tertiary_category"] if use_category else [])
    X = df[feature_cols].copy()
    y = df["verdict"]
    folds = df["fold"].values

    models = {
        "majority_dummy": (DummyClassifier(strategy="most_frequent"), False),
        "logreg_price_only": (LogisticRegression(max_iter=1000, random_state=SEED), False),
        "svm_price_only": (LinearSVC(random_state=SEED, max_iter=5000), False),
        "logreg_with_inci": (LogisticRegression(max_iter=1000, random_state=SEED), True),
        "svm_with_inci": (LinearSVC(random_state=SEED, max_iter=5000), True),
    }

    oof = df[["product_id", "group_id", "fold", "verdict", "price_usd", "hype_gap", "product_name"]].copy()
    summary = []

    for name, (estimator, use_inci) in models.items():
        preds = pd.Series(index=df.index, dtype=object)
        fold_f1s = []

        for f in sorted(np.unique(folds)):
            tr = folds != f
            va = folds == f
            pipe = build_pipeline(estimator, use_ingredients=use_inci, use_category=use_category)
            pipe.fit(X.loc[tr], y.loc[tr])
            p = pipe.predict(X.loc[va])
            preds.loc[va] = p
            fold_f1s.append(f1_score(y.loc[va], p, labels=LABELS, average="macro", zero_division=0))

        oof[f"pred_{name}"] = preds
        oof_f1 = f1_score(y, preds, labels=LABELS, average="macro", zero_division=0)
        summary.append({
            "model": name,
            "uses_ingredients": use_inci,
            "mean_macro_f1": round(float(np.mean(fold_f1s)), 4),
            "std_macro_f1": round(float(np.std(fold_f1s)), 4),
            "oof_macro_f1": round(float(oof_f1), 4),
            "params": str(estimator.get_params()),
        })

    OOF_PATH.parent.mkdir(parents=True, exist_ok=True)
    oof.to_csv(OOF_PATH, index=False)

    summary_df = pd.DataFrame(summary).sort_values("mean_macro_f1", ascending=False)
    print("=== D3: Model Comparison (same 5 grouped folds) ===")
    print(summary_df[["model", "uses_ingredients", "mean_macro_f1", "std_macro_f1", "oof_macro_f1"]].to_string(index=False))

    # Print effect of ingredient features
    for algo in ("logreg", "svm"):
        with_i = summary_df.loc[summary_df["model"] == f"{algo}_with_inci", "mean_macro_f1"].iloc[0]
        no_i = summary_df.loc[summary_df["model"] == f"{algo}_price_only", "mean_macro_f1"].iloc[0]
        print(f"Delta macro F1 from ingredients ({algo}): {with_i - no_i:+.4f}")

    # D4: Classification report & confusion matrix for best model
    best_name = summary_df.iloc[0]["model"]
    best_col = f"pred_{best_name}"
    print(f"\n=== D4: Classification Report ({best_name}) ===")
    print(classification_report(y, oof[best_col], labels=LABELS, zero_division=0))

    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    cm = confusion_matrix(y, oof[best_col], labels=LABELS)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ConfusionMatrixDisplay(cm, display_labels=LABELS).plot(cmap="Purples", ax=ax, colorbar=False)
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
    print(f"\nSaved: {OOF_PATH}")
    print(f"Saved: {FIG_PATH}")


if __name__ == "__main__":
    main()
