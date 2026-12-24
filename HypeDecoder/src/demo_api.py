"""Local HypeDecoder inference API. Run from the project root with uvicorn."""
import json
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import add_features

app = FastAPI(title="HypeDecoder")
MODEL = Path(__file__).resolve().parents[1] / "models/unified_v3_2.joblib"


class Product(BaseModel):
    functional_category: str
    price_usd: float = Field(gt=0, allow_inf_nan=False)
    size_ml: float | None = Field(None, gt=0, allow_inf_nan=False)
    ingredients: str = Field(min_length=1, max_length=30000)
    tokens: list[str] | None = Field(None, min_length=1, max_length=2000)


@lru_cache(maxsize=1)
def load_model():
    try:
        return joblib.load(MODEL)
    except FileNotFoundError as exc:
        raise HTTPException(503, "Model file unavailable.") from exc
    except (ImportError, AttributeError) as exc:
        raise HTTPException(503, "Model preprocessing module unavailable.") from exc


def features(product):
    tokens = product.tokens
    if tokens is None:
        parsed = parse_ingredients(json.dumps([product.ingredients], ensure_ascii=False))
        tokens = parsed["ingredient_tokens"]
    if not tokens or any(not token.strip() for token in tokens):
        raise HTTPException(422, "Check the ingredient list for a single product.")
    frame = pd.DataFrame([{
        "tokens_list": tokens,
        "functional_category": product.functional_category,
        "price_usd": product.price_usd,
        "size": f"{product.size_ml} ml" if product.size_ml else "",
    }])
    return add_features(frame)


@app.post("/api/predict")
def predict(product: Product):
    frame = features(product)
    bundle = load_model()
    if product.functional_category not in bundle["supported_categories"]:
        raise HTTPException(422, "Unsupported category.")
    pipeline = bundle["pipeline"]
    scores = pipeline.predict_proba(frame[bundle["feature_schema"]])[0]
    positive = float(scores[list(pipeline.classes_).index(1)])
    index = int(positive >= bundle["threshold"])
    return {"verdict": bundle["label_names"][index], "version": bundle["model_version"]}
