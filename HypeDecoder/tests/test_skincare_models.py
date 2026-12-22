"""Regression checks for skincare evidence, split isolation and portable models."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd

from src.labeling.coverage_v3 import coverage, interp_percentile, price_band, recover
from src.models import train_v3
from src.models.predict import predict_skincare
from src.preprocessing.model_inputs import FEATURES, add_features, parse_size_ml


class SkincareChecks(unittest.TestCase):
    def test_mass_multipacks_and_fractions_are_not_volume(self):
        for size in [
            None,
            "5 oz/ 14 g",
            ".7 oz/ 20 g",
            "1/2 oz",
            "2 x 30 ml",
            "1 oz",
            "0 ml",
            "30 ml + 5 ml",
        ]:
            with self.subTest(size=size):
                self.assertTrue(np.isnan(parse_size_ml(size)))

    def test_explicit_volume(self):
        self.assertEqual(parse_size_ml("1.7 oz/50 mL"), 50)
        self.assertEqual(parse_size_ml("1 oz / 30 mL"), 30)
        self.assertAlmostEqual(parse_size_ml(".7 fl. oz"), 0.7 * 29.5735295625)
        self.assertEqual(parse_size_ml(".5 mL"), 0.5)

    def test_average_ties_and_interpolation(self):
        values = [1, 1, 2, 4, 4]
        actual = interp_percentile([0, 1, 2, 3, 4, 5], values)
        np.testing.assert_allclose(actual, [0, 12.5, 50, 68.75, 87.5, 100])
        with self.assertRaises(ValueError):
            interp_percentile(1, [1, 1, 1])

    def test_band_boundaries(self):
        self.assertEqual(price_band({"strategy": "fixed_30_60"}, 30), "30_to_under_60")
        self.assertEqual(price_band({"strategy": "fixed_30_60"}, 60), "60_plus")
        self.assertEqual(price_band({"strategy": "tertiles", "cutpoints": [10, 20]}, 20), "q3_high")
        self.assertEqual(price_band({"strategy": "median_split", "median": 30}, 30), "high_half")

    def test_missing_popularity_never_becomes_mixed(self):
        row = pd.Series(dict(mean_rating=4.0, ingredient_score=50, loves_count=np.nan, price_usd=30))
        self.assertIsNone(recover(row, {}))

    def test_coverage_includes_low_reviews_without_category(self):
        rows = pd.DataFrame(
            dict(
                product_id=["a", "b", "c", "d"],
                primary_category="Skincare",
                secondary_category="example",
                tertiary_category=None,
                functional_category=[None, "toners", "toners", None],
                review_count=[2, 0, 8, 21],
                parse_status=["ok", "missing", "ok", "ok"],
                label_status="insufficient_data",
                exclusion_reason="example",
                verdict=None,
                target_binary=None,
            )
        )
        cov = coverage(rows)
        self.assertEqual(cov.low_review_candidate.tolist(), [0, 0, 1, 0])
        self.assertEqual(
            cov.evidence_issue.tolist(), ["low_reviews_only", "no_reviews", "low_reviews_only", ""]
        )
        self.assertEqual(cov.coverage_group.iloc[-1], "category_or_peer_gap")

    def test_cross_fold_bridge_stops_training(self):
        # Third product shares a formula with A and a family with B.
        rows = pd.DataFrame(
            dict(
                product_id=["A", "B", "C"],
                target_strict=[0, 1, np.nan],
                target_expanded=[0, 1, 1],
                tokens_list=[["water"], ["oil"], ["water"]],
                brand_name="Brand",
                product_name=["one", "two", "two mini"],
            )
        )
        frozen = pd.DataFrame(
            dict(product_id=["A", "B"], target_binary=[0, 1], fold=[0, 1], group_id=["a", "b"])
        )
        with patch.object(train_v3.pd, "read_csv", return_value=frozen):
            with self.assertRaisesRegex(ValueError, "multiple frozen folds"):
                train_v3.assign_folds(rows)

    def test_hybrid_decision_uses_inner_predictions(self):
        inner = pd.DataFrame(dict(functional_category=["toners"] * 4, target_strict=[0, 0, 1, 1]))
        local = inner.copy()
        for name in train_v3.get_models():
            inner["pred_" + name] = [1, 1, 1, 1]
            local["pred_" + name] = [1, 1, 1, 1]
        inner["pred_logreg"] = [0, 1, 1, 1]
        local["pred_svm"] = [0, 0, 1, 1]
        best, routes = train_v3.choose_routes(inner, local)
        self.assertEqual((best, routes["toners"]["winner"]), ("logreg", "separate"))
        local["pred_svm"] = inner.pred_logreg
        self.assertEqual(train_v3.choose_routes(inner, local)[1]["toners"]["winner"], "unified")

    def test_serialized_tokenizer_in_another_interpreter(self):
        frame = add_features(
            pd.DataFrame(
                {
                    "price_usd": [10, 12, 30, 45, 25],
                    "size": "20 ml",
                    "functional_category": "moisturizers",
                    "tokens_list": [["water"], ["water"], ["oil"], ["oil"], ["water", "oil"]],
                }
            )
        )
        pipe = train_v3.make_pipeline(train_v3.get_models()["logreg"])
        pipe.fit(frame[FEATURES].iloc[:4], [0, 0, 1, 1])
        unseen = frame[FEATURES].iloc[4:]
        expected = int(pipe.predict(unseen)[0])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.joblib"
            joblib.dump((pipe, unseen), path)
            code = "import joblib,sys; p,row=joblib.load(sys.argv[1]); print(int(p.predict(row)[0]))"
            actual = subprocess.check_output(
                [sys.executable, "-B", "-c", code, str(path)], cwd=train_v3.ROOT, text=True
            )
        self.assertEqual(int(actual), expected)

    def test_ambiguous_input_is_withheld(self):
        with self.assertRaises(ValueError):
            predict_skincare(20, "toners", json.dumps(["Water, Glycerin", "Oil, Water"]))
