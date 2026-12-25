import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import select

from src import live_import as api
from src.demo_api import Product, load_model, predict


class ImportTests(unittest.TestCase):
    url = "https://www.sephora.com/product/test-P999999999?skuId=123456"

    @patch("src.live_import.fetch")
    def test_import(self, fetch):
        pid = "P999999999"
        card = dict(productId=pid, productDetails={"displayName": "Example"},
                    parentCategory={"displayName": "Moisturizers"},
                    currentSku=dict(skuId="123456", size="30 ml", listPrice="$25.00",
                                    brandName="Example", ingredientDesc="Highlights<br>Water, Glycerin"))
        reviews = [dict(Id=str(i), ProductId=pid, ReviewText="Good cream " + str(i),
                        ContentLocale="en_US") for i in range(10)]
        fetch.side_effect = [
            card, dict(data=dict(HasErrors=False, TotalResults=12, Offset=0, Results=reviews[:6])),
            dict(data=dict(HasErrors=False, TotalResults=12, Offset=6,
                           Results=reviews[5:] + [dict(reviews[0], Id="other", ProductId="P1")]))]
        steps = []
        item, texts = api.download(*api.identify(self.url), lambda n, total: steps.append((n, total)))
        self.assertEqual(steps, [(6, 12), (12, 12)])
        self.assertEqual(len(texts), 10)
        self.assertEqual(item["ml"], 30)
        self.assertEqual(item["ingredients"], "Water, Glycerin")
        self.assertEqual(fetch.call_args.args[1]["offset"], 6)
        with patch.object(api, "cached", return_value=(item, dict(usable=10, negative_share=.5,
                mean_positive_score=.5, score_spread=.3, log_review_count=2.4))):
            info = api.prepare(self.url, "owner", load_model())
        data = Product(import_token=info["token"], name=item["name"], brand=item["brand"],
                       ingredients=item["ingredients"], price_usd=item["price"], size_ml=item["ml"],
                       functional_category="moisturizers")
        self.assertEqual(predict(data, "owner")["details"]["review_count"], 10)
        with self.assertRaises(HTTPException):
            predict(data, "other")

    def test_reject_foreign_url(self):
        with self.assertRaises(HTTPException):
            api.identify("https://www.sephora.com.example.org/product/test-P1234")

    @patch.object(api, "fetch", return_value={})
    def test_invalid_page(self, fetch):
        with self.assertRaises(ValueError):
            api.download("P123", None)


@patch.dict(os.environ, RAPIDAPI_KEY="test", RAPIDAPI_HOST=api.HOST)
@patch.object(api, "next_request", 0)
@patch.object(api, "quota")
@patch.object(api, "HTTPSConnection")
class TransportTests(unittest.TestCase):
    def test_retry_after(self, connect, quota):
        from unittest.mock import MagicMock
        denied = MagicMock(status=429, headers={"Retry-After": "4"})
        valid = MagicMock(status=200)
        valid.read.return_value = b'{}'
        connect.return_value.getresponse.side_effect = [denied, valid]
        with patch.object(api.time, "sleep") as sleep:
            self.assertEqual(api.fetch("product-details", {}), {})
            self.assertGreater(sleep.call_args.args[0], 3.9)
        self.assertEqual(connect.call_count, 2)

    def test_no_retry_on_forbidden(self, connect, quota):
        connect.return_value.getresponse.return_value.status = 403
        with self.assertRaises(api.HTTPError):
            api.fetch("product-details", {})
        connect.assert_called_once()


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "requires PostgreSQL")
class QuotaTests(unittest.TestCase):
    def test_cap_and_reset(self):
        with patch.object(api, "HOST", "test.invalid"), patch.dict(os.environ, RAPIDAPI_MONTHLY_LIMIT="2"):
            try:
                api.quota()
                api.quota({"X-RateLimit-Requests-Remaining": "248"})
                with self.assertRaises(HTTPException):
                    api.quota()
                with api.engine.begin() as db:
                    db.execute(api.rapid_quota.update().where(api.rapid_quota.c.id == api.HOST).values(reset_at=0))
                api.quota()
            finally:
                with api.engine.begin() as db:
                    db.execute(api.rapid_quota.delete().where(api.rapid_quota.c.id == api.HOST))


class ImportProgressTests(unittest.TestCase):
    def test_stream(self):
        import json
        from fastapi.testclient import TestClient
        from src.demo_api import app, guest

        def run(url, owner, model, progress):
            progress(100, 150)
            progress(150, 150)
            return {"count": 133}

        with patch.dict(app.dependency_overrides, {guest: lambda: "test"}), patch.object(
                api, "prepare", side_effect=run), patch("src.demo_api.load_model"):
            response = TestClient(app).post("/api/import/sephora?stream=true", json={"url": "test"})
        self.assertEqual([json.loads(line) for line in response.iter_lines()], [
            {"loaded": 100, "total": 150}, {"loaded": 150, "total": 150}, {"result": {"count": 133}}])
