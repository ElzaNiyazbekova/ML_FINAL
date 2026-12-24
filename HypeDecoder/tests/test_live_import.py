import unittest
from unittest.mock import patch

from fastapi import HTTPException

from src.demo_api import Product, load_model, predict
from src.live_import import prepare, download


class ImportTests(unittest.TestCase):
    url = "https://www.sephora.com/product/test-P999999999?skuId=123456"

    @patch("src.live_import.fetch")
    def test_import(self, fetch):
        pid = "P999999999"
        product = dict(id=pid, currency="USD", name="Example", brand={"name": "Example"},
                       skus=[dict(id="123456", size="30 ml", price=25, ingredients="Water, Glycerin")])
        reviews = [dict(id=str(i), productId=pid, text="Good cream " + str(i), locale="en_US")
                   for i in range(10)]
        fetch.side_effect = [
            dict(product=product),
            dict(productId=pid, reviews=reviews[:6], page=dict(hasMore=True, nextCursor="second")),
            dict(productId=pid, reviews=reviews[5:] + [dict(reviews[0], id="other", productId="P1")],
                 page=dict(hasMore=False)),
        ]
        item = prepare(self.url, "owner", load_model())
        self.assertEqual(item["count"], 10)
        self.assertEqual(item["ml"], 30)
        data = Product(import_token=item["token"], name=item["name"], brand=item["brand"],
                       ingredients=item["ingredients"], price_usd=item["price"], size_ml=item["ml"],
                       functional_category="moisturizers")
        self.assertEqual(predict(data, "owner")["details"]["review_count"], 10)
        with self.assertRaises(HTTPException):
            predict(data, "other")

    @patch("src.live_import.fetch")
    def test_reject_foreign_url(self, fetch):
        with self.assertRaises(HTTPException):
            download("https://www.sephora.com.example.org/product/test-P1234")
        fetch.assert_not_called()
