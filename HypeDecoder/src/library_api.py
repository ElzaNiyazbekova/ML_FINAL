"""History and saved predictions for the current account or guest."""
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt

from src.accounts import guest
from src.review_cache import catalog

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from src.store import active_product, details, engine, normalize, predictions, products, wishlist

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
           offset: int = Query(0, ge=0),
           product_id: str | None = Query(None, pattern=r"^P[0-9]{1,12}$")):
    terms = list(filter(None, map(normalize, q.split())))
    filters = [active_product, *(products.c.search.contains(term) for term in terms)]
    if product_id:
        filters.append(products.c.id == product_id)
    with engine.connect() as db:
        total = db.scalar(select(func.count()).select_from(products).where(*filters))
        items = db.scalars(select(products.c.data).where(*filters).order_by(
            products.c.id).limit(limit).offset(offset)).all() if terms or product_id else []
    for item in items:
        item["historical"] = display_label(item.get("historical"))
        item["review_count"] = catalog().get(item["id"], {}).get("usable", 0)
    return {"total": total, "items": items}


def save_prediction(owner, item, result):
    with engine.begin() as db:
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
