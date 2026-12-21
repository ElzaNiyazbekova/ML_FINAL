import unittest
from decimal import Decimal

from src.labeling.weak_labels import label, verdict


class TestWeakLabels(unittest.TestCase):
    def test_thresholds(self):
        for gap, expected in [("-20", "Worth it"), ("-19.99", "Mixed"),
                              ("0", "Mixed"), ("19.99", "Mixed"), ("20", "Overhyped"),
                              ("19.9999999999999999", "Mixed")]:
            with self.subTest(gap=gap):
                self.assertEqual(verdict(Decimal(gap)), expected)

    def test_missing_reviews(self):
        row = dict(ingredient_score="100", review_score="", review_count="0",
                   ingredient_exclusion="", review_exclusion="fewer_than_10_valid_reviews",
                   rank_status="missing_component", hype_gap="")
        self.assertEqual(label(row), ("", "insufficient_data", "fewer_than_10_valid_reviews"))
