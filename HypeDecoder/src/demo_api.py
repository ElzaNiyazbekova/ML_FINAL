"""Local HypeDecoder inference API. Run from the project root with uvicorn."""
import json
from functools import lru_cache
from typing import Annotated, Literal
from fastapi import Depends, Query
from src.accounts import guest, router as accounts_router
from src.library_api import display_label, owned, router, save_prediction
from sqlalchemy import select
from src.review_archive import archive, review_stats
from src.store import normalize, active_product, engine, predictions, products
from src.recommender.web import recommend, scored_products, skin_rating
from src.review_cache import MODEL, aggregate, catalog

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.explain.verdict import explain
from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import add_features

app = FastAPI(title="HypeDecoder")
app.include_router(router)
app.include_router(accounts_router)


class Product(BaseModel):
    product_id: str | None = None
    archive_id: str | None = None
    reviews: list[Annotated[str, Field(max_length=5000)]] = Field(default_factory=list, max_length=100)
    name: str = Field("Custom product", max_length=500)
    brand: str = Field("Unbranded", max_length=300)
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
        tokens = parsed["ingredient_tokens"] if parsed["parse_status"] == "ok" else []
    if not tokens or any(not token.strip() for token in tokens):
        raise HTTPException(422, "Check the ingredient list for a single product.")
    frame = pd.DataFrame([{
        "tokens_list": tokens,
        "functional_category": product.functional_category,
        "price_usd": product.price_usd,
        "size": f"{product.size_ml} ml" if product.size_ml else "",
    }])
    return add_features(frame)


def predict(product: Product):
    frame = features(product)
    bundle = load_model()
    if product.functional_category not in bundle["supported_categories"]:
        raise HTTPException(422, "Unsupported category.")
    if product.product_id:
        stats = catalog().get(product.product_id)
    elif product.archive_id:
        match = archive().get(product.archive_id)
        if (not match or product.name != match["name"] or product.brand != match["brand"]
                or (match["category"] and product.functional_category != match["category"])):
            raise HTTPException(422, "Please check the product details.")
        stats = review_stats(product.archive_id, bundle["sentiment"])
    else:
        texts = [text.strip() for text in product.reviews if text.strip()]
        stats = None
        if len(texts) >= 10:
            reviews = pd.DataFrame({"product_id": "manual", "review_text": texts})
            stats = aggregate(bundle, reviews).get("manual")
    if not stats:
        raise HTTPException(422, "A verdict requires at least 10 usable English reviews.")
    frame = frame.assign(**stats)
    pipeline = bundle["pipeline"]
    inputs = frame[bundle["feature_schema"]]
    scores = pipeline.predict_proba(inputs)[0]
    positive = float(scores[list(pipeline.classes_).index(1)])
    index = int(positive >= 0.5)
    labels = {i: display_label(label) for i, label in bundle["label_names"].items()}
    return {"verdict": labels[index], "version": bundle["model_version"],
            "details": {"classes": [{"label": label, "probability": float(scores[list(pipeline.classes_).index(i)])}
                                    for i, label in sorted(labels.items())],
                        "threshold": 0.5,
                        "review_count": int(stats["usable"]),
                        "negative_count": round(stats["negative_share"] * stats["usable"]),
                        "ingredient_count": int(frame["ingredient_count"].iloc[0]),
                        "explanation": explain(pipeline, inputs, positive)}}


@app.get("/api/review-archive")
def search_archive(q: str = Query(min_length=2, max_length=180)):
    terms = [normalize(term) for term in q.split() if normalize(term)]
    if not terms:
        return []
    return [i for key, i in archive().items()
            if key == q.upper() or all(t in normalize(i["brand"] + i["name"]) for t in terms)][:10]


@app.post("/api/predict")
def analyze(product: Product, owner: str = Depends(guest)):
    if product.product_id:
        with engine.connect() as db:
            item = db.scalar(select(products.c.data).where(active_product, products.c.id == product.product_id))
        if not item:
            raise HTTPException(404, "Product not found.")
        product = Product(product_id=item["id"], name=item["name"], brand=item["brand"],
                          functional_category=item["category"], price_usd=item["price"],
                          size_ml=item["ml"], tokens=item["tokens"], ingredients=item["ingredients"])
    result = predict(product)
    key = save_prediction(owner, product.model_dump(exclude_none=True, exclude={"reviews"}), result)
    return {"id": key, **result}

@app.get("/api/history/{key}/alternatives")
def alternatives(key: int, owner: str = Depends(guest),
                 budget: float | None = Query(None, ge=0, allow_inf_nan=False),
                 skin: Literal["normal", "dry", "oily", "combination"] | None = None):
    with engine.connect() as db:
        saved = db.execute(select(predictions.c.product, predictions.c.version)
                           .where(owned(key, owner))).first()
    if not saved:
        raise HTTPException(404, "Analysis not found.")
    bundle = load_model()
    if saved.version != bundle["model_version"]:
        raise HTTPException(409, "Model version changed.")
    items = scored_products(bundle["pipeline"], tuple(bundle["feature_schema"]))
    product = Product(**saved.product)
    source = items.get(product.product_id, {}).copy()
    source.update(id=product.product_id, brand=product.brand, name=product.name,
                  category=product.functional_category, tokens=features(product).tokens_list.iloc[0])
    return {"rating": skin_rating(source, skin),
            "choices": recommend(source, items.values(), budget, skin)}
