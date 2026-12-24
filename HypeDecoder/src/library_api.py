"""Guest-scoped storage until account sign-in is available."""
import secrets

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from src.store import details, engine, normalize, predictions, products, users, wishlist

router = APIRouter(prefix="/api")


def guest(response: Response, hype_guest: str | None = Cookie(None)):
    response.headers["Cache-Control"] = "no-store"
    with engine.begin() as db:
        if hype_guest and db.scalar(select(users.c.id).where(users.c.id == hype_guest)):
            return hype_guest
        key = secrets.token_urlsafe(32)
        db.execute(users.insert().values(id=key))
        response.set_cookie("hype_guest", key, httponly=True, samesite="strict",
                            max_age=31536000, path="/api")
        return key


@router.get("/products")
def search(q: str = Query("", max_length=150), limit: int = Query(8, ge=1, le=500),
           offset: int = Query(0, ge=0)):
    terms = list(filter(None, map(normalize, q.split())))
    filters = [products.c.search.contains(term) for term in terms]
    with engine.connect() as db:
        total = db.scalar(select(func.count()).select_from(products).where(*filters))
        items = db.scalars(select(products.c.data).where(*filters).order_by(
            products.c.id).limit(limit).offset(offset)).all() if terms else []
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
        return [dict(row) for row in db.execute(query.order_by(predictions.c.id.desc())).mappings()]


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
    return {"total": sum(counts.values()), "verdicts": counts}
