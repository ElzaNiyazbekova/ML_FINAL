import unittest
from unittest.mock import patch

from fastapi import HTTPException

from src.demo_api import Product, features, predict


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.product = Product(ingredients="Water, Glycerin, Squalane", price_usd=32,
                               functional_category="moisturizers", size_ml=50)

    def test_legacy_labels(self):
        from src.library_api import public_record
        old = "Mixed or Overhyped"
        record = public_record({"verdict": old, "details": {"classes": [{"label": old}]}})
        self.assertEqual(record["verdict"], "Overhyped")
        self.assertEqual(record["details"]["classes"][0]["label"], "Overhyped")

    def test_manual(self):
        row = features(self.product).iloc[0]
        self.assertEqual(row.tokens_text, "water || glycerin || squalane")
        self.assertEqual(row.price_per_ml, 0.64)

    def test_existing_tokens(self):
        self.product.tokens = ["water", "1,2-hexanediol"]
        self.assertEqual(features(self.product).iloc[0].ingredient_count, 2)

    def test_review_gate(self):
        for reviews in ([], ["Good"] * 9, ["Good"] * 9 + ["123"]):
            self.product.reviews = reviews
            with self.assertRaises(HTTPException) as error:
                predict(self.product)
            self.assertEqual(error.exception.status_code, 422)

    def test_archive_prediction(self):
        from src.demo_api import search_archive
        match, = search_archive("P456990")
        product = Product(archive_id=match["id"], name=match["name"], brand=match["brand"],
                          ingredients=match["ingredients"], price_usd=match["price"],
                          functional_category="face_serums")
        self.assertEqual(predict(product)["details"]["review_count"], 35)
        product.name = "Different product"
        with self.assertRaises(HTTPException):
            predict(product)

    def test_manual_v6(self):
        self.product.reviews = ["Great moisturizer", "I dislike it"] * 5
        result = predict(self.product)
        self.assertEqual(result["version"], "v6")
        self.assertEqual(result["details"]["review_count"], 10)
        self.assertIsNotNone(result["details"]["explanation"])

    @patch("src.demo_api.catalog", return_value={"sample": {"usable": 10, "negative_share": 0.4}})
    @patch("src.demo_api.load_model")
    def test_labels(self, load, cache):
        self.product.product_id = "sample"
        from unittest.mock import Mock
        pipeline = Mock(classes_=[0, 1])
        load.return_value = dict(supported_categories=["moisturizers"],
                                 feature_schema=["price_usd"], pipeline=pipeline,
                                 label_names={0: "Worth it", 1: "Mixed or Overhyped"},
                                 model_version="v6")
        for score, expected in [(0.49, "Worth it"), (0.5, "Overhyped")]:
            pipeline.predict_proba.return_value = [[1-score, score]]
            self.assertEqual(predict(self.product)["verdict"], expected)
        self.product.functional_category = "unknown"
        with self.assertRaises(HTTPException):
            predict(self.product)
