"""HypeDecoder v3: Expand skincare coverage (A/B/C thresholds) and compare
Unified vs. Separate vs. Hybrid binary ML models.

Preserves all v1.1 and v2.0 files untouched. Saves versioned v3 outputs:
- data/labeled/products_labeled_v3.csv
- data/interim/oof_predictions_v3_unified.csv
- data/interim/oof_predictions_v3_separate.csv
- models/v3/ (unified, separate, hybrid manifest)
- reports/figures/v3/ (9 pastel lavender/green charts)
- reports/model_comparison_v3.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from lightgbm import LGBMClassifier
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.svm import LinearSVC
from xgboost import XGBClassifier

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.labeling.coverage_v3 import build_v3_dataset, SCENARIOS, INTERIM
from src.models.charts_v3 import make_charts
from src.models.train_v2 import build_groups, make_pipeline
from src.preprocessing.model_inputs import FEATURES
from sklearn.metrics import precision_recall_fscore_support

SEED = 42
N_FOLDS = 5
MIN_CAT_ROWS = 60  # minimum eligible rows to train an independent category model


ROOT = Path(__file__).resolve().parents[2]
V2_FOLDS_PATH = ROOT / "data" / "interim" / "cv_folds_v2.csv"
OOF_UNI_OUT = ROOT / "data" / "interim" / "oof_predictions_v3_unified.csv"
OOF_SEP_OUT = ROOT / "data" / "interim" / "oof_predictions_v3_separate.csv"
MODELS_DIR = ROOT / "models" / "v3"
REPORT_OUT = ROOT / "reports" / "model_comparison_v3.md"


def get_models() -> dict[str, object]:
    return {
        "dummy": DummyClassifier(strategy="most_frequent"),
        "logreg": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED),
        "svm": LinearSVC(max_iter=5000, class_weight="balanced", random_state=SEED),
        "rf": RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=SEED,
            n_jobs=1,
        ),
        "xgb": XGBClassifier(
            n_estimators=150,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            eval_metric="logloss",
            random_state=SEED,
            n_jobs=1,
        ),
        "lgbm": LGBMClassifier(
            n_estimators=150,
            max_depth=3,
            num_leaves=7,
            learning_rate=0.05,
            min_child_samples=10,
            class_weight="balanced",
            random_state=SEED,
            n_jobs=1,
            verbose=-1,
        ),
    }


def compute_metrics(y_true, y_pred, y_score) -> dict:
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    tn, fp, fn, tp = confusion_matrix(yt, yp, labels=[0, 1]).ravel()
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    has_var = len(np.unique(y_score[~np.isnan(y_score)])) > 1
    return {
        "accuracy": round(float(accuracy_score(yt, yp)), 4),
        "balanced_acc": round(float(balanced_accuracy_score(yt, yp)), 4),
        "precision": round(float(precision_score(yt, yp, zero_division=0)), 4),
        "recall": round(float(recall_score(yt, yp, zero_division=0)), 4),
        "specificity": round(float(spec), 4),
        "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(yt, yp, average="weighted", zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(yt, y_score)), 4) if has_var else 0.5,
        "average_precision": round(float(average_precision_score(yt, y_score)), 4)
        if has_var
        else round(float(yt.mean()), 4),
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
    }


def assign_folds(skin):
    """Keep v2 folds. A transitive link to multiple old folds invalidates the split."""
    frozen = pd.read_csv(V2_FOLDS_PATH, dtype={"product_id": str}).set_index("product_id")
    df = skin[skin.target_expanded.notna()].copy().reset_index(drop=True)
    strict_ids = df.loc[df.target_strict.notna(), "product_id"]
    if set(strict_ids) != set(frozen.index) or not frozen.index.is_unique:
        raise ValueError("Frozen cohort mismatch")
    np.testing.assert_array_equal(df.target_strict.dropna(), frozen.loc[strict_ids, "target_binary"])
    df["fold"] = df.product_id.map(frozen.fold)
    links = build_groups(df)
    if df.groupby(links).fold.nunique().gt(1).any():
        raise ValueError("Linked products span multiple frozen folds")
    df["fold"] = df.groupby(links).fold.transform("first")
    old_ids = df.product_id.map(frozen.group_id)
    df["group_id"] = old_ids.groupby(links).transform("first").fillna("new_" + links)
    new = df[df.fold.isna()]
    if len(new):
        splitter = StratifiedGroupKFold(N_FOLDS, shuffle=True, random_state=SEED)
        for fold, (_, val) in enumerate(splitter.split(new, new.target_expanded, new.group_id)):
            df.loc[new.index[val], "fold"] = fold
    df["fold"] = df.fold.astype(int)
    if df.groupby("group_id").fold.nunique().max() != 1 or df.groupby(links).fold.nunique().max() != 1:
        raise ValueError("Group leakage")
    return df


def crossfit(data, target, separate=False, controls=False):
    """Fit each candidate on the other groups. Keep row indices for paired comparisons."""
    out = data[["product_id", "functional_category", "group_id", "fold", target]].copy()
    models = get_models()
    if controls:
        models["logreg_no_inci"] = LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=SEED
        )
        models["logreg_unweighted"] = LogisticRegression(max_iter=1000, random_state=SEED)
    for f in sorted(data.fold.unique()):
        train, valid = data[data.fold != f], data[data.fold == f]
        if train[target].nunique() != 2 or set(train.group_id) & set(valid.group_id):
            raise ValueError("Invalid training groups or missing class")
        y = train[target].astype(int)
        for name, est in models.items():
            pipe = make_pipeline(
                est, use_category=not separate, use_ingredients=name != "logreg_no_inci"
            )
            pipe.fit(train[FEATURES], y)
            X = valid[FEATURES]
            out.loc[valid.index, "pred_" + name] = pipe.predict(X)
            if controls and f == 0:
                # This partition is still unseen by the fitted candidate.
                import io

                buf = io.BytesIO()
                joblib.dump(pipe, buf)
                buf.seek(0)
                np.testing.assert_array_equal(
                    joblib.load(buf).predict(X), out.loc[valid.index, "pred_" + name]
                )
            scores = (
                pipe.predict_proba(X)[:, 1]
                if hasattr(pipe, "predict_proba")
                else pipe.decision_function(X)
            )
            out.loc[valid.index, "score_" + name] = scores
    if out.isna().any().any():
        raise ValueError("Incomplete out-of-fold results")
    return out


def macro(y, pred):
    return f1_score(y, pred, labels=[0, 1], average="macro", zero_division=0)


def summarize(out, name, target="target_strict"):
    y = out[target].astype(int)
    p = out["pred_" + name]
    m = compute_metrics(y, p, out["score_" + name].to_numpy())
    fold_scores = [macro(y.loc[g.index], p.loc[g.index]) for _, g in out.groupby("fold")]
    return dict(
        model=name,
        n=len(out),
        **m,
        cv_mean_f1=round(float(np.mean(fold_scores)), 4),
        cv_std_f1=round(float(np.std(fold_scores)), 4),
    )


def best_candidate(out):
    # Stable ties keep the first model in the predefined list.
    return max(get_models(), key=lambda name: macro(out.target_strict, out["pred_" + name]))


def calibrate(train_oof, valid_oof, name):
    """Map selected model scores to a common scale using inner predictions only."""
    col = "score_" + name
    mapping = LogisticRegression(random_state=SEED).fit(train_oof[[col]], train_oof.target_strict)
    return mapping.predict_proba(valid_oof[[col]])[:, 1]


def choose_routes(uni, local):
    """Only pass training predictions here. Never inspect the outer test labels."""
    best = best_candidate(uni)
    routes = {}
    for cat, g in local.groupby("functional_category"):
        name = best_candidate(g)
        sep_f1 = macro(g.target_strict, g["pred_" + name])
        uni_f1 = macro(g.target_strict, uni.loc[g.index, "pred_" + best])
        routes[cat] = {
            "best_sep_model": name,
            "winner": "separate" if sep_f1 > uni_f1 else "unified",
            "sep_f1": float(sep_f1),
            "uni_f1": float(uni_f1),
        }
    return best, routes


def local_predictions(frame, categories):
    return pd.concat(
        [
            crossfit(g, "target_strict", separate=True)
            for cat, g in frame.groupby("functional_category")
            if cat in categories
        ]
    )


def nested_comparison(strict, unified):
    """One untouched outer fold at a time. Reuse the other four folds for selection."""
    categories = [
        cat
        for cat, g in strict.groupby("functional_category")
        if len(g) >= MIN_CAT_ROWS
        and g.groupby("target_strict").group_id.nunique().min() >= N_FOLDS
        and g.target_strict.nunique() == 2
        and g.fold.nunique() == N_FOLDS
    ]
    local = local_predictions(strict, categories)
    local.to_csv(INTERIM / "oof_predictions_v3_candidates.csv", index=False)
    out = strict[["product_id", "functional_category", "fold", "group_id", "target_strict"]].copy()
    out["sep_model_name"] = ""
    out["unified_model"] = ""
    out["route"] = "unified"
    for f in range(N_FOLDS):
        train = strict[strict.fold != f]
        test = strict[strict.fold == f]
        print("Nested comparison, outer fold", f + 1, flush=True)
        inner_u = crossfit(train, "target_strict")
        inner_s = local_predictions(train, categories)
        best, routes = choose_routes(inner_u, inner_s)
        # Cached outer predictions are from fits on this exact training partition.
        out.loc[test.index, "unified_model"] = best
        out.loc[test.index, "pred_uni_best"] = unified.loc[test.index, "pred_" + best]
        out.loc[test.index, "score_uni_best"] = calibrate(inner_u, unified.loc[test.index], best)
        for cat, g in test.groupby("functional_category"):
            if cat not in routes:
                continue
            route = routes[cat]
            name = route["best_sep_model"]
            out.loc[g.index, "route"] = route["winner"]
            out.loc[g.index, "sep_model_name"] = name
            out.loc[g.index, "pred_sep_best"] = local.loc[g.index, "pred_" + name]
            inner_cat = inner_s[inner_s.functional_category == cat]
            out.loc[g.index, "score_sep_best"] = calibrate(inner_cat, local.loc[g.index], name)
    use_local = out.route.eq("separate")
    for kind in ("pred", "score"):
        out[kind + "_hybrid"] = out[kind + "_uni_best"].where(~use_local, out[kind + "_sep_best"])
    assert out.score_hybrid.between(0, 1).all()
    out.to_csv(OOF_SEP_OUT, index=False)
    # Choose final refit routes only after all outer predictions have been frozen.
    best, routes = choose_routes(unified, local)
    rows = []
    for cat, g in out.groupby("functional_category"):
        supported = cat in routes
        rows.append(
            dict(
                functional_category=cat,
                n=len(g),
                status="trained" if supported else "fallback",
                uni_macro_f1=round(macro(g.target_strict, g.pred_uni_best), 4),
                sep_macro_f1=round(macro(g.target_strict, g.pred_sep_best), 4) if supported else np.nan,
                hybrid_macro_f1=round(macro(g.target_strict, g.pred_hybrid), 4),
                specialist_folds=g.loc[g.route == "separate", "fold"].nunique(),
            )
        )
    return out, pd.DataFrame(rows).sort_values("n", ascending=False), best, routes


def evaluate(skin):
    df = assign_folds(skin)
    strict = df[df.target_strict.notna()]
    tables = {}
    for setting in SCENARIOS:
        target = "target_" + setting
        data = df[df[target].notna()]
        pred = crossfit(data, target, controls=setting == "strict")
        path = OOF_UNI_OUT if setting == "strict" else INTERIM / f"oof_predictions_v3_{setting}.csv"
        pred.to_csv(path, index=False)
        if setting == "strict":
            unified = pred
        for cohort, rows in [("frozen", pred.loc[strict.index]), ("own", pred)]:
            names = [c.removeprefix("pred_") for c in pred if c.startswith("pred_")]
            tables[(setting, cohort)] = pd.DataFrame(
                [summarize(rows, name, target) for name in names]
            ).sort_values("macro_f1", ascending=False)
        print(
            setting,
            tables[(setting, "frozen")][["model", "macro_f1"]].to_string(index=False),
            flush=True,
        )
    pd.concat(tables, names=["setting", "evaluation"]).reset_index(level=[0, 1]).to_csv(
        ROOT / "reports/threshold_metrics_v3.csv", index=False
    )
    out, comp, best, routes = nested_comparison(strict, unified)
    return strict, tables, out, comp, best, routes


LABELS = ["Worth it", "Mixed or Overhyped"]
EXAMPLE = {
    "price_usd": 32.0,
    "functional_category": "moisturizers",
    "ingredients": "Water, Glycerin, Squalane",
    "size": "50 mL",
}


def save_models(strict, best, routes):
    """The full-cohort refits serve predictions only. They never produce CV scores."""
    import hashlib

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "model_version": "v3.1",
        "rubric": "v2.0, moisturizer v1.1",
        "snapshot_sha256": hashlib.sha256(
            (ROOT / "data/labeled/products_labeled_v2.csv").read_bytes()
        ).hexdigest(),
        "supported_categories": sorted(strict.functional_category.unique()),
        "minimum_reviews": 10,
        "label_names": LABELS,
        "unified_fallback": "unified_best.joblib",
        "separate_models": {},
        "details": routes,
    }

    def save(frame, name, filename, category=None):
        pipe = make_pipeline(get_models()[name], use_category=category is None)
        pipe.fit(frame[FEATURES], frame.target_strict.astype(int))
        path = MODELS_DIR / filename
        bundle = {
            k: manifest[k]
            for k in ["model_version", "rubric", "snapshot_sha256", "label_names", "minimum_reviews"]
        }
        bundle.update(
            pipeline=pipe,
            model_name=name,
            feature_schema=FEATURES,
            category=category,
            seed=SEED,
            sklearn_version=sklearn.__version__,
            python_version=sys.version.split()[0],
        )
        joblib.dump(bundle, path)
        loaded = joblib.load(path)["pipeline"]
        np.testing.assert_array_equal(pipe.predict(frame[FEATURES]), loaded.predict(frame[FEATURES]))
        return pipe

    pipeline = save(strict, best, manifest["unified_fallback"])
    for cat, info in routes.items():
        filename = f"separate_{cat}.joblib"
        save(strict[strict.functional_category == cat], info["best_sep_model"], filename, cat)
        if info["winner"] == "separate":
            manifest["separate_models"][cat] = filename
    (MODELS_DIR / "hybrid_manifest.json").write_text(json.dumps(manifest, indent=2))
    return pipeline


def strategy_metrics(out):
    matched = out[out.pred_sep_best.notna()]
    comparisons = [
        ("Unified", out, "uni_best"),
        ("Hybrid", out, "hybrid"),
        ("Unified, matched", matched, "uni_best"),
        ("Separate, matched", matched, "sep_best"),
        ("Hybrid, matched", matched, "hybrid"),
    ]
    comparisons.append(("Fixed logistic regression", pd.read_csv(OOF_UNI_OUT), "logreg"))
    overall, classes = [], []
    for label, rows, name in comparisons:
        stats = summarize(rows, name)
        stats["model"] = label
        overall.append(stats)
        values = precision_recall_fscore_support(
            rows.target_strict, rows["pred_" + name], labels=[0, 1], zero_division=0
        )
        for verdict, (precision, recall, f1, n) in zip(LABELS, zip(*values)):
            classes.append(
                dict(
                    strategy=label, verdict=verdict, support=n, precision=precision, recall=recall, f1=f1
                )
            )
    summary = pd.DataFrame(overall)
    per_class = pd.DataFrame(classes).round(4)
    summary.to_csv(ROOT / "reports/strategy_metrics_v3.csv", index=False)
    per_class.to_csv(ROOT / "reports/per_class_metrics_v3.csv", index=False)
    return summary, per_class


def write_report(skin, tables, comp, summary, per_class, best, routes, out):
    from src.models.predict import predict_skincare
    from importlib.metadata import version

    excluded = skin[skin.target_expanded.isna()]
    counts = excluded.groupby(
        ["coverage_group", "evidence_issue", "exclusion_expanded"], dropna=False
    ).size()
    counts.rename("products").reset_index().to_csv(ROOT / "reports/exclusions_v3.csv", index=False)
    reasons = excluded.evidence_issue.replace("", "category_or_peer_gap").value_counts()
    assert reasons.sum() + skin.target_expanded.notna().sum() == len(skin)
    threshold_rows = []
    for setting, minimum in SCENARIOS.items():
        views = [tables[setting, key].set_index("model").loc["logreg"] for key in ("frozen", "own")]
        counts = skin["target_" + setting].value_counts()
        threshold_rows.append(
            dict(
                reviews=minimum,
                eligible=int(views[1].n),
                worth_it=counts[0],
                mixed_or_overhyped=counts[1],
                frozen_F1=views[0].macro_f1,
                own_F1=views[1].macro_f1,
            )
        )
    thresholds = pd.DataFrame(threshold_rows)
    fixed = tables["strict", "frozen"]
    f1 = fixed.set_index("model").macro_f1
    gain = f1.logreg - f1.logreg_no_inci
    weighted = f1.logreg - f1.logreg_unweighted
    unified = summary.iloc[0]
    specialists = [c for c, r in routes.items() if r["winner"] == "separate"]
    selections = ", ".join(
        f"{name} in {count} folds"
        for name, count in out.groupby("fold").unified_model.first().value_counts().items()
    )
    example = predict_skincare(**EXAMPLE)
    versions = ", ".join(
        f"{pkg} {version(pkg)}"
        for pkg in ["scikit-learn", "pandas", "numpy", "xgboost", "lightgbm", "joblib"]
    )

    def table(frame):
        return frame.fillna("—").to_markdown(index=False)

    md = f"""# HypeDecoder v3.1 | Skincare model comparison

