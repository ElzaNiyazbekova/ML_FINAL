import unittest
from unittest.mock import patch

from fastapi import HTTPException

from src.demo_api import Product, features, predict


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.product = Product(ingredients="Water, Glycerin, Squalane", price_usd=32,
                               functional_category="moisturizers", size_ml=50)

    def test_manual(self):
        row = features(self.product).iloc[0]
        self.assertEqual(row.tokens_text, "water || glycerin || squalane")
        self.assertEqual(row.price_per_ml, 0.64)

    def test_existing_tokens(self):
        self.product.tokens = ["water", "1,2-hexanediol"]
        self.assertEqual(features(self.product).iloc[0].ingredient_count, 2)

    @patch("src.demo_api.load_model")
    def test_labels(self, load):
        from unittest.mock import Mock
        pipeline = Mock(classes_=[0, 1])
        load.return_value = dict(supported_categories=["moisturizers"],
                                 feature_schema=["price_usd"], pipeline=pipeline,
                                 threshold=0.5, label_names=["Worth it", "Mixed or Overhyped"],
                                 model_version="v3.2")
        for score, expected in [(0.49, "Worth it"), (0.5, "Mixed or Overhyped")]:
            pipeline.predict_proba.return_value = [[1-score, score]]
            self.assertEqual(predict(self.product)["verdict"], expected)
        self.product.functional_category = "unknown"
        with self.assertRaises(HTTPException):
            predict(self.product)
