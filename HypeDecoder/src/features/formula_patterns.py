"""Pre-review representation for the v3.2 challenger."""

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import FixedThresholdClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from src.features import category_rubrics as lexicon
from src.preprocessing.model_inputs import split_inci

# Shared dictionaries, applied identically to every product. Never look up
# category rubrics, points, comparison groups, matches or scores.
FAMILIES = {
    key.lower(): getattr(lexicon, key)
    for key in (
        "HUMECTANTS",
        "EMOLLIENTS",
        "OCCLUSIVES",
        "SOOTHING_BARRIER",
        "ANTIOXIDANTS",
        "EXFOLIANTS_CHEMICAL",
        "PHYSICAL_EXFOLIANTS",
        "SURFACTANTS",
        "CLAYS_ABSORBENTS",
        "UV_FILTERS",
        "ACNE_ACTIVES",
        "EYE_TARGETED_ACTIVES",
    )
}
NUMERIC = ["price_usd", "ingredient_count", "size_ml", "price_per_ml"]


def family_patterns(frame):
    """Count distinct names per family. Allow each category to learn different weights."""
    rows = []
    for text, category in zip(frame["tokens_text"], frame["functional_category"]):
        names = set(split_inci(text))
        features = {}
        for family, accepted in FAMILIES.items():
            count = len(names.intersection(accepted))
            if count:
                # Diminishing returns for many names in the same family.
                value = count / (count + 0.5)
                features[family] = value
                features[f"{category}/{family}"] = value
        rows.append(features)
    return rows


def log_inputs(frame):
    return np.log1p(frame.astype(float))


def make_features(mode):
    """Estimate medians, scales and vocabulary separately on each training fold."""
    numeric = Pipeline(
        [
            ("log", FunctionTransformer(log_inputs)),
            ("fill", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]
    )
    blocks = [
        ("numeric", numeric, NUMERIC),
        ("category", OneHotEncoder(handle_unknown="ignore"), ["functional_category"]),
        (
            "inci",
            TfidfVectorizer(
                tokenizer=split_inci, token_pattern=None, lowercase=False, min_df=2, sublinear_tf=True
            ),
            "tokens_text",
        ),
    ]
    weights = {"category": 0.65, "numeric": 0.4}
    if mode != "tokens":
        patterns = Pipeline(
            [("counts", FunctionTransformer(family_patterns)), ("encode", DictVectorizer())]
        )
        blocks.append(("families", patterns, ["tokens_text", "functional_category"]))
        weights["families"] = 1.0
        weights["inci"] = {"families": 0.22, "combined": 1.0}[mode]
    return ColumnTransformer(blocks, transformer_weights=weights, sparse_threshold=1.0)


def estimator(c):
    return LogisticRegression(C=c, class_weight="balanced", max_iter=1500, random_state=42)


def make_challenger(mode, c, threshold):
    return Pipeline(
        [
            ("prep", make_features(mode)),
            (
                "model",
                FixedThresholdClassifier(
                    estimator(c), threshold=threshold, response_method="predict_proba", pos_label=1
                ),
            ),
        ]
    )
