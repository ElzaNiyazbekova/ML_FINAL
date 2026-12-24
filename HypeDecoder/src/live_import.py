"""Opt-in Sephora import for the local demo. Never request a user-supplied URL."""
import json
import os
import re
import secrets
import time
from threading import Lock
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler, Request

import pandas as pd
from fastapi import HTTPException

from src.preprocessing.model_inputs import parse_size_ml
from src.review_cache import aggregate

lock = Lock()
remaining = int(os.getenv("SOCIALFETCH_REQUEST_LIMIT") or 0)
imports = {}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(path, params):
    global remaining
    key = os.getenv("SOCIALFETCH_API_KEY")
    with lock:
        if not key or remaining <= 0:
            raise HTTPException(503, "Import disabled or request limit reached.")
        remaining -= 1
    req = Request("https://api.socialfetch.dev/v1/sephora/product" + path + "?" + urlencode(params),
                  headers={"x-api-key": key})
    with build_opener(NoRedirect).open(req, timeout=12) as response:
        return json.load(response)["data"]


def download(url):
    parsed = urlsplit(url.strip())
    match = re.fullmatch(r"/product/(?:[^/]+-)?(P[0-9]{1,12})/?", parsed.path, re.I)
    sku = parse_qs(parsed.query).get("skuId", [None])[0]
    if (parsed.scheme != "https" or parsed.netloc.lower() not in ("www.sephora.com", "sephora.com")
            or not match or (sku and not re.fullmatch(r"[0-9]{4,12}", sku))):
        raise HTTPException(422, "Use a US Sephora product link.")
    pid = match[1].upper()
    params = {"productId": pid}
    if sku:
        params["skuId"] = sku
    product = fetch("", params).get("product")
    if not product or product["id"] != pid or product["currency"] != "USD":
        raise HTTPException(422, "Product unavailable.")
    selected = sku or str(product["selectedSkuId"])
    variant = next((v for v in product["skus"] if str(v["id"]) == selected), None)
    if not variant:
        raise HTTPException(422, "Product unavailable.")
    texts = {}
    params = {"productId": pid, "limit": 100}
    for _ in range(10):
        page = fetch("/reviews", params)
        if page["productId"] != pid:
            raise ValueError()
        for row in page["reviews"]:
            text = (row.get("text") or "").strip()
            if (row.get("productId") == pid and (row.get("locale") or "").lower().startswith("en")
                    and text and row.get("id")):
                texts[row["id"]] = text
        if not page["page"]["hasMore"]:
            break
        cursor = page["page"].get("nextCursor")
        if not cursor or cursor == params.get("cursor"):
            raise ValueError()
        params["cursor"] = cursor
    else:
        raise HTTPException(422, "Too many reviews for a complete import.")
    size = parse_size_ml(variant.get("size") or "")
    return dict(name=product["name"], brand=product["brand"]["name"], price=variant["price"],
                ml=None if pd.isna(size) else size, ingredients=variant.get("ingredients") or "",
                category=(product.get("category") or {}).get("name")), list(texts.values())


def prepare(url, owner, model):
    try:
        item, texts = download(url)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "Could not import product.") from None
    stats = None
    if len(texts) >= 10:
        stats = aggregate(model, pd.DataFrame({"product_id": "live", "review_text": texts})).get("live")
    if not stats:
        raise HTTPException(422, "A verdict requires at least 10 usable English reviews.")
    token = secrets.token_urlsafe(24)
    with lock:
        if len(imports) >= 100:
            imports.pop(next(iter(imports)))
        imports[token] = (owner, time.monotonic() + 900, stats, item["name"], item["brand"])
    return dict(item, token=token, count=int(stats["usable"]))


def resolve(token, owner, name, brand):
    with lock:
        entry = imports.get(token)
    if not entry or entry[0] != owner or entry[1] < time.monotonic() or entry[3:] != (name, brand):
        raise HTTPException(422, "Import expired. Load the link again.")
    return entry[2]
