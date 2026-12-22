import unittest

import numpy as np
import pandas as pd

from src.models.overhyped import binary_metrics, binary_target, package_features


class OverhypedTests(unittest.TestCase):
    def test_mixed_and_overhyped_are_yes_and_unknown_is_rejected(self):
        y = binary_target(pd.Series(["Mixed", "Overhyped", "Worth it"]))
        self.assertEqual(y.tolist(), [1, 1, 0])
        for unknown in ["", "insufficient_data", None]:
            with self.assertRaises(ValueError):
                binary_target(pd.Series(["Mixed", unknown]))

    def test_no_unsafe_fields_and_no_unit_guess(self):
        products = pd.DataFrame({
            "price_usd": 30, "tokens_text": "water || glycerin",
            "size": [".5 oz/ 15 mL", "50 mL/ 1.69 oz", "30 g", None, "0 oz", "1 oz + 2 oz"],
            "verdict": "Mixed", "loves_count": 1, "review_count": 10,
        })
        X = package_features(products)
        self.assertEqual(list(X), ["price_usd", "tokens_text", "size_oz", "usd_per_listed_oz"])
        self.assertEqual(X.usd_per_listed_oz.iloc[0], 60)
        self.assertEqual(X.size_oz.iloc[1], 1.69)
        self.assertTrue(X.size_oz.iloc[2:].isna().all())
        self.assertFalse(np.isinf(X.usd_per_listed_oz).any())

    def test_positive_metrics(self):
        scores = binary_metrics([0, 1, 1, 0, 1], [0, 0, 1, 1, 0])
        self.assertEqual([scores[k] for k in ("TP", "FP", "FN", "TN")], [1, 1, 2, 1])
        self.assertAlmostEqual(scores["recall_yes"], 1 / 3)
        self.assertAlmostEqual(scores["precision_yes"], 0.5)

    def test_always_yes(self):
        scores = binary_metrics([0, 1, 1], [1, 1, 1])
        self.assertEqual(scores["specificity"], 0)
        self.assertEqual(scores["f1_no"], 0)
        self.assertAlmostEqual(scores["accuracy"], 2 / 3)
