"""US Sephora product import through Happy Endpoint on RapidAPI."""
import html
import json
import os
import re
import secrets
import time
from email.utils import parsedate_to_datetime
from random import uniform
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, parse_qs
from http.client import HTTPSConnection, HTTPException as TransportError
from contextlib import closing

import pandas as pd
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from src.preprocessing.model_inputs import parse_size_ml
from src.review_cache import aggregate
from src.store import engine, rapid_cache, rapid_quota

HOST = "real-time-sephora-api.p.rapidapi.com"
lock = Lock()
network = Lock()
imports = {}
next_request = 0.0


class Sku(BaseModel):
    skuId: str
    brandName: str = Field(min_length=1, max_length=300)
    size: str | None = None
    listPrice: str
    salePrice: str | None = None
    ingredientDesc: str | None = None


class Details(BaseModel):
    displayName: str = Field(min_length=1, max_length=500)


class Card(BaseModel):
    productId: str
    currentSku: Sku
    productDetails: Details
    parentCategory: Details


class Review(BaseModel):
    ProductId: str
    Id: str
    ContentLocale: str | None
    ReviewText: str | None


class Page(BaseModel):
    HasErrors: bool
    TotalResults: int = Field(ge=0)
    Offset: int = Field(ge=0)
    Results: list[Review] = Field(max_length=100)


def quota(headers=None):
    """Reserve before sending, reconcile with the provider even on errors."""
    cap = min(240, int(os.getenv("RAPIDAPI_MONTHLY_LIMIT") or 0))
    now = time.time()
    with engine.begin() as db:
        db.execute(insert(rapid_quota).values(id=HOST, used=0, reset_at=now+32*86400)
                   .on_conflict_do_nothing())
        row = db.execute(select(rapid_quota).where(rapid_quota.c.id == HOST).with_for_update()).one()
        used, reset = row.used, row.reset_at
        if headers is None:
            if now >= reset:
                used, reset = 0, now+32*86400
            if used >= cap:
                raise HTTPException(503, "Import disabled or request limit reached.")
            used += 1
        else:
            left = headers.get("X-RateLimit-Requests-Remaining")
            if left is not None:
                used = max(used, int(headers.get("X-RateLimit-Requests-Limit", 250)) - int(left))
            seconds = int(headers.get("X-RateLimit-Requests-Reset", 0))
            if seconds > 0:
                reset = now + seconds + 60
        db.execute(rapid_quota.update().where(rapid_quota.c.id == HOST).values(used=used, reset_at=reset))


def retry_delay(header):
    if not header:
        return 0
    try:
        return max(0, int(header))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(header).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError, AttributeError):
            return 0


