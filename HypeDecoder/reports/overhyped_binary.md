# Binary pilot · Mixed or Overhyped versus Worth it

**Yes** includes 118 Mixed and 99 Overhyped products. **No** includes 105 Worth it products. The alternative model does not change the three historical verdicts, the scoring rules or the original classifier. Its positive class cannot identify Overhyped alone.

## Where the 4,092 products went

![The full catalog and the moisturizer filters](figures/catalog_to_pilot.png)

All products remain in `data/labeled/products_labeled.csv`. The current rubric only supports moisturizers. None of the 1,952 Makeup products has individual reviews in the supplied files. Among 1,754 other skincare products, 1,724 have individual reviews, 1,607 have at least ten, and 1,466 also have usable ingredient lists.

The plan identifies face serums and face wash or cleansers as potential extensions. In this snapshot, 334 serums and 195 cleansers pass the formula and review checks. These 529 are candidates. A future version must justify category-specific criteria, recompute ranks within each category and price band, check group sizes and rebuild the grouped evaluation before including them. Using the moisturizer criteria for every category would change the meaning of the labels.

Of 386 moisturizers, 36 have fewer than ten valid reviews. Of the remaining 350, 28 have missing or unresolved formulas. All 322 eligible products take part in the binary experiment.

## Why the reference notebook has higher headline metrics

The supplied `sephora-products-analysis-and-recommendation.ipynb` predicts an individual reviewer's `is_recommended` flag. Its saved results show 312,401 training rows and 78,101 test rows. Of the test rows, 59,541 were positive. Always recommending gives 76.24% accuracy and 0.865 positive-class F1.

In the saved XGBoost output, accuracy was 79.52%, positive-class F1 was 0.88, macro F1 was 0.64 and negative-class recall was 0.28. The tuned result reports 0.29 negative-class recall. The 0.876 tuning score uses binary F1. It cannot be compared directly with three-class macro F1.

The reference uses a stratified review-row split, so reviews of the same product can appear on both sides. It fits frequency encoding before splitting. Its top three plotted features are helpfulness, catalog rating and the difference between positive and negative feedback. The merge retains the catalog rating because it selects only review columns absent from the product table, plus the product ID. These signals are unavailable for HypeDecoder's pre-review task. The comparison uses the supplied notebook's recorded outputs, without running it or assuming the effect of any one difference.

## Experimental design

We retained the five original group folds, exact ingredient tokens and USD price. We tested package size and price per listed ounce on 319 products with ounce values. The three missing sizes were imputed inside each training split. Listed ounces are a packaging descriptor and can refer to weight or volume. The XGBoost search used 20 randomized configurations inside three grouped inner folds per outer training split, optimizing macro F1. This keeps the outer validation products out of tuning. The original product-family matching limitations still apply.

[All 13 model configurations](overhyped_metrics.csv) use the same 322 held-out products. We selected by mean fold macro F1. Accuracy and both class F1 values below pool all held-out predictions.

| Model | Mean macro F1 | Fold SD | Accuracy | Yes F1 | No F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Always Yes | 0.4009 | 0.0207 | 67.39% | 0.8052 | 0.0000 |
| Linear SVM | 0.5576 | 0.0583 | 67.39% | 0.7835 | 0.3396 |
| Balanced linear SVM | 0.5735 | 0.0245 | 63.35% | 0.7318 | 0.4216 |
| Tuned XGBoost with size | 0.5534 | 0.0488 | 61.80% | 0.7223 | 0.3881 |

![Binary comparison and held-out confusion matrix](figures/overhyped_binary.png)

The balanced SVM correctly flagged 79 Mixed and 82 Overhyped products. It missed 56 positives, flagged 62 Worth it products incorrectly and correctly identified 43 Worth it products. It improves macro F1 over always saying Yes, but loses accuracy. Its result is an exploratory historical selection estimate. No external evaluation has been run.

## Reproduction

With the labeled catalog and saved folds available locally, run `python3 -m src.models.overhyped` from HypeDecoder. Then open [03b_overhyped.ipynb](../notebooks/03b_overhyped.ipynb) for the charts and error counts. The notebook also supports retraining. Predictions and search parameters are stored locally under `data/interim/` with the prefix `overhyped_`. The refitted binary pipeline is `models/overhyped_binary.joblib`. The original three-class artifact remains `models/classifier.joblib`.
