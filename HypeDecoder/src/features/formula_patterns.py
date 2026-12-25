"""Ingredient-family features shared by the v6 and v3.2 models.

The saved models look up family_patterns and log_inputs here by name, so keep both names.
"""
import numpy as np

from src.features import category_rubrics as rubrics
from src.preprocessing.model_inputs import split_inci

FAMILIES = {
    "humectants": rubrics.HUMECTANTS,
    "emollients": rubrics.EMOLLIENTS,
    "occlusives": rubrics.OCCLUSIVES,
    "soothing_barrier": rubrics.SOOTHING_BARRIER,
    "antioxidants": rubrics.ANTIOXIDANTS,
    "exfoliants_chemical": rubrics.EXFOLIANTS_CHEMICAL,
    "physical_exfoliants": rubrics.PHYSICAL_EXFOLIANTS,
    "surfactants": rubrics.SURFACTANTS,
    "clays_absorbents": rubrics.CLAYS_ABSORBENTS,
    "uv_filters": rubrics.UV_FILTERS,
    "acne_actives": rubrics.ACNE_ACTIVES,
    "eye_targeted_actives": rubrics.EYE_TARGETED_ACTIVES,
}


def family_patterns(frame):
    """Score each family by its number of ingredients, overall and within the category."""
    rows = []
    for text, category in zip(frame["tokens_text"], frame["functional_category"]):
        names = set(split_inci(text))
        features = {}
        for family, members in FAMILIES.items():
            count = len(names & members)
            if count:
                # Each extra ingredient from the same family adds less: 0.67, 0.8, 0.86...
                value = count / (count + 0.5)
                features[family] = value
                features[f"{category}/{family}"] = value
        rows.append(features)
    return rows


def log_inputs(frame):
    """Used only inside the saved v3.2 model."""
    return np.log1p(frame.astype(float))
