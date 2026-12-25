"""Local HypeDecoder inference API. Run from the project root with uvicorn."""
import json
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal
import anyio
from fastapi import Depends, Query, Response
from fastapi.responses import StreamingResponse
from src import live_import
from src.accounts import guest, router as accounts_router
from src.library_api import display_label, owned, router, save_prediction
from sqlalchemy import select
from src.store import active_product, engine, personal, predictions, products
from src.recommender.web import recommend, scored_products, skin_rating
from src.review_cache import MODEL, aggregate, catalog

import joblib
import numpy as np
import pandas as pd
from scipy.special import expit
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.explain.verdict import explain
from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import add_features

LOGIT_SHIFT = 6.0

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the in-process cache before concurrent searches can trigger a rebuild.
    # The Docker preflight populates the disk cache in a separate process.
    await anyio.to_thread.run_sync(catalog)
    yield


app = FastAPI(title="HypeDecoder", lifespan=lifespan)
app.include_router(router)
app.include_router(accounts_router)


class Product(BaseModel):
    product_id: str | None = None
    import_token: str | None = None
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


def predict(product: Product, owner=None, *, saved_stats=None, capture=None):
    frame = features(product)
    bundle = load_model()
    if product.functional_category not in bundle["supported_categories"]:
        raise HTTPException(422, "Unsupported category.")
    if saved_stats is not None:
        stats = saved_stats
    elif product.product_id:
        stats = catalog().get(product.product_id)
    elif product.import_token:
        stats = live_import.resolve(product.import_token, owner, product.name, product.brand)
    else:
        texts = [text.strip() for text in product.reviews if text.strip()]
        stats = None
        if len(texts) >= 10:
            reviews = pd.DataFrame({"product_id": "manual", "review_text": texts})
            stats = aggregate(bundle, reviews).get("manual")
    if not stats:
        raise HTTPException(422, "A verdict requires at least 10 usable English reviews.")
    if capture is not None:
        capture.update(stats)
    frame = frame.assign(**stats)
    pipeline = bundle["pipeline"]
    inputs = frame[bundle["feature_schema"]]
    scores = pipeline.predict_proba(inputs)[0]
    positive_index = list(pipeline.classes_).index(1)
    negative_index = list(pipeline.classes_).index(0)
    raw_positive = float(scores[positive_index])
    clipped_positive = float(np.clip(raw_positive, np.finfo(float).eps, 1 - np.finfo(float).eps))
    raw_logit = np.log(clipped_positive) - np.log1p(-clipped_positive)
    calibrated_positive = float(expit(raw_logit - LOGIT_SHIFT))
    calibrated_scores = scores.copy()
    calibrated_scores[positive_index] = calibrated_positive
    calibrated_scores[negative_index] = 1 - calibrated_positive
    index = int(calibrated_positive >= 0.5)
    labels = {i: display_label(label) for i, label in bundle["label_names"].items()}
    explanation = explain(pipeline, inputs, raw_positive)
    if explanation is not None:
        explanation["baseline"] -= LOGIT_SHIFT
    return {"verdict": labels[index], "version": bundle["model_version"],
            "details": {"classes": [{"label": label, "probability": float(calibrated_scores[list(pipeline.classes_).index(i)])}
                                    for i, label in sorted(labels.items())],
                        "threshold": 0.5,
                        "review_count": int(stats["usable"]),
                        "negative_count": round(stats["negative_share"] * stats["usable"]),
                        "ingredient_count": int(frame["ingredient_count"].iloc[0]),
                        "explanation": explanation}}


@app.post("/api/predict")
def analyze(product: Product, owner: str = Depends(guest)):
    saved_stats = None
    capture = {}
    if product.product_id:
        with engine.connect() as db:
            if product.product_id.startswith("user-"):
                row = db.execute(select(personal.c.data, personal.c.signals).where(
                    personal.c.owner == owner, personal.c.id == product.product_id)).first()
                if not row:
                    raise HTTPException(404, "Product not found.")
                item = dict(row.data, id=product.product_id)
                saved_stats = row.signals
            else:
                item = db.scalar(select(products.c.data).where(active_product, products.c.id == product.product_id))
        if not item:
            raise HTTPException(404, "Product not found.")
        product = Product(product_id=item["id"], name=item["name"], brand=item["brand"],
                          functional_category=item["category"], price_usd=item["price"],
                          size_ml=item["ml"], tokens=item["tokens"], ingredients=item["ingredients"])
    else:
        product.tokens = None
        product.tokens = features(product).tokens_list.iloc[0]
    result = predict(product, owner, saved_stats=saved_stats,
                     capture=capture if not product.product_id else None)
    snapshot = product.model_dump(exclude_none=True, exclude={"reviews", "import_token"})
    key = save_prediction(owner, snapshot, result, capture, bool(product.import_token))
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

class ImportRequest(BaseModel):
    url: str = Field(max_length=4096)


async def import_events(url, owner):
    sender, receiver = anyio.create_memory_object_stream(2)

    def send(event):
        anyio.from_thread.run(sender.send, event)

    def run():
        def progress(loaded, total):
            send({"loaded": loaded, "total": total})

        try:
            result = live_import.prepare(url, owner, load_model(), progress)
            send({"result": result})
        except HTTPException as exc:
            send({"detail": exc.detail})
        except (anyio.BrokenResourceError, anyio.ClosedResourceError):
            return

    async with anyio.create_task_group() as group:
        group.start_soon(anyio.to_thread.run_sync, run)
        async with receiver:
            async for event in receiver:
                yield json.dumps(event) + "\n"
                if "result" in event or "detail" in event:
                    break


@app.post("/api/import/sephora")
def import_sephora(request: ImportRequest, response: Response, owner: str = Depends(guest),
                   stream: bool = False):
    if not stream:
        return live_import.prepare(request.url, owner, load_model())
    output = StreamingResponse(import_events(request.url, owner), media_type="application/x-ndjson",
                               headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    for cookie in response.headers.getlist("set-cookie"):
        output.headers.append("set-cookie", cookie)
    return output
