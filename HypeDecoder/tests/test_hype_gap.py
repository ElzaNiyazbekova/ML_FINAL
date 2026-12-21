import unittest

import pandas as pd

from src.features.tabular_features import review_component
from src.labeling.hype_gap import gap, product_score, rank_products


class TestC6(unittest.TestCase):
    def test_weighted_score(self):
        review, reason = review_component(10, 4)
        self.assertIsNone(reason)
        self.assertEqual(review, 75)
        self.assertEqual(product_score(80, review), 78.5)

    def test_gap_direction(self):
        self.assertEqual(gap(90, 60), 30)

    def setUp(self):
        self.products = pd.DataFrame({
            "product_id": range(60), "tertiary_category": "Moisturizers",
            "price_usd": [29.99] * 20 + [30] * 20 + [60] * 20,
            "loves_count": [0, 0, *range(2, 20)] * 3,
            "ingredient_score": 80, "review_score": list(range(20)) * 3,
        })

    def test_boundaries_and_ties(self):
        ranked, stats = rank_products(self.products)
        self.assertEqual(stats["size"].tolist(), [20, 20, 20])
        self.assertEqual(stats.loves_count_tied_products.tolist(), [2, 2, 2])
        self.assertAlmostEqual(ranked.popularity_percentile[0], 50 / 19)
        self.assertEqual(ranked.score_percentile[0], 0)
        self.assertEqual(ranked.score_percentile[19], 100)

    def test_skip_without_merging(self):
        self.products.loc[0, "review_score"] = None
        self.products.loc[20:39, "loves_count"] = 1
        ranked, _ = rank_products(self.products)
        self.assertEqual(ranked.rank_status[0], "missing_component")
        self.assertEqual(ranked.rank_status[1], "too_small")
        self.assertEqual(ranked.rank_status[20], "no_variation")
        self.assertEqual(ranked.hype_gap.count(), 20)

    def test_missing_inputs(self):
        for col in ["price_usd", "loves_count"]:
            with self.assertRaisesRegex(ValueError, col):
                rank_products(self.products.assign(**{col: float("nan")}))
