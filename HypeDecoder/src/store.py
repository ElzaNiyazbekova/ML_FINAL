"""PostgreSQL storage and explicit local snapshot import."""
import os
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (JSON, Column, DateTime, Float, ForeignKey, Integer, MetaData,
                        String, Table, URL, create_engine, func)
from sqlalchemy.dialects.postgresql import insert

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
engine = create_engine(os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg", username="hype", password=os.getenv("POSTGRES_PASSWORD"),
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "55432")), database="hypedecoder"), pool_pre_ping=True)

metadata = MetaData()
rapid_quota = Table("rapid_quota", metadata,
                    Column("id", String, primary_key=True),
                    Column("used", Integer, nullable=False),
                    Column("reset_at", Float, nullable=False))
rapid_cache = Table("rapid_cache", metadata,
                    Column("id", String, primary_key=True),
                    Column("expires", Float, nullable=False),
                    Column("data", JSON, nullable=False))
users = Table("users", metadata, Column("id", String, primary_key=True))
accounts = Table("accounts", metadata,
                 Column("owner", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
                 Column("email", String, unique=True, nullable=False),
                 Column("name", String, nullable=False),
                 Column("password_hash", String, nullable=False),
                 Column("skin", String, nullable=False),
                 Column("budget", Float, nullable=False))
sessions = Table("sessions", metadata,
                 Column("digest", String, primary_key=True),
                 Column("owner", ForeignKey("accounts.owner", ondelete="CASCADE"), nullable=False),
                 Column("expires", DateTime(timezone=True), nullable=False))
products = Table("products", metadata,
                 Column("id", String, primary_key=True),
                 Column("search", String, nullable=False),
                 Column("data", JSON, nullable=False))
# Older databases also contain external snapshots. Keep those rows out of the app.
active_product = products.c.data["source"].as_string() == "Sephora"

personal = Table("personal_products", metadata,
                 Column("owner", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
                 Column("identity", String, primary_key=True),
                 Column("id", String, unique=True, nullable=False),
                 Column("search", String, nullable=False),
                 Column("data", JSON, nullable=False),
                 Column("signals", JSON, nullable=False))

predictions = Table("predictions", metadata,
                    Column("id", Integer, primary_key=True),
                    Column("owner", ForeignKey("users.id"), index=True, nullable=False),
                    Column("product", JSON, nullable=False),
                    Column("verdict", String, nullable=False),
                    Column("version", String, nullable=False),
                    Column("created", DateTime(timezone=True), server_default=func.now()))
details = Table("prediction_details", metadata,
                Column("prediction_id", ForeignKey("predictions.id", ondelete="CASCADE"),
                       primary_key=True),
                Column("data", JSON, nullable=False))
wishlist = Table("wishlist", metadata,
                 Column("prediction_id", ForeignKey("predictions.id", ondelete="CASCADE"),
                        primary_key=True),
                 Column("created", DateTime(timezone=True), server_default=func.now()))


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if c.isalnum())


def import_products(items):
    rows = [dict(id=p["id"], search=normalize(p["brand"] + p["name"]), data=p)
            for p in items]
    if not rows:
        raise SystemExit("No snapshots found. Existing data unchanged.")
    statement = insert(products)
    with engine.begin() as db:
        db.execute(statement.on_conflict_do_update(
            index_elements=["id"], set_={"data": statement.excluded.data,
                                         "search": statement.excluded.search}), rows)
    print(f"Imported {len(rows)} products")


if __name__ == "__main__":
    from src.product_snapshot import build
    metadata.create_all(engine)
    import_products(build())
