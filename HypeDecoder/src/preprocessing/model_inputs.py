"""Shared pre-review features. Keep tokenizer importable when loading joblib."""

import re

import numpy as np
import pandas as pd


def split_inci(text: str) -> list[str]:
    return [token for token in str(text).split(" || ") if token]


_NUMBER = r"(?<![\d.,-])((?:\d+\.?\d*|\.\d+))\s*"
_ML = re.compile(_NUMBER + r"ml\b", re.I)
_FL_OZ = re.compile(_NUMBER + r"fl(?:uid)?\.?\s*oz\b", re.I)
_MULTIPACK = re.compile(r"\d\s*[x×]|[x×]\s*\d|\+|\d\s*/\s*\d", re.I)


def parse_size_ml(value) -> float:
    """Only use positive, unambiguous volumes. Plain oz may denote mass."""
    if pd.isna(value) or _MULTIPACK.search(str(value)):
        return np.nan
    text = str(value)
    ml = _ML.findall(text)
    fluid_oz = _FL_OZ.findall(text)
    if len(ml) > 1 or len(fluid_oz) > 1:
        return np.nan
    if ml:
        volume = float(ml[0])
    elif fluid_oz:
        volume = float(fluid_oz[0]) * 29.5735295625
    else:
        return np.nan
    return volume if volume > 0 else np.nan


FEATURES = [
    "tokens_text",
    "price_usd",
    "functional_category",
    "ingredient_count",
    "size_ml",
    "price_per_ml",
]


def add_features(frame):
    """Requires normalized base INCI tokens, USD price, size and category."""
    out = frame.copy()
    out["tokens_text"] = out["tokens_list"].apply(" || ".join)
    out["ingredient_count"] = out["tokens_list"].apply(len)
    out["size_ml"] = out["size"].map(parse_size_ml)
    out["price_per_ml"] = out["price_usd"] / out["size_ml"]
    return out
