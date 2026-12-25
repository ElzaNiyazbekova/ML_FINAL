import os
import secrets
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.demo_api import app
from src.store import accounts, engine, predictions, users


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "requires local PostgreSQL")
class AccountTest(unittest.TestCase):
    def test_guest_upgrade_and_login(self):
        a, b = TestClient(app), TestClient(app)
        login = dict(email=secrets.token_hex(12)+"@example.com", password=secrets.token_hex(16))
        data = dict(**login, name="Tester", skin="dry", budget=37)
        try:
            key = a.post("/api/predict", json=dict(functional_category="moisturizers",
                         ingredients="Water, Glycerin", price_usd=20,
                         reviews=["Great moisturizer", "Too sticky"] * 5)).json()["id"]
            self.assertNotIn("reviews", a.get("/api/history").json()[0]["product"])
            snapshot = a.get("/api/history").json()[0]["product"]
            lookup = "/api/products?q=Custom+product"
            self.assertEqual(a.get(lookup).json()["items"][0]["id"], snapshot["product_id"])
            self.assertEqual(b.post("/api/predict", json=snapshot).status_code, 404)
            self.assertNotIn("catalog_status", a.post("/api/predict", json=snapshot).json())
            repeat = dict(snapshot, reviews=["Great moisturizer", "Too sticky"] * 5)
            del repeat["product_id"]
            self.assertEqual(a.post("/api/predict", json=repeat).json()["catalog_status"], "updated")
            self.assertEqual(len([r for r in a.get(lookup).json()["items"] if r["source"] == "My product"]), 1)
            a.put(f"/api/wishlist/{key}")
            guest = a.cookies.get("hype_guest")
            self.assertEqual(a.post("/api/auth/register", json=data).status_code, 201)
            self.assertEqual(a.get(lookup).json()["items"][0]["id"], snapshot["product_id"])
            self.assertEqual(a.get("/api/wishlist").json()[0]["id"], key)
            b.cookies.set("hype_guest", guest, path="/api")
            self.assertEqual(b.get("/api/history").json(), [])
            self.assertEqual(b.post("/api/auth/register", json=data).status_code, 409)
            token = a.cookies.get("hype_session")
            self.assertEqual(a.put("/api/auth/me", json=dict(name="New", skin="oily",
                                                             budget=20)).json()["skin"], "oily")
            a.post("/api/auth/logout")
            a.cookies.set("hype_session", token, path="/api")
            self.assertIsNone(a.get("/api/auth/me").json())
            self.assertEqual(a.get("/api/history").json(), [])
            self.assertEqual(a.put("/api/auth/me", json=dict(name="X")).status_code, 401)
            self.assertEqual(b.post("/api/auth/login", json={**login,"password":"wrong"}).status_code,401)
            self.assertEqual(b.post("/api/auth/login", json=login).json()["name"], "New")
            self.assertIn(key, [r["id"] for r in b.get("/api/history").json()])
        finally:
            with engine.begin() as db:
                owner = db.scalar(select(accounts.c.owner).where(accounts.c.email == login["email"]))
                ids = [owner, a.cookies.get("hype_guest")]
                db.execute(predictions.delete().where(predictions.c.owner.in_(ids)))
                db.execute(users.delete().where(users.c.id.in_(ids)))
            a.close()
            b.close()
