"""Exact additive terms for the binary logistic pipeline used by v6."""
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
    if not {"num", "cat", "inci", "reviews", "roles"} <= blocks.keys():
        return None
    values = prep.transform(inputs)
    row = values.toarray()[0] if hasattr(values, "toarray") else values[0]
    terms = row * model.coef_[0]
    base = float(model.intercept_[0])
    reviews = terms[blocks["reviews"]]
    factors = {
        "Price, size and formula": terms[blocks["num"]].sum(),
        "Product category": terms[blocks["cat"]].sum(),
        "Ingredient names": terms[blocks["inci"]].sum(),
        "Ingredient groups by category": terms[blocks["roles"]].sum(),
        "Review sentiment": reviews[:3].sum(),
        "Review volume": reviews[3],
    }
    if not np.isclose(expit(base + sum(factors.values())), positive, atol=1e-10, rtol=0):
        return None
    return {
        "baseline": base,
        "factors": [{"label": label, "value": float(value)}
                    for label, value in sorted(factors.items(), key=lambda f: -abs(f[1]))],
    }