## Decision

Use the strict unified **{get_models()[best].__class__.__name__}** model for a pre-review estimate. The historical cart verdict still requires reviews and popularity. The binary positive class combines Mixed and Overhyped, so a positive result alone cannot establish overhype. The [three-class experiment](model_evaluation_v2.md) keeps the distinction.

## Coverage and review thresholds

All {len(skin):,} skincare IDs remain in the output. The frozen evaluation uses the same {int(unified.n):,} IDs and folds for each training setting. The own-cohort column evaluates every eligible product at that threshold. Both columns show pooled out-of-fold macro F1 for balanced logistic regression.

{table(thresholds)}

Changing the minimum from ten to five reviews changes frozen macro F1 by {thresholds.frozen_F1.iloc[1] - thresholds.frozen_F1.iloc[0]:+.4f}. Keep ten as the primary rule. One rating can determine the whole review component for a one-review product. These comparisons measure sensitivity to weaker evidence. They do not establish a statistically reliable gain.

### Remaining exclusions ({len(excluded):,})

Each product appears once, with zero reviews taking priority over a formula issue. Products marked `low_reviews_only` have a usable formula but lack a supported category or reference. See [detailed reasons](exclusions_v3.csv).

{table(reasons.rename_axis("group").reset_index(name="products"))}

