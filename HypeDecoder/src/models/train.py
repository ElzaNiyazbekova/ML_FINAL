import json
import re
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

SEED = 42
N_FOLDS = 5

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "labeled" / "products_labeled.csv"
FOLDS_PATH = ROOT / "data" / "interim" / "cv_folds.csv"

# 1. Load eligible historical rows only (D1)
df = pd.read_csv(DATA_PATH, dtype={"product_id": str})
df = df[df["label_status"] == "eligible"].reset_index(drop=True)

# 2. Define X and y (omit category when constant)
feature_cols = ["ingredient_tokens", "price_usd"]
if df["tertiary_category"].nunique() > 1:
    feature_cols.append("tertiary_category")

X = df[feature_cols].copy()
X["tokens_text"] = X["ingredient_tokens"].apply(
    lambda s: " || ".join(t.strip().lower() for t in json.loads(s))
)
y = df["verdict"]

# Keep IDs separately for grouping and error analysis
ids = df[["product_id", "brand_name", "product_name", "price_usd", "verdict"]].copy()

# Class counts & majority baseline
counts = y.value_counts()
majority_class = counts.idxmax()
print("Eligible rows:", len(df))
print("Features in X:", feature_cols)
print("Class counts:\n", counts)
print(f"Majority baseline: '{majority_class}' ({counts.max() / len(y):.2%})")
print("Comparison baseline: price_usd only (tertiary_category is constant)")

# 3. Group identical formulas and variant families (D2)
def clean_name(s):
    s = re.sub(
        r"\b(mini|travel|value|jumbo|refill|size|edition|set|duo|trio|limited)\b",
        "",
        str(s).lower(),
    )
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


formula_key = df["ingredient_tokens"].apply(
    lambda s: tuple(t.strip().lower() for t in json.loads(s))
)
name_key = (
    df["brand_name"].fillna("").str.lower().str.strip()
    + " | "
    + df["product_name"].apply(clean_name)
)

# Simple union-find to merge overlapping formula/name links
parent = list(range(len(df)))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


for keys in (formula_key, name_key):
    for _, idxs in df.groupby(keys).groups.items():
        idxs = list(idxs)
        for j in idxs[1:]:
            parent[find(j)] = find(idxs[0])

ids["group_id"] = [f"G{find(i):03d}" for i in range(len(df))]

# 4. Create StratifiedGroupKFold splits
groups_per_class = ids.groupby("verdict")["group_id"].nunique()
n_splits = min(N_FOLDS, int(groups_per_class.min()))
print("\nDistinct groups:", ids["group_id"].nunique())
print("Groups per class:\n", groups_per_class)

sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED)
ids["fold"] = -1

for fold, (train_idx, val_idx) in enumerate(sgkf.split(X, y, ids["group_id"])):
    train_groups = set(ids.iloc[train_idx]["group_id"])
    val_groups = set(ids.iloc[val_idx]["group_id"])
    assert train_groups.isdisjoint(val_groups), f"Group leakage in fold {fold}!"
    assert y.iloc[train_idx].nunique() == y.nunique(), f"Missing class in train fold {fold}!"
    assert y.iloc[val_idx].nunique() == y.nunique(), f"Missing class in validation fold {fold}!"
    ids.loc[val_idx, "fold"] = fold

assert (ids["fold"] >= 0).all(), "Not every eligible product received a held-out fold!"

ids["seed"] = SEED
ids["n_splits"] = n_splits
ids["reference_note"] = "fixed_historical_labels_shared_reference"

# 5. Save folds
FOLDS_PATH.parent.mkdir(parents=True, exist_ok=True)
ids[["product_id", "group_id", "verdict", "fold", "seed", "n_splits", "reference_note"]].to_csv(
    FOLDS_PATH, index=False
)

print(f"\nFolds created: {n_splits} (seed={SEED})")
print(pd.crosstab(ids["fold"], ids["verdict"]))
print("Training class counts")
print(counts - pd.crosstab(ids["fold"], ids["verdict"]))
print("Saved:", FOLDS_PATH.relative_to(ROOT))
