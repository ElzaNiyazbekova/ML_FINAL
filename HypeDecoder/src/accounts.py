"""Local accounts and opaque, revocable browser sessions."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from src.store import accounts, engine, personal, predictions, sessions, users

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex(32))
lifetime = timedelta(days=14)
public = (accounts.c.name, accounts.c.email, accounts.c.skin, accounts.c.budget)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=48, pattern=r"\S")
    skin: Literal["", "normal", "oily", "dry", "combination"] = ""
    budget: float = Field(default=50, ge=0, allow_inf_nan=False)


class Registration(Profile, Login):
    password: str = Field(min_length=12, max_length=256)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def cookie(request, response, name, value, seconds):
    response.set_cookie(name, value, httponly=True, samesite="strict", path="/api",
                        secure=request.url.scheme == "https", max_age=seconds)


def identity(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.method != "GET" and request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site request refused.")
    token = request.cookies.get("hype_session")
    if token:
        with engine.connect() as db:
            owner = db.scalar(select(sessions.c.owner).where(
                sessions.c.digest == digest(token), sessions.c.expires > func.now()))
        if not owner:
            response.delete_cookie("hype_session", path="/api")
        return owner


def existing_owner(request: Request, account=Depends(identity)):
    if account:
        return account
    key = request.cookies.get("hype_guest")
    if key:
        with engine.connect() as db:
            return db.scalar(select(users.c.id).outerjoin(accounts).where(
                users.c.id == key, accounts.c.owner.is_(None)))


def guest(request: Request, response: Response, owner=Depends(existing_owner)):
    if owner:
        return owner
    with engine.begin() as db:
        key = secrets.token_urlsafe(32)
        db.execute(users.insert().values(id=key))
        cookie(request, response, "hype_guest", key, 31536000)
        return key


def start(db, request, response, owner):
    token = secrets.token_urlsafe(32)
    db.execute(sessions.delete().where(sessions.c.expires <= func.now()))
    db.execute(sessions.insert().values(digest=digest(token), owner=owner,
                                       expires=datetime.now(timezone.utc) + lifetime))
    cookie(request, response, "hype_session", token, int(lifetime.total_seconds()))
    return dict(db.execute(select(*public).where(accounts.c.owner == owner)).mappings().one())


@router.get("/me")
def me(owner=Depends(identity)):
    if owner:
        with engine.connect() as db:
            return dict(db.execute(select(*public).where(accounts.c.owner == owner)).mappings().one())


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, response: Response,
             previous=Depends(guest), account=Depends(identity)):
    if account:
        raise HTTPException(409, "Sign out before registering.")
    owner = secrets.token_urlsafe(32)
    password = hasher.hash(data.password)
    with engine.begin() as db:
        db.execute(users.insert().values(id=owner))
        created = db.scalar(insert(accounts).values(
            owner=owner, email=data.email.lower(), password_hash=password,
            name=data.name.strip(), skin=data.skin, budget=data.budget
        ).on_conflict_do_nothing().returning(accounts.c.owner))
        if not created:
            raise HTTPException(409, "This email is already registered.")
        db.execute(personal.update().where(personal.c.owner == previous).values(owner=owner))
        db.execute(predictions.update().where(predictions.c.owner == previous).values(owner=owner))
        return start(db, request, response, owner)


@router.post("/login")
def login(data: Login, request: Request, response: Response, account=Depends(identity)):
    if account:
        raise HTTPException(409, "Already signed in.")
    with engine.connect() as db:
        row = db.execute(select(accounts.c.owner, accounts.c.password_hash).where(
            accounts.c.email == data.email.lower())).first()
    try:
        hasher.verify(row.password_hash if row else dummy, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Incorrect email or password.") from None
    if row is None:
        raise HTTPException(401, "Incorrect email or password.")
    with engine.begin() as db:
        return start(db, request, response, row.owner)


@router.put("/me")
def update(data: Profile, owner=Depends(identity)):
    if not owner:
        raise HTTPException(401, "Sign in again to save your profile.")
    with engine.begin() as db:
        return dict(db.execute(accounts.update().where(accounts.c.owner == owner).values(
            name=data.name.strip(), skin=data.skin, budget=data.budget
        ).returning(*public)).mappings().one())


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, owner=Depends(identity)):
    if owner:
        with engine.begin() as db:
            db.execute(sessions.delete().where(
                sessions.c.digest == digest(request.cookies["hype_session"])))
    response.delete_cookie("hype_session", path="/api")