No ratings, formulas or categories were inferred. The baseline exclusion reason stays in `exclusion_reason`. Use `exclusion_expanded` for the expanded cohort. The v3 reference restores repeated observations from eligible v2 products. All original popularity and score percentiles must replay before adding rows. Exact ties get their average rank, intermediate values use linear interpolation and values beyond the range get 0 or 100.

## Unified candidates on the strict cohort

{table(fixed[["model", "macro_f1", "cv_mean_f1", "cv_std_f1", "accuracy", "balanced_acc", "roc_auc", "average_precision"]])}

The majority baseline shows how accuracy can reward always predicting the larger class. Macro F1 weights each verdict equally. The linear models use sparse ingredient indicators. Trees provide a comparison for nonlinear interactions. Against the same logistic regression without INCI token features, adding tokens changed pooled macro F1 by {gain:+.4f}. Both versions retain ingredient count. Balanced weights changed macro F1 by {weighted:+.4f} versus the unweighted model.

[All threshold metrics](threshold_metrics_v3.csv) include the fitted controls, confusion counts and both evaluation populations. Average precision summarizes the precision–recall curve.

## Grouped nested validation

Five frozen outer folds keep product families and identical formulas together. For each held-out fold, the remaining four folds select the unified algorithm and the best algorithm per supported category. A specialist is used only when its inner macro F1 beats the unified model on that category. Ties use the unified route. Eligibility requires {MIN_CAT_ROWS} strict products, all five folds and at least five independent groups per class. Smaller categories use the unified fallback. All preprocessing is fitted inside training partitions.