def fetch(path, params):
    global next_request
    key = os.getenv("RAPIDAPI_KEY")
    if not key or os.getenv("RAPIDAPI_HOST", HOST) != HOST:
        raise HTTPException(503, "Import disabled or request limit reached.")
    target = "/" + path + "?" + urlencode(params)
    for attempt in range(3):
        wait = next_request - time.monotonic()
        if wait > 10:
            raise HTTPException(503, "Could not import product.")
        if wait > 0:
            time.sleep(wait)
        quota()
        next_request = time.monotonic() + uniform(1, 1.5)
        try:
            with closing(HTTPSConnection(HOST, timeout=15)) as connection:
                connection.request("GET", target, headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": HOST})
                response = connection.getresponse()
                if response.status != 200:
                    raise HTTPError(target, response.status, response.reason, response.headers, response)
                quota(response.headers)
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise ValueError()
                return json.loads(raw)
        except HTTPError as error:
            error.close()
            quota(error.headers)
            if error.code not in (429, 502, 503, 504):
                raise
            next_request = time.monotonic() + max(2**attempt, retry_delay(error.headers.get("Retry-After"))) + uniform(.1,.5)
            if attempt == 2:
                raise


def identify(url):
    parsed = urlsplit(url.strip())
    match = re.fullmatch(r"/product/(?:[^/]+-)?(P[0-9]{1,12})/?", parsed.path, re.I)
    sku = parse_qs(parsed.query).get("skuId", [None])[0]
    if (parsed.scheme != "https" or parsed.netloc.lower() not in ("www.sephora.com", "sephora.com")
            or not match or (sku and not re.fullmatch(r"[0-9]{4,12}", sku))):
        raise HTTPException(422, "Use a US Sephora product link.")
    return match[1].upper(), sku


def download(pid, sku, progress=None):
    params = {"productId": pid}
    if sku:
        params["skuId"] = sku
    card = Card.model_validate(fetch("product-details", params))
    v = card.currentSku
    if card.productId != pid or (sku and v.skuId != sku):
        raise HTTPException(422, "Product unavailable.")
    price = (v.salePrice or v.listPrice).replace(",", "").strip()
    if not re.fullmatch(r"\$[0-9]+(?:\.[0-9]{1,2})?", price) or float(price[1:]) <= 0:
        raise HTTPException(422, "Product unavailable.")
    lines = re.split(r"<br\s*/?>|</p>|\n", html.unescape(v.ingredientDesc or ""), flags=re.I)
    ingredients = max((re.sub("<[^>]+>", "", line).strip() for line in lines), key=lambda x:x.count(","))
    size = parse_size_ml(v.size or "")
    texts = {}
    offset = 0
    for _ in range(240):
        payload = fetch("product-reviews", dict(productId=pid, offset=offset, limit=100))
        page = Page.model_validate(payload["data"])
        if page.HasErrors or page.Offset != offset:
            raise ValueError()
        for row in page.Results:
            text = (row.ReviewText or "").strip()
            if row.ProductId == pid and (row.ContentLocale or "").lower().startswith("en") and text and row.Id:
                texts[row.Id] = text
        offset += len(page.Results)
        if progress and page.TotalResults:
            progress(min(offset, page.TotalResults), page.TotalResults)
        if offset >= page.TotalResults:
            break
        if not page.Results:
            raise ValueError()
    else:
        raise HTTPException(422, "Too many reviews for a complete import.")
    return dict(name=card.productDetails.displayName, brand=v.brandName, price=float(price[1:]),
                ml=None if pd.isna(size) else size, ingredients=ingredients,
                category=card.parentCategory.displayName), list(texts.values())


def cached(pid, sku, model, progress=None):
    key = f"{model['model_version']}:{pid}:{sku or 'default'}"
    with engine.connect() as db:
        hit = db.scalar(select(rapid_cache.c.data).where(rapid_cache.c.id == key,
                                                         rapid_cache.c.expires > time.time()))
    if hit:
        return hit["item"], hit["stats"]
    item, texts = download(pid, sku, progress)
    stats = None
    if len(texts) >= 10:
        stats = aggregate(model, pd.DataFrame({"product_id": "live", "review_text": texts})).get("live")
    if not stats:
        raise HTTPException(422, "A verdict requires at least 10 usable English reviews.")
    values = dict(expires=time.time()+86400, data=dict(item=item, stats=stats))
    with engine.begin() as db:
        db.execute(insert(rapid_cache).values(id=key, **values).on_conflict_do_update(
            index_elements=["id"], set_=values))
    return item, stats


def prepare(url, owner, model, progress=None):
    try:
        pid, sku = identify(url)
        with network:
            item, stats = cached(pid, sku, model, progress)
    except (OSError, TransportError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "Could not import product.") from None
    token = secrets.token_urlsafe(24)
    with lock:
        if len(imports) >= 100:
            imports.pop(next(iter(imports)))
        imports[token] = (owner, time.monotonic() + 900, stats, item["name"], item["brand"])
    categories = {
        "Face Wash & Cleansers": "cleansers", "Moisturizers": "moisturizers",
        "Face Serums": "face_serums", "Toners": "toners", "Face Oils": "face_oils",
        "Face Masks": "face_masks", "Eye Creams & Treatments": "eye_treatments",
        "Face Sunscreen": "sunscreens", "Facial Peels": "exfoliators",
    }
    return dict(item, token=token, count=int(stats["usable"]), suggested=categories.get(item["category"]))


def resolve(token, owner, name, brand):
    with lock:
        entry = imports.get(token)
    if not entry or entry[0] != owner or entry[1] < time.monotonic() or entry[3:] != (name, brand):
        raise HTTPException(422, "Import expired. Load the link again.")
    return entry[2]
