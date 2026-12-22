"""Historical comparison plots for the v3 evaluation."""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    roc_curve,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

FIG_DIR = Path(__file__).resolve().parents[2] / "reports/figures/v3"

# Pastel lavender & pastel green palette
LAVENDER = "#DCD0FF"
LAVENDER_DARK = "#8E7CC3"
GREEN = "#B8E6C1"
GREEN_DARK = "#5E9E6E"
ROSE = "#F0B2E0"


def make_charts(
    skin: pd.DataFrame,
    res_strict: pd.DataFrame,
    res_mod_bench: pd.DataFrame,
    res_exp_bench: pd.DataFrame,
    comp_df: pd.DataFrame,
    sep_oof: pd.DataFrame,
    uni_pipe: Pipeline,
    best_uni: str,
    uni_m: dict,
    hybrid_m: dict,
):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 9.5})

    # 1. Dataset coverage before and after recovery
    labels_c = [
        "v1.1\nMoisturizers",
        "Strict v2/v3\n(≥10 rev)",
        "Moderate v3\n(≥5 rev)",
        "Expanded v3\n(≥1 rev)",
    ]
    vals_c = [
        322,
        int(skin["target_strict"].notna().sum()),
        int(skin["target_moderate"].notna().sum()),
        int(skin["target_expanded"].notna().sum()),
    ]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    bars = ax.bar(
        labels_c, vals_c, color=[ROSE, LAVENDER, GREEN, GREEN_DARK], edgecolor="#666666", width=0.55
    )
    for b, v in zip(bars, vals_c):
        ax.text(b.get_x() + b.get_width() / 2, v + 30, f"{v:,}", ha="center", fontweight="bold")
    ax.set_ylim(0, max(vals_c) + 220)
    ax.set_ylabel("Eligible Labeled Products")
    ax.set_title("1. Skincare Coverage Before and After Recovery", fontweight="bold")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "01_coverage_recovery.png", dpi=150)
    plt.close(fig)

    # 2. Class distribution by category (binary expanded)
    el = skin[skin["target_expanded"].notna()]
    ct = pd.crosstab(el["functional_category"], el["target_expanded"].astype(int))
    ct.columns = ["0: Worth it", "1: Mixed/Overhyped"]
    ct = ct.sort_values("1: Mixed/Overhyped")
    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    ct.plot(kind="barh", stacked=True, color=[GREEN, LAVENDER], edgecolor="white", ax=ax)
    ax.set_title("2. Binary Class Distribution by Category (Expanded v3)", fontweight="bold")
    ax.set_xlabel("Products")
    ax.legend(loc="lower right")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "02_class_dist_by_category.png", dpi=150)
    plt.close(fig)

    # 3. Model performance comparison (strict unified)
    sub = res_strict.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    ax.barh(
        sub["model"],
        sub["cv_mean_f1"],
        xerr=sub["cv_std_f1"],
        color=LAVENDER,
        edgecolor=LAVENDER_DARK,
        capsize=3,
    )
    ax.set_xlabel("Macro F1 (5-fold grouped CV)")
    ax.set_title("3. Unified Model Comparison (Strict Benchmark, n=1,472)", fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "03_model_comparison.png", dpi=150)
    plt.close(fig)

    # 4. Unified vs Separate by category
    tr_cats = comp_df[comp_df["status"] == "trained"].sort_values("n")
    y_pos = np.arange(len(tr_cats))
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    ax.barh(
        y_pos - 0.18,
        tr_cats["uni_macro_f1"],
        height=0.35,
        color=LAVENDER,
        edgecolor=LAVENDER_DARK,
        label="Unified",
    )
    ax.barh(
        y_pos + 0.18,
        tr_cats["sep_macro_f1"],
        height=0.35,
        color=GREEN,
        edgecolor=GREEN_DARK,
        label="Separate (nested)",
    )
    ax.set_yticks(y_pos)
    ax.set_yticklabels(tr_cats["functional_category"])
    ax.set_xlabel("Macro F1 (same held-out IDs)")
    ax.set_title("4. Unified vs. Separate Model Performance by Category", fontweight="bold")
    ax.legend()
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "04_unified_vs_separate.png", dpi=150)
    plt.close(fig)

    # 5. Confusion matrices (Unified vs Hybrid on strict 1,472)
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.2))
    yt = sep_oof["target_strict"].astype(int)
    ConfusionMatrixDisplay(
        confusion_matrix(yt, sep_oof["pred_uni_best"].astype(int), labels=[0, 1]),
        display_labels=["Worth it (0)", "Mixed/Over (1)"],
    ).plot(cmap="Purples", ax=axes[0], colorbar=False)
    axes[0].set_title(f"Unified (nested, F1={uni_m['macro_f1']:.4f})", fontweight="bold")
    ConfusionMatrixDisplay(
        confusion_matrix(yt, sep_oof["pred_hybrid"].astype(int), labels=[0, 1]),
        display_labels=["Worth it (0)", "Mixed/Over (1)"],
    ).plot(cmap="Greens", ax=axes[1], colorbar=False)
    axes[1].set_title(f"Hybrid (F1={hybrid_m['macro_f1']:.4f})", fontweight="bold")
    fig.suptitle("5. Nested CV Confusion Matrices (Strict Benchmark, n=1,472)", fontweight="bold")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "05_confusion_matrices.png", dpi=150)
    plt.close(fig)

    # 6. ROC and Precision-Recall curves
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.5))
    for lbl, col_s, clr in [
        ("Unified", "score_uni_best", LAVENDER_DARK),
        ("Hybrid", "score_hybrid", GREEN_DARK),
    ]:
        sc = sep_oof[col_s].values
        fpr_c, tpr_c, _ = roc_curve(yt, sc)
        axes[0].plot(
            fpr_c, tpr_c, label=f"{lbl} (AUC={roc_auc_score(yt, sc):.3f})", color=clr, linewidth=2
        )
        pr_c, rc_c, _ = precision_recall_curve(yt, sc)
        axes[1].plot(
            rc_c, pr_c, label=f"{lbl} (AP={average_precision_score(yt, sc):.3f})", color=clr, linewidth=2
        )
    axes[0].plot([0, 1], [0, 1], "k--", alpha=0.35)
    axes[0].set_title("ROC Curve")
    axes[0].set_xlabel("FPR")
    axes[0].set_ylabel("TPR")
    axes[0].legend()
    axes[1].set_title("Precision-Recall Curve")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend()
    fig.suptitle("6. Binary ROC & PR Curves (Strict Benchmark)", fontweight="bold")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "06_roc_pr_curves.png", dpi=150)
    plt.close(fig)

    # 7. Review threshold vs dataset size and benchmark macro F1
    t_labels = ["Strict (≥10)", "Moderate (≥5)", "Expanded (≥1)"]
    t_sizes = [
        int(skin["target_strict"].notna().sum()),
        int(skin["target_moderate"].notna().sum()),
        int(skin["target_expanded"].notna().sum()),
    ]
    t_f1 = [
        t.set_index("model").loc["logreg", "macro_f1"]
        for t in (res_strict, res_mod_bench, res_exp_bench)
    ]
    fig, ax1 = plt.subplots(figsize=(8.2, 4.5))
    ax1.bar(
        t_labels, t_sizes, color=LAVENDER, edgecolor=LAVENDER_DARK, width=0.5, label="Training pool size"
    )
    ax1.set_ylabel("Eligible Products", color=LAVENDER_DARK)
    ax1.set_ylim(0, max(t_sizes) + 250)
    ax2 = ax1.twinx()
    ax2.plot(
        t_labels,
        t_f1,
        color=GREEN_DARK,
        marker="o",
        linewidth=2.2,
        markersize=8,
        label="Logistic regression on frozen 1,472",
    )
    ax2.set_ylabel("Logistic regression macro F1", color=GREEN_DARK)
    ax2.set_ylim(min(t_f1) - 0.05, max(t_f1) + 0.05)
    ax2.spines["top"].set_visible(False)
    plt.title("7. Review Threshold vs. Dataset Size and Benchmark Performance", fontweight="bold")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "07_threshold_tradeoff.png", dpi=150)
    plt.close(fig)

    # 8. Feature importance / coefficients (best unified)
    prep = uni_pipe.named_steps["prep"]
    mdl = uni_pipe.named_steps["model"]
    fn = prep.get_feature_names_out()
    imp = mdl.feature_importances_ if hasattr(mdl, "feature_importances_") else np.abs(mdl.coef_).ravel()
    top_i = np.argsort(imp)[-18:]
    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    ax.barh(
        [
            n.replace("inci__", "inci: ").replace("cat__", "cat: ").replace("num__", "")
            for n in fn[top_i]
        ],
        imp[top_i],
        color=GREEN,
        edgecolor=GREEN_DARK,
    )
    ax.set_title(f"8. Top 18 Features — Unified {best_uni} (Binary)", fontweight="bold")
    ax.set_xlabel("Importance / |Coefficient|")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "08_feature_importance.png", dpi=150)
    plt.close(fig)

    # 9. Category sample size vs model performance
    fig, ax = plt.subplots(figsize=(10.2, 5.4))
    ax.scatter(comp_df["n"], comp_df["uni_macro_f1"], color=LAVENDER_DARK, s=70, label="Unified")
    tr_only = comp_df[comp_df["status"] == "trained"]
    ax.scatter(
        tr_only["n"], tr_only["sep_macro_f1"], color=GREEN_DARK, s=70, marker="^", label="Separate"
    )
    for _, r in comp_df.iterrows():
        dx, dy = {
            "mists_essences": (10, 13),
            "face_oils": (6, 5),
            "toners": (6, -10),
            "exfoliators": (5, 6),
            "face_serums": (-74, -13),
        }.get(r["functional_category"], (4, 4))
        ax.annotate(
            r["functional_category"].replace("_", " ").title(),
            (r["n"], r["uni_macro_f1"]),
            fontsize=8,
            xytext=(dx, dy),
            textcoords="offset points",
        )
    ax.set_xlabel("Category Sample Size (n)")
    ax.set_ylabel("Macro F1")
    ax.set_title("9. Category Sample Size vs. Model Performance", fontweight="bold")
    ax.legend()
    ax.grid(linestyle="--", alpha=0.35)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "09_size_vs_performance.png", dpi=150)
    plt.close(fig)
