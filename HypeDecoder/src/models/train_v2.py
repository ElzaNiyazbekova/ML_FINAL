"""HypeDecoder v2.0 multi-category ML training, evaluation, and charts.

Compares Dummy, Logistic Regression, LinearSVC, Random Forest, XGBoost, and
LightGBM (with and without INCI tokens) on BOTH 3-class and binary targets
using 5-fold StratifiedGroupKFold with Union-Find product grouping.

Preserves all v1.1 files untouched. Saves versioned v2.0 artifacts, models,
and pastel lavender/green visualizations in reports/figures/v2/.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC
from xgboost import XGBClassifier

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.preprocessing.model_inputs import FEATURES, add_features, split_inci

SEED = 42
N_FOLDS = 5
LABELS_3 = ["Worth it", "Mixed", "Overhyped"]
LABEL_TO_IDX = {lbl: i for i, lbl in enumerate(LABELS_3)}
IDX_TO_LABEL = {i: lbl for i, lbl in enumerate(LABELS_3)}

# Consistent pastel lavender & pastel green palette
LAVENDER = "#DCD0FF"
LAVENDER_DARK = "#8E7CC3"
GREEN = "#B8E6C1"
GREEN_DARK = "#5E9E6E"
ROSE = "#F0B2E0"
GRAY = "#D3D3D3"

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "labeled" / "products_labeled_v2.csv"
V1_OOF_PATH = ROOT / "data" / "interim" / "oof_predictions.csv"
FOLDS_OUT = ROOT / "data" / "interim" / "cv_folds_v2.csv"
OOF_MC_OUT = ROOT / "data" / "interim" / "oof_predictions_v2_multiclass.csv"
OOF_BIN_OUT = ROOT / "data" / "interim" / "oof_predictions_v2_binary.csv"
FIG_DIR = ROOT / "reports" / "figures" / "v2"
MODELS_DIR = ROOT / "models"
REPORT_OUT = ROOT / "reports" / "model_evaluation_v2.md"

_VARIANT_WORDS = re.compile(
    r"\b(mini|travel|value|jumbo|refill|size|edition|set|duo|trio|limited)\b"
)


def clean_name(s: str) -> str:
    s = _VARIANT_WORDS.sub("", str(s).lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def build_groups(df: pd.DataFrame) -> pd.Series:
    formula_key = df["tokens_list"].apply(tuple)
    name_key = (
        df["brand_name"].fillna("").str.lower().str.strip()
        + " | "
        + df["product_name"].apply(clean_name)
    )
    parent = list(range(len(df)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for keys in (formula_key, name_key):
        for _, idxs in df.groupby(keys).groups.items():
            idxs = list(idxs)
            for j in idxs[1:]:
                parent[find(j)] = find(idxs[0])

    roots = [find(i) for i in range(len(df))]
    uniq = {r: f"G{k:04d}" for k, r in enumerate(sorted(set(roots)))}
    return pd.Series([uniq[r] for r in roots], index=df.index, name="group_id")


def make_pipeline(estimator, use_ingredients: bool = True, use_category: bool = True) -> Pipeline:
    num_cols = ["price_usd", "ingredient_count", "size_ml", "price_per_ml"]
    transformers = [
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols)
    ]
    if use_category:
        transformers.append(
            ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore"))]), ["functional_category"])
        )
    if use_ingredients:
        transformers.append(
            ("inci", TfidfVectorizer(tokenizer=split_inci, token_pattern=None, lowercase=False, min_df=2, sublinear_tf=True), "tokens_text")
        )
    return Pipeline([("prep", ColumnTransformer(transformers)), ("model", estimator)])


def get_model_specs(task: str) -> dict[str, tuple[object, bool]]:
    cw = "balanced" if task == "binary" else None
    return {
        "majority_dummy": (DummyClassifier(strategy="most_frequent"), False),
        "logreg_no_inci": (LogisticRegression(max_iter=1000, class_weight=cw, random_state=SEED), False),
        "svm_no_inci": (LinearSVC(max_iter=5000, class_weight=cw, random_state=SEED), False),
        "rf_no_inci": (RandomForestClassifier(n_estimators=200, max_depth=8, min_samples_leaf=5, class_weight=cw, random_state=SEED, n_jobs=1), False),
        "xgb_no_inci": (XGBClassifier(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, eval_metric="logloss" if task == "binary" else "mlogloss", random_state=SEED, n_jobs=1), False),
        "lgbm_no_inci": (LGBMClassifier(n_estimators=150, max_depth=3, num_leaves=7, learning_rate=0.05, min_child_samples=15, class_weight=cw, random_state=SEED, n_jobs=1, verbose=-1), False),
        "logreg_with_inci": (LogisticRegression(max_iter=1000, class_weight=cw, random_state=SEED), True),
        "svm_with_inci": (LinearSVC(max_iter=5000, class_weight=cw, random_state=SEED), True),
        "rf_with_inci": (RandomForestClassifier(n_estimators=200, max_depth=12, min_samples_leaf=3, class_weight=cw, random_state=SEED, n_jobs=1), True),
        "xgb_with_inci": (XGBClassifier(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, eval_metric="logloss" if task == "binary" else "mlogloss", random_state=SEED, n_jobs=1), True),
        "lgbm_with_inci": (LGBMClassifier(n_estimators=150, max_depth=3, num_leaves=7, learning_rate=0.05, min_child_samples=15, class_weight=cw, random_state=SEED, n_jobs=1, verbose=-1), True),
    }


def run_cv_task(df: pd.DataFrame, task: str, feature_cols: list[str], use_category: bool = True):
    y = df["verdict"].copy() if task == "multiclass" else df["target_binary"].astype(int).copy()
    folds = df["fold"].values
    specs = get_model_specs(task)

    oof = df[["product_id", "group_id", "fold", "functional_category", "price_usd", "hype_gap", "verdict", "target_binary"]].copy()
    scores_dict = {}
    summary = []

    for name, (est, use_inci) in specs.items():
        preds = pd.Series(index=df.index, dtype=object if task == "multiclass" else float)
        proba = np.full(len(df), np.nan)
        fold_f1s = []
        is_xgb_mc = task == "multiclass" and name.startswith("xgb_")

        for f in range(N_FOLDS):
            tr, va = folds != f, folds == f
            pipe = make_pipeline(est, use_ingredients=use_inci, use_category=use_category)
            y_tr = y.loc[tr].map(LABEL_TO_IDX) if is_xgb_mc else y.loc[tr]
            pipe.fit(df.loc[tr, feature_cols], y_tr)

            p = pipe.predict(df.loc[va, feature_cols])
            if is_xgb_mc:
                p = [IDX_TO_LABEL[int(i)] for i in p]
            preds.loc[va] = p

            if task == "multiclass":
                fold_f1s.append(f1_score(y.loc[va], p, labels=LABELS_3, average="macro", zero_division=0))
            else:
                fold_f1s.append(f1_score(y.loc[va], p, average="macro", zero_division=0))
                if hasattr(pipe.named_steps["model"], "predict_proba"):
                    proba[va] = pipe.predict_proba(df.loc[va, feature_cols])[:, 1]
                elif hasattr(pipe.named_steps["model"], "decision_function"):
                    proba[va] = pipe.decision_function(df.loc[va, feature_cols])

        oof[f"pred_{name}"] = preds
        if task == "binary":
            preds_eval = preds.astype(int)
            oof[f"score_{name}"] = proba
            scores_dict[name] = proba
            roc_auc = roc_auc_score(y, proba) if len(np.unique(proba[~np.isnan(proba)])) > 1 else 0.5
            pr_auc = average_precision_score(y, proba) if len(np.unique(proba[~np.isnan(proba)])) > 1 else float(y.mean())
            tn, fp, fn, tp = confusion_matrix(y, preds_eval, labels=[0, 1]).ravel()
            spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
            summary.append({
                "model": name,
                "uses_inci": use_inci,
                "mean_macro_f1": round(float(np.mean(fold_f1s)), 4),
                "std_macro_f1": round(float(np.std(fold_f1s)), 4),
                "accuracy": round(float(accuracy_score(y, preds_eval)), 4),
                "balanced_acc": round(float(balanced_accuracy_score(y, preds_eval)), 4),
                "precision": round(float(precision_score(y, preds_eval, zero_division=0)), 4),
                "recall": round(float(recall_score(y, preds_eval, zero_division=0)), 4),
                "f1_pos": round(float(f1_score(y, preds_eval, zero_division=0)), 4),
                "weighted_f1": round(float(f1_score(y, preds_eval, average="weighted", zero_division=0)), 4),
                "roc_auc": round(float(roc_auc), 4),
                "pr_auc": round(float(pr_auc), 4),
                "tp": int(tp), "tn": int(tn), "fp": int(fp), "fn": int(fn),
                "specificity": round(float(spec), 4),
                "fpr": round(float(1 - spec), 4),
                "fnr": round(float(fn / (fn + tp) if (fn + tp) > 0 else 0.0), 4),
            })
        else:
            summary.append({
                "model": name,
                "uses_inci": use_inci,
                "mean_macro_f1": round(float(np.mean(fold_f1s)), 4),
                "std_macro_f1": round(float(np.std(fold_f1s)), 4),
                "oof_macro_f1": round(float(f1_score(y, preds, labels=LABELS_3, average="macro", zero_division=0)), 4),
                "weighted_f1": round(float(f1_score(y, preds, labels=LABELS_3, average="weighted", zero_division=0)), 4),
                "accuracy": round(float(accuracy_score(y, preds)), 4),
                "balanced_acc": round(float(balanced_accuracy_score(y, preds)), 4),
                "macro_precision": round(float(precision_score(y, preds, labels=LABELS_3, average="macro", zero_division=0)), 4),
                "macro_recall": round(float(recall_score(y, preds, labels=LABELS_3, average="macro", zero_division=0)), 4),
            })

    summary_df = pd.DataFrame(summary).sort_values("mean_macro_f1", ascending=False).reset_index(drop=True)
    return summary_df, oof, scores_dict


def make_charts(all_df: pd.DataFrame, elig: pd.DataFrame, mc_sum: pd.DataFrame, bin_sum: pd.DataFrame,
                mc_oof: pd.DataFrame, bin_oof: pd.DataFrame, best_mc: str, best_bin: str,
                best_mc_pipe: Pipeline, v1_moist_f1: float, v2_moist_f1: float):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 9.5})

    # 1. Product distribution by skincare category
    cat_counts = elig["functional_category"].value_counts().iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    ax.barh(cat_counts.index, cat_counts.values, color=LAVENDER, edgecolor=LAVENDER_DARK, linewidth=0.7)
    ax.set_title("1. Eligible v2.0 Products by Functional Category (n=1,472)", fontweight="bold")
    ax.set_xlabel("Eligible Products")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout(); fig.savefig(FIG_DIR / "01_category_distribution.png", dpi=150); plt.close(fig)

    # 2. Eligibility funnel from 4,092 products
    stages = [
        ("All catalog products", len(all_df)),
        ("Skincare department", int((all_df["primary_category"] == "Skincare").sum())),
        ("Supported v2.0 categories", int((all_df["functional_category"].notna() & (all_df["functional_category"] != "")).sum())),
        ("Valid parse & ≥10 reviews", int((all_df["eligibility_status"] == "eligible_for_ranking").sum())),
        ("Final labeled v2.0 (groups ≥20)", len(elig)),
    ]
    fig, ax = plt.subplots(figsize=(8.8, 4.4))
    labels_f, vals_f = [s[0] for s in stages][::-1], [s[1] for s in stages][::-1]
    bars = ax.barh(labels_f, vals_f, color=GREEN, edgecolor=GREEN_DARK, linewidth=0.7)
    for b, v in zip(bars, vals_f):
        ax.text(v + 55, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontweight="bold", fontsize=9)
    ax.set_xlim(0, 4700)
    ax.set_title("2. Eligibility Funnel (4,092 → 1,472 Products)", fontweight="bold")
    ax.set_xlabel("Number of Products")
    plt.tight_layout(); fig.savefig(FIG_DIR / "02_eligibility_funnel.png", dpi=150); plt.close(fig)

    # 3. Ingredient score distribution by category
    order = elig.groupby("functional_category")["ingredient_score"].median().sort_values().index
    data_box = [elig.loc[elig["functional_category"] == c, "ingredient_score"].values for c in order]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    bp = ax.boxplot(data_box, vert=False, patch_artist=True, tick_labels=order)
    for patch in bp["boxes"]:
        patch.set_facecolor(LAVENDER); patch.set_edgecolor(LAVENDER_DARK)
    ax.set_title("3. Ingredient Score Distribution by Category (0–100)", fontweight="bold")
    ax.set_xlabel("Ingredient Score")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout(); fig.savefig(FIG_DIR / "03_ingredient_score_by_category.png", dpi=150); plt.close(fig)

    # 4. Hype Gap distribution
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    ax.hist(elig["hype_gap"], bins=28, color=LAVENDER, edgecolor=LAVENDER_DARK, alpha=0.9)
    ax.axvline(-20, color=GREEN_DARK, linestyle="--", linewidth=1.8, label="Worth it cutoff (−20)")
    ax.axvline(20, color="#B05A9A", linestyle="--", linewidth=1.8, label="Overhyped cutoff (+20)")
    ax.set_title("4. Hype Gap Distribution (v2.0, n=1,472)", fontweight="bold")
    ax.set_xlabel("Hype Gap (Popularity Percentile − Score Percentile)")
    ax.set_ylabel("Products")
    ax.legend()
    plt.tight_layout(); fig.savefig(FIG_DIR / "04_hype_gap_distribution.png", dpi=150); plt.close(fig)

    # 5. Category-level verdict distribution
    ct = pd.crosstab(elig["functional_category"], elig["verdict"], normalize="index")[LABELS_3] * 100
    fig, ax = plt.subplots(figsize=(9.5, 5.5))
    ct.plot(kind="barh", stacked=True, color=[GREEN, LAVENDER, ROSE], edgecolor="white", ax=ax)
    ax.set_title("5. Verdict Share by Functional Category (%)", fontweight="bold")
    ax.set_xlabel("Share of Eligible Products (%)")
    ax.legend(title="Verdict", bbox_to_anchor=(1.02, 1), loc="upper left")
    plt.tight_layout(); fig.savefig(FIG_DIR / "05_category_verdicts.png", dpi=150); plt.close(fig)

    # 6. Class balance before training (3-class and binary)
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 4.0))
    vc3 = elig["verdict"].value_counts().reindex(LABELS_3)
    axes[0].bar(vc3.index, vc3.values, color=[GREEN, LAVENDER, ROSE], edgecolor="#666666", linewidth=0.6)
    axes[0].set_title("3-Class Target (v2.0)", fontweight="bold"); axes[0].set_ylabel("Products")
    vc2 = elig["target_binary"].value_counts().sort_index()
    axes[1].bar(["0: Worth it", "1: Mixed/Overhyped"], vc2.values, color=[GREEN, LAVENDER], edgecolor="#666666", linewidth=0.6)
    axes[1].set_title("Binary Target (v2.0)", fontweight="bold")
    fig.suptitle("6. Class Balance Before Training (n=1,472)", fontweight="bold")
    plt.tight_layout(); fig.savefig(FIG_DIR / "06_class_balance.png", dpi=150); plt.close(fig)

    # 7. Model comparison with CV std error bars (3-class & binary)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    for ax, sdf, title in [(axes[0], mc_sum, "3-Class Mean Macro F1 (±1 SD)"), (axes[1], bin_sum, "Binary Mean Macro F1 (±1 SD)")]:
        sub = sdf.iloc[::-1]
        colors = [GREEN if u else LAVENDER for u in sub["uses_inci"]]
        ax.barh(sub["model"], sub["mean_macro_f1"], xerr=sub["std_macro_f1"], color=colors, edgecolor="#666666", capsize=3, linewidth=0.6)
        ax.set_title(title, fontweight="bold"); ax.set_xlabel("Macro F1 (5-fold grouped CV)")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
    fig.suptitle("7. Model Comparison (Green = With INCI, Lavender = No INCI)", fontweight="bold")
    plt.tight_layout(); fig.savefig(FIG_DIR / "07_model_comparison.png", dpi=150); plt.close(fig)

    # 8. Confusion matrices (best 3-class and best binary)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4))
    cm3 = confusion_matrix(mc_oof["verdict"], mc_oof[f"pred_{best_mc}"], labels=LABELS_3)
    ConfusionMatrixDisplay(cm3, display_labels=LABELS_3).plot(cmap="Purples", ax=axes[0], colorbar=False)
    axes[0].set_title(f"3-Class: {best_mc}", fontweight="bold")
    cm2 = confusion_matrix(bin_oof["target_binary"].astype(int), bin_oof[f"pred_{best_bin}"].astype(int), labels=[0, 1])
    ConfusionMatrixDisplay(cm2, display_labels=["Worth it (0)", "Mixed/Over (1)"]).plot(cmap="Greens", ax=axes[1], colorbar=False)
    axes[1].set_title(f"Binary: {best_bin}", fontweight="bold")
    fig.suptitle("8. Held-Out Confusion Matrices (v2.0)", fontweight="bold")
    plt.tight_layout(); fig.savefig(FIG_DIR / "08_confusion_matrices.png", dpi=150); plt.close(fig)

    # 9. Feature importance (top 18 features from best fitted 3-class model)
    prep = best_mc_pipe.named_steps["prep"]
    mdl = best_mc_pipe.named_steps["model"]
    feat_names = prep.get_feature_names_out()
    if hasattr(mdl, "feature_importances_"):
        imp = mdl.feature_importances_
    elif hasattr(mdl, "coef_"):
        imp = np.abs(mdl.coef_).mean(axis=0)
    else:
        imp = np.zeros(len(feat_names))
    top_idx = np.argsort(imp)[-18:]
    fig, ax = plt.subplots(figsize=(9.5, 5.5))
    ax.barh([n.replace("inci__", "inci: ").replace("cat__", "cat: ").replace("num__", "") for n in feat_names[top_idx]],
            imp[top_idx], color=LAVENDER, edgecolor=LAVENDER_DARK, linewidth=0.6)
    ax.set_title(f"9. Top 18 Features ({best_mc}, 3-Class)", fontweight="bold")
    ax.set_xlabel("Importance / Mean |Coefficient|")
    plt.tight_layout(); fig.savefig(FIG_DIR / "09_feature_importance.png", dpi=150); plt.close(fig)

    # 10. Original v1.1 vs expanded v2.0 performance
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    comp_labels = ["v1.1 Moisturizers\n(n=322, SVM)", "v2.0 All Categories\n(n=1,472, Best)", "v2.0 on Moisturizers\nSubset (n=322)"]
    comp_vals = [v1_moist_f1, float(mc_sum.iloc[0]["oof_macro_f1"]), v2_moist_f1]
    bars = ax.bar(comp_labels, comp_vals, color=[LAVENDER, GREEN, ROSE], edgecolor="#666666", width=0.55)
    for b, v in zip(bars, comp_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.4f}", ha="center", fontweight="bold")
    ax.set_ylim(0, max(comp_vals) + 0.12)
    ax.set_ylabel("Held-Out OOF Macro F1 (3-Class)")
    ax.set_title("10. Original v1.1 vs. Expanded v2.0 Performance", fontweight="bold")
    plt.tight_layout(); fig.savefig(FIG_DIR / "10_v1_vs_v2_comparison.png", dpi=150); plt.close(fig)

    # 11. Binary ROC & Precision-Recall curves
    y_bin = bin_oof["target_binary"].astype(int).values
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for name, color in [(best_bin, GREEN_DARK), ("logreg_with_inci", LAVENDER_DARK), ("majority_dummy", "#999999")]:
        col = f"score_{name}"
        if col not in bin_oof.columns or bin_oof[col].isna().any():
            continue
        sc = bin_oof[col].values
        fpr_c, tpr_c, _ = roc_curve(y_bin, sc)
        auc_v = roc_auc_score(y_bin, sc)
        axes[0].plot(fpr_c, tpr_c, label=f"{name} (AUC={auc_v:.3f})", color=color, linewidth=1.8)
        prec_c, rec_c, _ = precision_recall_curve(y_bin, sc)
        ap_v = average_precision_score(y_bin, sc)
        axes[1].plot(rec_c, prec_c, label=f"{name} (AP={ap_v:.3f})", color=color, linewidth=1.8)
    axes[0].plot([0, 1], [0, 1], "k--", alpha=0.35)
    axes[0].set_title("Binary ROC Curve", fontweight="bold"); axes[0].set_xlabel("FPR"); axes[0].set_ylabel("TPR"); axes[0].legend(fontsize=8.5)
    axes[1].set_title("Binary Precision-Recall Curve", fontweight="bold"); axes[1].set_xlabel("Recall"); axes[1].set_ylabel("Precision"); axes[1].legend(fontsize=8.5)
    fig.suptitle("Binary Target Curves (0 = Worth it, 1 = Mixed or Overhyped)", fontweight="bold")
    plt.tight_layout(); fig.savefig(FIG_DIR / "11_binary_roc_pr_curves.png", dpi=150); plt.close(fig)


def class_summary(oof, model):
    """Report held-out class errors for the selected three-verdict classifier."""
    actual = oof["verdict"]
    predicted = oof["pred_" + model]
    report = classification_report(actual, predicted, labels=LABELS_3, zero_division=0, output_dict=True)
    scores = pd.DataFrame(report).T.loc[LABELS_3].round(4)
    scores["support"] = scores["support"].astype(int)
    errors = confusion_matrix(actual, predicted, labels=LABELS_3)
    np.fill_diagonal(errors, 0)
    i, j = np.unravel_index(errors.argmax(), errors.shape)
    return [
        "### Held-out results by verdict",
        "",
        scores.to_markdown(),
        "",
        f"The most frequent error was predicting {LABELS_3[j]} for a {LABELS_3[i]} product "
        f"({errors[i, j]} cases). The model called {errors[2, 0]} Overhyped products Worth it. "
        "This could lead a shopper to mistake a pre-review estimate for a recommendation.",
        "",
    ]


def main():
    all_df = pd.read_csv(DATA_PATH, dtype={"product_id": str})
    elig = all_df[all_df["label_status"] == "eligible"].copy().reset_index(drop=True)
    assert elig["target_binary"].isna().sum() == 0, "Missing binary target among eligible rows!"

    # Pre-review features ONLY
    elig["tokens_list"] = elig["ingredient_tokens"].apply(lambda s: [t.strip().lower() for t in json.loads(s)])
    elig = add_features(elig)
    feature_cols = FEATURES

    # Grouped stratified folds
    elig["group_id"] = build_groups(elig)
    sgkf = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    elig["fold"] = -1
    for fold, (tr, va) in enumerate(sgkf.split(elig[feature_cols], elig["verdict"], elig["group_id"])):
        assert set(elig.iloc[tr]["group_id"]).isdisjoint(set(elig.iloc[va]["group_id"]))
        elig.loc[va, "fold"] = fold
    assert (elig["fold"] >= 0).all()

    folds = elig[["product_id", "functional_category", "group_id", "verdict", "target_binary", "fold"]]
    if FOLDS_OUT.exists():
        pd.testing.assert_frame_equal(pd.read_csv(FOLDS_OUT), folds, check_dtype=False)
    else:
        folds.to_csv(FOLDS_OUT, index=False)
    print(f"Eligible v2.0 rows: {len(elig)} | Distinct groups: {elig['group_id'].nunique()} | Folds: {N_FOLDS}")

    # Run unified multi-category CV for 3-class and binary
    mc_sum, mc_oof, _ = run_cv_task(elig, "multiclass", feature_cols, use_category=True)
    bin_sum, bin_oof, _ = run_cv_task(elig, "binary", feature_cols, use_category=True)
    mc_oof.to_csv(OOF_MC_OUT, index=False)
    bin_oof.to_csv(OOF_BIN_OUT, index=False)

    best_mc = mc_sum.iloc[0]["model"]
    best_bin = bin_sum.iloc[0]["model"]

    print("\n=== 3-CLASS UNIFIED MODEL COMPARISON (v2.0, n=1,472) ===")
    print(mc_sum.to_string(index=False))
    print("\n=== BINARY UNIFIED MODEL COMPARISON (v2.0, n=1,472) ===")
    print(bin_sum.to_string(index=False))

    # Per-category performance of best 3-class & binary models
    per_cat_rows = []
    for cat, g in mc_oof.groupby("functional_category"):
        gb = bin_oof.loc[g.index]
        per_cat_rows.append({
            "functional_category": cat,
            "n": len(g),
            "mc_macro_f1": round(float(f1_score(g["verdict"], g[f"pred_{best_mc}"], labels=LABELS_3, average="macro", zero_division=0)), 4),
            "mc_acc": round(float(accuracy_score(g["verdict"], g[f"pred_{best_mc}"])), 4),
            "bin_macro_f1": round(float(f1_score(gb["target_binary"].astype(int), gb[f"pred_{best_bin}"].astype(int), average="macro", zero_division=0)), 4),
            "bin_acc": round(float(accuracy_score(gb["target_binary"].astype(int), gb[f"pred_{best_bin}"].astype(int))), 4),
        })
    per_cat_df = pd.DataFrame(per_cat_rows).sort_values("n", ascending=False)
    print("\n=== PER-CATEGORY HELD-OUT PERFORMANCE ===")
    print(per_cat_df.to_string(index=False))

    # Original v1.1 vs expanded v2.0 on moisturizers subset
    v1_oof = pd.read_csv(V1_OOF_PATH, dtype={"product_id": str})
    v1_moist_f1 = float(f1_score(v1_oof["verdict"], v1_oof["pred_svm_with_inci"], labels=LABELS_3, average="macro", zero_division=0))
    moist_mask = mc_oof["functional_category"] == "moisturizers"
    v2_moist_f1 = float(f1_score(mc_oof.loc[moist_mask, "verdict"], mc_oof.loc[moist_mask, f"pred_{best_mc}"], labels=LABELS_3, average="macro", zero_division=0))
    print(f"\nv1.1 Moisturizers (SVM) OOF macro F1: {v1_moist_f1:.4f}")
    print(f"v2.0 Unified ({best_mc}) on Moisturizers subset OOF macro F1: {v2_moist_f1:.4f}")

    # Refit best models on all eligible v2.0 data, serialize & verify reload
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    mc_est, mc_use_inci = get_model_specs("multiclass")[best_mc]
    best_mc_pipe = make_pipeline(mc_est, use_ingredients=mc_use_inci, use_category=True)
    y_mc_fit = elig["verdict"].map(LABEL_TO_IDX) if best_mc.startswith("xgb_") else elig["verdict"]
    best_mc_pipe.fit(elig[feature_cols], y_mc_fit)

    mc_artifact = {
        "pipeline": best_mc_pipe, "model_name": best_mc, "task": "multiclass",
        "snapshot_sha256": hashlib.sha256(DATA_PATH.read_bytes()).hexdigest(),
        "model_version": "v2.1", "supported_categories": sorted(elig.functional_category.unique()),
        "feature_schema": feature_cols, "label_order": LABELS_3, "seed": SEED,
        "rubric_version": "v2.0 (moisturizers v1.1 frozen)",
        "sklearn_version": sklearn.__version__, "pandas_version": pd.__version__,
        "python_version": sys.version.split()[0],
    }
    mc_path = MODELS_DIR / "classifier_v2_multiclass.joblib"
    joblib.dump(mc_artifact, mc_path)
    assert list(best_mc_pipe.predict(elig[feature_cols].head(5))) == list(joblib.load(mc_path)["pipeline"].predict(elig[feature_cols].head(5)))

    bin_est, bin_use_inci = get_model_specs("binary")[best_bin]
    best_bin_pipe = make_pipeline(bin_est, use_ingredients=bin_use_inci, use_category=True)
    best_bin_pipe.fit(elig[feature_cols], elig["target_binary"].astype(int))
    bin_artifact = {
        "pipeline": best_bin_pipe, "model_name": best_bin, "task": "binary",
        "snapshot_sha256": hashlib.sha256(DATA_PATH.read_bytes()).hexdigest(),
        "model_version": "v2.1", "supported_categories": sorted(elig.functional_category.unique()),
        "feature_schema": feature_cols, "label_order": [0, 1], "label_names": ["Worth it", "Mixed or Overhyped"],
        "seed": SEED, "rubric_version": "v2.0 (moisturizers v1.1 frozen)",
        "sklearn_version": sklearn.__version__, "pandas_version": pd.__version__,
        "python_version": sys.version.split()[0],
    }
    bin_path = MODELS_DIR / "classifier_v2_binary.joblib"
    joblib.dump(bin_artifact, bin_path)
    assert list(best_bin_pipe.predict(elig[feature_cols].head(5))) == list(joblib.load(bin_path)["pipeline"].predict(elig[feature_cols].head(5)))
    print(f"\nSaved & reload-verified:\n  {mc_path} ({best_mc})\n  {bin_path} ({best_bin})")

    # Generate all 11 charts
    make_charts(all_df, elig, mc_sum, bin_sum, mc_oof, bin_oof, best_mc, best_bin, best_mc_pipe, v1_moist_f1, v2_moist_f1)
    print(f"Saved 11 charts to {FIG_DIR}")

    # Write concise markdown report
    md = [
        "# Multi-category evaluation | v2.1 models, frozen v2.0 labels",
        "",
        "## Setup & Leakage Controls",
        f"- **Eligible labeled rows:** {len(elig)} across 12 functional skincare categories (up from 322 Moisturizers in `v1.1`, **+1,150 products**).",
        f"- **Validation split:** 5-fold `StratifiedGroupKFold` (`{elig['group_id'].nunique()}` distinct formula/family groups, `seed={SEED}`), saved in `data/interim/cv_folds_v2.csv`. Zero group overlap across folds.",
        f"- **Pre-review features (`X`):** `{', '.join(feature_cols)}`.",
        "- **Excluded:** customer ratings, review counts, `loves_count`, ingredient/rubric scores, `review_score`, `product_score`, percentiles, `hype_gap`, verdicts, IDs, and product/brand names.",
        "- **Fit discipline:** imputation, scaling, one-hot encoding, and INCI `TfidfVectorizer` vocabulary are fit inside each training fold only.",
        "",
        "## 3-Class Unified Model Comparison (`Worth it`, `Mixed`, `Overhyped`)",
        "",
        mc_sum.to_markdown(index=False),
        "",
        f"**Best 3-class model:** `{best_mc}` (mean macro F1 **{mc_sum.iloc[0]['mean_macro_f1']:.4f} ± {mc_sum.iloc[0]['std_macro_f1']:.4f}**, OOF **{mc_sum.iloc[0]['oof_macro_f1']:.4f}**).",
        "",
        *class_summary(mc_oof, best_mc),
        "## Binary Unified Model Comparison (`0 = Worth it`, `1 = Mixed or Overhyped`)",
        "",
        bin_sum.to_markdown(index=False),
        "",
        f"**Best binary model:** `{best_bin}` (mean macro F1 **{bin_sum.iloc[0]['mean_macro_f1']:.4f} ± {bin_sum.iloc[0]['std_macro_f1']:.4f}**, ROC-AUC **{bin_sum.iloc[0]['roc_auc']:.4f}**, PR-AUC **{bin_sum.iloc[0]['pr_auc']:.4f}**).",
        "",
        "## Per-Category Held-Out Performance",
        "",
        per_cat_df.to_markdown(index=False),
        "",
        "## Original `v1.1` vs. Expanded `v2.0`",
        f"- `v1.1` Moisturizers-only (`svm_with_inci`, n=322): OOF macro F1 **`{v1_moist_f1:.4f}`**",
        f"- `v2.0` Unified (`{best_mc}`, n=1,472 overall): OOF macro F1 **`{mc_sum.iloc[0]['oof_macro_f1']:.4f}`**",
        f"- `v2.0` Unified (`{best_mc}`) evaluated on the Moisturizers subset (n=322): OOF macro F1 **`{v2_moist_f1:.4f}`**",
        "",
        "## Saved Artifacts",
        f"- `models/classifier_v2_multiclass.joblib` (`{best_mc}`, reload verified)",
        f"- `models/classifier_v2_binary.joblib` (`{best_bin}`, reload verified)",
        "- Charts: `reports/figures/v2/01_*.png` through `11_*.png`",
        "",
        "## Limitations",
        "- Targets derive from category-specific rule-based rubrics (`v1.1` frozen for Moisturizers, `v2.0` for 11 added categories), so metrics measure **agreement with the rule** under a shared historical reference—not independent clinical or consumer-verified quality.",
        "- Because pre-review features omit customer ratings and `loves_count`, borderline products near `±20` `hype_gap` remain inherently hard to separate.",
        "- Smaller categories (`acne_treatments` n=28, `exfoliators` n=22) have noisier per-category scores.",
        "- Fresh Sephora benchmark remains reserved outside this experiment.",
    ]
    REPORT_OUT.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Saved report: {REPORT_OUT}")


if __name__ == "__main__":
    main()
