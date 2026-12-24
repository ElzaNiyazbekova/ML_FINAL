"""Compute v6 review aggregates once per model and local dataset."""
import os
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import summarize_text, vectorize

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/interim/reviews_clean.parquet"
MODEL = ROOT / "models/v6/nlp_verdict.joblib"


def aggregate(bundle, reviews):
    totals = reviews.product_id.value_counts()
    texts = reviews.loc[reviews.review_text.fillna("").str.strip().ne("")]
    parts = []
    for start in range(0, len(texts), 8192):
        batch = texts.iloc[start:start + 8192]
        matrix = vectorize(batch.review_text)
        usable = matrix.getnnz(axis=1) > 0
        if usable.any():
            parts.append(pd.DataFrame({
                "id": batch.product_id.to_numpy()[usable],
                "score": bundle["sentiment"].predict_proba(matrix[usable])[:, 1],
            }))
    if not parts:
        return {}
    values = pd.concat(parts)
    stats = summarize_text(values.id, values.score.to_numpy())
    stats["log_review_count"] = np.log1p(totals)
    stats["usable"] = values.id.value_counts()
    return stats.loc[stats.usable >= 10].to_dict("index")


@lru_cache(maxsize=1)
def catalog():
    import pyarrow.parquet as pq
    import hashlib
    import json
    import tempfile

    digest = hashlib.sha256()
    for path in (MODEL, Path(__file__), ROOT / "src/features/nlp_features.py"):
        digest.update(path.read_bytes())
    stat = SOURCE.stat()
    digest.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode())
    folder = Path(os.getenv("V6_CACHE_DIR", ROOT / ".cache"))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"reviews-{digest.hexdigest()}.json"
    if target.exists():
        return json.loads(target.read_text())
    from src.product_snapshot import build
    ids = {item["id"] for item in build()}
    reviews = pq.read_table(SOURCE, columns=["product_id", "review_text"],
                            filters=[("flag_invalid_rating", "=", False)]).to_pandas()
    result = aggregate(joblib.load(MODEL), reviews.loc[reviews.product_id.isin(ids)])
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as out:
        json.dump(result, out, allow_nan=False)
    os.replace(out.name, target)
    return result


if __name__ == "__main__":
    print("Products with review features:", len(catalog()))
