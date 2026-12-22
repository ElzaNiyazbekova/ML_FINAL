import sys
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from src.models.evaluate import LABELS, SEED, build_pipeline, load_with_folds

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "models" / "classifier.joblib"


def fit_and_save(model_name="svm_with_inci"):
    df, use_category = load_with_folds()
    feature_cols = ["tokens_text", "price_usd"] + (["tertiary_category"] if use_category else [])
    X = df[feature_cols].copy()
    y = df["verdict"]

    choices = {
        "logreg_with_inci": (LogisticRegression(max_iter=1000, random_state=SEED), True),
        "svm_with_inci": (LinearSVC(random_state=SEED, max_iter=5000), True),
        "logreg_price_only": (LogisticRegression(max_iter=1000, random_state=SEED), False),
        "svm_price_only": (LinearSVC(random_state=SEED, max_iter=5000), False),
    }
    estimator, use_inci = choices[model_name]
    pipe = build_pipeline(estimator, use_ingredients=use_inci, use_category=use_category)
    pipe.fit(X, y)

    artifact = {
        "pipeline": pipe,
        "model_name": model_name,
        "feature_schema": feature_cols,
        "label_order": LABELS,
        "seed": SEED,
        "rubric_version": str(df["rubric_version"].dropna().iloc[0]),
        "sklearn_version": sklearn.__version__,
        "pandas_version": pd.__version__,
        "python_version": sys.version.split()[0],
        "reference_note": "fixed_historical_labels_shared_reference",
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, MODEL_PATH)

    # Reload check: predictions must match identically
    reloaded = joblib.load(MODEL_PATH)
    sample = X.head(5)
    pred_before = list(pipe.predict(sample))
    pred_after = list(reloaded["pipeline"].predict(sample))
    assert pred_before == pred_after, "Reloaded predictions do not match!"

    print("Saved:", MODEL_PATH.relative_to(ROOT))
    print("Model:", model_name, "| Features:", feature_cols)
    print("Reload check passed. Sample predictions:", pred_after)
    return artifact


def predict_one(price_usd, ingredient_tokens, tertiary_category="Moisturizers"):
    """Predict pre-review verdict for a single product."""
    artifact = joblib.load(MODEL_PATH)
    tokens_text = " || ".join(t.strip().lower() for t in ingredient_tokens)
    row = pd.DataFrame([{
        "tokens_text": tokens_text,
        "price_usd": price_usd,
        "tertiary_category": tertiary_category,
    }])
    return artifact["pipeline"].predict(row[artifact["feature_schema"]])[0]


def predict_skincare(price_usd, functional_category, ingredients, size=None, *, hybrid=False):
    """Return a binary pre-review estimate using one raw ingredient declaration."""
    import json
    import math

    from src.preprocessing.ingredients_parser import parse_ingredients
    from src.preprocessing.model_inputs import add_features

    if isinstance(price_usd, bool) or not math.isfinite(float(price_usd)) or float(price_usd) <= 0:
        raise ValueError("Expected a positive USD price")
    if not isinstance(ingredients, str):
        raise ValueError("Provide one ingredient declaration")
    raw = ingredients if ingredients.lstrip().startswith("[") else json.dumps([ingredients])
    parsed = parse_ingredients(raw)
    if parsed["parse_status"] != "ok":
        raise ValueError(parsed["parse_reason"])

    directory = ROOT / "models/v3"
    manifest = json.loads((directory / "hybrid_manifest.json").read_text())
    if functional_category not in manifest["supported_categories"]:
        raise ValueError("Unsupported functional category")
    filename = manifest["unified_fallback"]
    if hybrid:
        filename = manifest["separate_models"].get(functional_category, filename)
    bundle = joblib.load(directory / filename)
    row = add_features(pd.DataFrame([{
        "price_usd": float(price_usd), "functional_category": functional_category,
        "size": size, "tokens_list": parsed["ingredient_tokens"],
    }]))
    code = int(bundle["pipeline"].predict(row[bundle["feature_schema"]])[0])
    return {"estimate": bundle["label_names"][code], "model": bundle["model_name"],
            "model_version": bundle["model_version"], "pre_review": True}


if __name__ == "__main__":
    chosen = sys.argv[1] if len(sys.argv) > 1 else "svm_with_inci"
    fit_and_save(chosen)