The selected unified algorithms across the five outer folds were {selections}. The nested unified score measures the whole selection procedure. The fixed logistic regression score above measures one algorithm on all five folds.

For pooled ROC and precision–recall curves, each selected algorithm's scores are mapped to a common probability scale by logistic regression on inner out-of-fold predictions. Confusion counts and F1 use the original class decisions. The candidate table uses each algorithm's original ranking scores.

{table(summary[["model", "n", "macro_f1", "cv_mean_f1", "cv_std_f1", "accuracy", "roc_auc", "average_precision", "tp", "tn", "fp", "fn"]])}

The fixed logistic regression row uses its own raw probability scores and does not select among algorithms. The matched rows compare the same IDs in the {len(routes)} categories with specialists. The full comparison includes fallback categories. [Full strategy metrics](strategy_metrics_v3.csv) include specificity and weighted F1.

{table(comp)}

Specialist folds count how often a category was routed to its own classifier across the five outer folds. Final refitting uses all strict products after evaluation. The optional hybrid manifest selects {", ".join(specialists) or "no specialists"}. Its routes can differ from individual outer folds.

### Per-class held-out results

{table(per_class)}

The nested unified strategy incorrectly flagged {int(unified.fp)} Worth it products and called {int(unified.fn)} Mixed or Overhyped products Worth it. A shopper could interpret the latter as a recommendation despite missing popularity and customer evidence.

