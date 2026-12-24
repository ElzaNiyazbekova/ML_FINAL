"""Run against an initialized local database with RUN_DB_TESTS=1."""
import os
import unittest

from fastapi.testclient import TestClient

from src.demo_api import app
from src.store import engine, predictions, users


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "requires PostgreSQL snapshots")
class LibraryTest(unittest.TestCase):
    def test_guest_scope(self):
        a, b = TestClient(app), TestClient(app)
        try:
            self.assertEqual(a.get("/api/products?q=cosrx").json()["total"], 0)
            missing = a.get("/api/products?q=Algae+Peptide+Regenerative").json()["items"][0]
            self.assertEqual(missing["review_count"], 0)
            item = next(p for p in a.get("/api/products?q=algenist").json()["items"] if p["review_count"])

            data = dict(name=item["name"], brand=item["brand"], tokens=item["tokens"],
                        ingredients=item["ingredients"], functional_category=item["category"],
                        price_usd=item["price"], size_ml=item["ml"])
            self.assertEqual(a.post("/api/predict", json=dict(data, product_id=missing["id"])).status_code, 422)
            data["product_id"] = item["id"]
            result = a.post("/api/predict", json=data).json()
            self.assertEqual(result["version"], "v6")
            self.assertEqual(result["details"]["review_count"], item["review_count"])
            key = result["id"]
            self.assertEqual(a.get("/api/history").json()[0]["version"], result["version"])
            details = result["details"]
            self.assertEqual(a.get("/api/history").json()[0]["details"], details)
            self.assertAlmostEqual(sum(c["probability"] for c in details["classes"]), 1)
            from math import exp
            explanation = details["explanation"]
            score = explanation["baseline"] + sum(f["value"] for f in explanation["factors"])
            self.assertAlmostEqual(1/(1+exp(-score)), details["classes"][1]["probability"])
            snapshot = a.get("/api/history").json()[0]["product"]
            self.assertEqual(snapshot["tokens"], item["tokens"])
            replay = a.post("/api/predict", json=snapshot).json()
            self.assertNotEqual(replay["id"], key)
            self.assertEqual(replay["verdict"], result["verdict"])
            batch = "/api/history/batch"
            ids = [key, replay["id"]]
            self.assertEqual(a.post(batch, json=dict(action="delete", ids=[])).status_code, 422)
            self.assertEqual(b.post(batch, json=dict(action="save", ids=ids)).status_code, 404)
            for _ in range(2):
                self.assertEqual(a.post(batch, json=dict(action="save", ids=ids)).status_code, 204)
            self.assertEqual(len(a.get("/api/wishlist").json()), 2)
            other = b.post("/api/predict", json=data).json()["id"]
            mixed = [key, other]
            self.assertEqual(a.post(batch, json=dict(action="delete", ids=mixed)).status_code, 404)
            self.assertEqual(len(a.get("/api/history").json()), 2)
            self.assertEqual(len(b.get("/api/history").json()), 1)
            self.assertEqual(a.post(batch, json=dict(action="delete", ids=ids)).status_code, 204)
            self.assertEqual(a.get("/api/wishlist").json(), [])
            self.assertEqual(a.get("/api/history").json(), [])
            key = a.post("/api/predict", json=data).json()["id"]
            path = f"/api/wishlist/{key}"
            self.assertEqual(b.put(path).status_code, 404)
            for _ in range(2):
                self.assertEqual(a.put(path).status_code, 204)
            self.assertEqual(len(a.get("/api/wishlist").json()), 1)
            self.assertEqual(a.delete(path).status_code, 204)
            self.assertEqual(a.get("/api/wishlist").json(), [])
            self.assertEqual(a.get("/api/stats").json()["total"], 1)
            self.assertEqual(b.delete(f"/api/history/{key}").status_code, 404)
            self.assertEqual(a.delete(f"/api/history/{key}").status_code, 204)
            self.assertEqual(a.get("/api/stats").json()["total"], 0)
        finally:
            with engine.begin() as db:
                for client in (a, b):
                    key = client.cookies.get("hype_guest")
                    db.execute(predictions.delete().where(predictions.c.owner == key))
                    db.execute(users.delete().where(users.c.id == key))
                    client.close()
