"""Exact additive terms for the binary logistic pipeline used by v3.2."""
import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


def explain(pipeline, inputs, positive):
    if not isinstance(pipeline, Pipeline) or len(pipeline.steps) != 2:
        return None
    prep, classifier = pipeline[0], pipeline[1]
    model = getattr(classifier, "estimator_", classifier)
    if not isinstance(model, LogisticRegression) or list(model.classes_) != [0, 1]:
        return None
    blocks = getattr(prep, "output_indices_", {})
    if not {"numeric", "category", "inci", "families"} <= blocks.keys():
        return None
    if list(prep.transformers_[0][2]) != ["price_usd", "ingredient_count", "size_ml", "price_per_ml"]:
        return None

    values = prep.transform(inputs)
    row = values.toarray()[0] if hasattr(values, "toarray") else values[0]
    terms = row * model.coef_[0]
    base = float(model.intercept_[0])
    numeric = terms[blocks["numeric"]]
    missing = inputs["size_ml"].isna().iloc[0]
    factors = {
        "Price": numeric[0],
        "Ingredient count": numeric[1],
        "Volume" + (" (imputed)" if missing else ""): numeric[2],
        "Price per ml" + (" (imputed)" if missing else ""): numeric[3],
        "Product category": terms[blocks["category"]].sum(),
        "Ingredient names": terms[blocks["inci"]].sum(),
        "Ingredient groups by category": terms[blocks["families"]].sum(),
    }
    if not np.isclose(expit(base + sum(factors.values())), positive, atol=1e-10, rtol=0):
        return None
    return {
        "baseline": base,
        "factors": [{"label": label, "value": float(value)}
                    for label, value in sorted(factors.items(), key=lambda f: -abs(f[1]))],
    }
