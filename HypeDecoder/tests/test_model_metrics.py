import unittest
import pandas as pd
from sklearn.metrics import multilabel_confusion_matrix

from src.models.evaluate import LABELS, per_class_metrics, validate_folds


class EvaluationTests(unittest.TestCase):
    def test_one_vs_rest(self):
        truth = [LABELS[i] for i in [0, 0, 1, 1, 2, 2, 2]]
        predicted = [LABELS[i] for i in [0, 1, 1, 1, 1, 0, 1]]
        table = per_class_metrics(truth, predicted)
        reference = multilabel_confusion_matrix(truth, predicted, labels=LABELS)
        self.assertEqual(list(table["class"]), LABELS)
        for row, cm in zip(table.itertuples(), reference):
            self.assertEqual((row.TN, row.FP, row.FN, row.TP), tuple(cm.ravel()))
            self.assertEqual(row.TP + row.FN, row.support)
            self.assertAlmostEqual(row.specificity + row.false_positive_rate, 1)
        self.assertEqual(table.iloc[2].precision, 0)
        self.assertEqual(table.iloc[2].F1, 0)

    def test_missing_prediction_is_rejected(self):
        with self.assertRaises(ValueError):
            per_class_metrics(LABELS, [None, *LABELS[1:]])

    def test_saved_fold_checks(self):
        df = pd.DataFrame({"product_id": range(15), "verdict": LABELS * 5})
        folds = df.assign(fold=df.product_id // 3, group_id=df.product_id, seed=42, n_splits=5)
        validate_folds(df, folds)
        with self.assertRaisesRegex(ValueError, "cover"):
            validate_folds(df, folds.iloc[:-1])
        folds.loc[4, "group_id"] = 0
        with self.assertRaisesRegex(ValueError, "crosses"):
            validate_folds(df, folds)