## Reproduce and use

Run `python -m src.models.train_v3` from HypeDecoder after the v2 steps in the README. Seed {SEED}. Python {sys.version.split()[0]}, {versions}. The model settings live in `get_models()` in `src/models/train_v3.py`. The manifest stores the source snapshot digest, rubric version and category list. Only explicit mL or fluid-ounce sizes are used. Ambiguous sizes are imputed from training medians.

Synthetic request with one ingredient declaration and a USD price

```python
from src.models.predict import predict_skincare
print(predict_skincare(**{EXAMPLE!r}))
```

Expected offline output

```text
{example!r}
```

The nine [figures](figures/v3/) describe historical agreement with fixed catalog labels. The catalog reference is shared across folds. External evaluation and independent shopper judgments remain pending.
"""
    REPORT_OUT.write_text(md, encoding="utf-8")


def finish(skin, strict, tables, out, comp, best, routes):
    pipe = save_models(strict, best, routes)
    summary, per_class = strategy_metrics(out)
    print(summary.to_string(index=False))
    write_report(skin, tables, comp, summary, per_class, best, routes, out)
    make_charts(
        skin,
        tables["strict", "frozen"],
        tables["moderate", "frozen"],
        tables["expanded", "frozen"],
        comp,
        out,
        pipe,
        best,
        summary.iloc[0],
        summary.iloc[1],
    )


def main():
    skin = build_v3_dataset()
    finish(skin, *evaluate(skin))


if __name__ == "__main__":
    main()
