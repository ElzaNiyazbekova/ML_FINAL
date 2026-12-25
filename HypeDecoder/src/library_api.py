"""History and saved predictions for the current account or guest."""
from typing import Literal
import json
from hashlib import sha256
from uuid import uuid4

from pydantic import BaseModel, Field, PositiveInt

from src.accounts import existing_owner, guest
from src.review_cache import catalog

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from src.store import active_product, details, engine, normalize, personal, predictions, products, wishlist

router = APIRouter(prefix="/api")


def display_label(label):
    return "Overhyped" if label in ("Mixed", "Mixed or Overhyped") else label


def public_record(row):
    record = dict(row)
    record["verdict"] = display_label(record["verdict"])
    if record.get("details"):
        for entry in record["details"].get("classes", []):
            entry["label"] = display_label(entry["label"])
    return record


@router.get("/products")
def search(q: str = Query("", max_length=150), limit: int = Query(8, ge=1, le=500),
           offset: int = Query(0, ge=0), owner: str | None = Depends(existing_owner)):
    terms = list(filter(None, map(normalize, q.split())))
    index = select(personal.c.id, personal.c.search, personal.c.data).where(
        personal.c.owner == owner).union_all(
        select(products.c.id, products.c.search, products.c.data).where(active_product)
    ).subquery()
    filters = [index.c.search.contains(term) for term in terms]
    with engine.connect() as db:
        total = db.scalar(select(func.count()).select_from(index).where(*filters))
        items = db.execute(select(index.c.id, index.c.data).where(*filters).order_by(
            index.c.id.startswith("user-").desc(), index.c.id).limit(limit).offset(offset)).all() if terms else []
    items = [dict(data, id=key) for key, data in items]
    for item in items:
        if item["id"].startswith("user-"):
            continue
        item["historical"] = display_label(item.get("historical"))
        item["review_count"] = catalog().get(item["id"], {}).get("usable", 0)
    return {"total": total, "items": items}


def save_prediction(owner, item, result, signals=None, imported=False):
    with engine.begin() as db:
        if signals:
            brand, name = item["brand"], item["name"]
            identity = json.dumps([normalize(brand), normalize(name), item.get("size_ml"),
                                   item["functional_category"], item["tokens"]])
            data = dict(name=name, brand=brand, category=item["functional_category"],
                        price=item["price_usd"], ml=item.get("size_ml"), tokens=item["tokens"],
                        ingredients=item["ingredients"], source="Sephora US" if imported else "My product",
                        ratings={}, review_count=int(signals["usable"]))
            new_id = "user-" + uuid4().hex
            values = dict(search=normalize(brand + name), data=data, signals=signals)
            stmt = insert(personal).values(owner=owner, identity=sha256(identity.encode()).hexdigest(), id=new_id, **values)
            item["product_id"] = db.scalar(stmt.on_conflict_do_update(
                index_elements=["owner", "identity"], set_=values).returning(personal.c.id))
            result["catalog_status"] = "added" if item["product_id"] == new_id else "updated"
        key = db.scalar(predictions.insert().values(
            owner=owner, product=item, verdict=result["verdict"],
            version=result["version"]).returning(predictions.c.id))
        db.execute(details.insert().values(prediction_id=key, data=result["details"]))
        return key


def records(owner, saved=False):
    query = select(predictions.c.id, predictions.c.product, predictions.c.created,
                   predictions.c.verdict, predictions.c.version, details.c.data.label("details"),
                   wishlist.c.prediction_id.is_not(None).label("saved")).select_from(
                       predictions.outerjoin(wishlist).outerjoin(details)).where(predictions.c.owner == owner)
    if saved:
        query = query.where(wishlist.c.prediction_id.is_not(None)).order_by(wishlist.c.created.desc())
    with engine.connect() as db:
        return [public_record(row) for row in db.execute(query.order_by(predictions.c.id.desc())).mappings()]


@router.get("/history")
def history(owner: str = Depends(guest)):
    return records(owner)


@router.get("/wishlist")
def favorites(owner: str = Depends(guest)):
    return records(owner, True)


def owned(key, owner):
    return (predictions.c.id == key) & (predictions.c.owner == owner)


@router.delete("/history/{key}", status_code=204)
def remove(key: int, owner: str = Depends(guest)):
    with engine.begin() as db:
        if not db.execute(predictions.delete().where(owned(key, owner))).rowcount:
            raise HTTPException(404, "Prediction not found")


@router.put("/wishlist/{key}", status_code=204)
def save(key: int, owner: str = Depends(guest)):
    with engine.begin() as db:
        if not db.scalar(select(predictions.c.id).where(owned(key, owner)).with_for_update()):
            raise HTTPException(404, "Prediction not found")
        db.execute(insert(wishlist).values(prediction_id=key).on_conflict_do_nothing())


@router.delete("/wishlist/{key}", status_code=204)
def unsave(key: int, owner: str = Depends(guest)):
    with engine.begin() as db:
        db.execute(wishlist.delete().where(wishlist.c.prediction_id.in_(
            select(predictions.c.id).where(owned(key, owner)))))


@router.get("/stats")
def stats(owner: str = Depends(guest)):
    with engine.connect() as db:
        counts = dict(db.execute(select(predictions.c.verdict, func.count()).where(
            predictions.c.owner == owner).group_by(predictions.c.verdict)).all())
    grouped = {}
    for label, count in counts.items():
        key = display_label(label)
        grouped[key] = grouped.get(key, 0) + count
    return {"total": sum(counts.values()), "verdicts": grouped}


class HistoryBatch(BaseModel):
    action: Literal["save", "delete"]
    ids: set[PositiveInt] = Field(min_length=1)


@router.post("/history/batch", status_code=204)
def batch(change: HistoryBatch, owner: str = Depends(guest)):
    target = (predictions.c.owner == owner) & predictions.c.id.in_(change.ids)
    with engine.begin() as db:
        keys = db.scalars(select(predictions.c.id).where(target).order_by(
            predictions.c.id).with_for_update()).all()
        if len(keys) != len(change.ids):
            raise HTTPException(404, "Selection changed. Refresh your diary.")
        if change.action == "delete":
            db.execute(predictions.delete().where(target))
        else:
            db.execute(insert(wishlist).on_conflict_do_nothing(),
                       [{"prediction_id": key} for key in keys])
