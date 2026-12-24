"""Synthetic tests for text processing, role matching and group separation."""
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.features.formula_patterns import family_patterns
from src.features.nlp_features import context_tokens, ingredient_roles, summarize_text, vectorize
from src.models.predict_nlp import predict_nlp
from src.models.train_nlp import cross_fit, metrics


class NLPChecks(unittest.TestCase):
    def test_negation_does_not_reverse_next_clause(self):
        self.assertEqual(context_tokens("I don’t love it, but it works."),
                         ["i", "do", "not", "neg_love", "neg_it", "it", "works"])
        self.assertGreater((vectorize(["I love it"]) != vectorize(["I do not love it"])).nnz, 0)

    def test_nested_predictions_never_use_outer_or_own_fold(self):
        # Each fake prediction encodes which rows the estimator saw.
        folds = np.arange(5)
        def fit(matrix, labels):
            mask = sum(2 ** int(i) for i in matrix[:, 0])
            class Model:
                def predict_proba(self, X):
                    return np.tile([0, mask / 32], (len(X), 1))
            return Model()

        with patch("src.models.train_nlp.fit_sentiment", side_effect=fit):
            oof, nested = cross_fit(folds[:, None], folds, np.array([0, 1, 0, 1, np.nan]))
        for i in folds:
            self.assertEqual(oof[i], nested[i][i])
            for j in folds:
                expected = sum(2 ** k for k in range(4) if k not in {i, j})
                self.assertEqual(int(nested[i][j] * 32), expected)

    def test_roles_can_depend_on_category(self):
        roles = ingredient_roles(["glycerin", "other"])
        self.assertIn("glycerin", roles["humectants"])
        frame = pd.DataFrame({"tokens_text": ["glycerin", "glycerin"],
                              "functional_category": ["moisturizers", "cleansers"]})
        a, b = family_patterns(frame)
        self.assertIn("moisturizers/humectants", a)
        self.assertIn("cleansers/humectants", b)
        self.assertNotIn("moisturizers/humectants", b)

    def test_no_product_mixing(self):
        summary = summarize_text(["A", "B", "A", "B"], [0.8, 0.2, 0.4, 0.1])
        self.assertEqual(summary.loc["A", "negative_share"], 0.5)
        self.assertEqual(summary.loc["B", "negative_share"], 1.0)
        reviews = pd.DataFrame({"product_id": ["A", "B"] * 6, "review_text": ["text"] * 12})
        with self.assertRaisesRegex(ValueError, "one product"):
            predict_nlp("A", 20, "toners", "Water, Glycerin", reviews)
        with self.assertRaisesRegex(ValueError, "ten nonblank"):
            predict_nlp("A", 20, "toners", "Water, Glycerin", reviews.iloc[::2])

    def test_v6_confusion_counts(self):
        labels = np.array([0, 0, 0, 1, 1, 1, 1])
        scores = np.array([0.1, 0.5, 0.3, 0.7, 0.8, 0.2, 0.9])
        row = metrics("test", labels, scores, np.array([0, 1, 1, 0, 1, 0, 1]))
        self.assertEqual([row[k] for k in ("tp", "tn", "fp", "fn")], [3, 2, 1, 1])
        self.assertEqual(row["accuracy"], round(5 / 7, 4))

    def test_ingredients_require_one_formula_and_a_positive_price(self):
        reviews = pd.DataFrame({"product_id": ["A"] * 10, "review_text": ["text"] * 10})
        with self.assertRaisesRegex(ValueError, "positive USD price"):
            predict_nlp("A", 0, "toners", "Water, Glycerin", reviews)
        with self.assertRaises(ValueError):
            predict_nlp("A", 20, "toners", '["Water, Glycerin", "Water, Squalane"]', reviews)

    def test_repeated_ingredient_does_not_inflate_role_count(self):
        frame = pd.DataFrame({"tokens_text": ["glycerin || glycerin", "glycerin"],
                              "functional_category": ["toners", "toners"]})
        a, b = family_patterns(frame)
        self.assertEqual(a, b)
