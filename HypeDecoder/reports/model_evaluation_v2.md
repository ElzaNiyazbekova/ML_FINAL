# Multi-category evaluation | v2.1 models, frozen v2.0 labels

## Setup & Leakage Controls
- **Eligible labeled rows:** 1472 across 12 functional skincare categories (up from 322 Moisturizers in `v1.1`, **+1,150 products**).
- **Validation split:** 5-fold `StratifiedGroupKFold` (`1405` distinct formula/family groups, `seed=42`), saved in `data/interim/cv_folds_v2.csv`. Zero group overlap across folds.
- **Pre-review features (`X`):** `tokens_text, price_usd, functional_category, ingredient_count, size_ml, price_per_ml`.
- **Excluded:** customer ratings, review counts, `loves_count`, ingredient/rubric scores, `review_score`, `product_score`, percentiles, `hype_gap`, verdicts, IDs, and product/brand names.
- **Fit discipline:** imputation, scaling, one-hot encoding, and INCI `TfidfVectorizer` vocabulary are fit inside each training fold only.

## 3-Class Unified Model Comparison (`Worth it`, `Mixed`, `Overhyped`)

| model            | uses_inci   |   mean_macro_f1 |   std_macro_f1 |   oof_macro_f1 |   weighted_f1 |   accuracy |   balanced_acc |   macro_precision |   macro_recall |
|:-----------------|:------------|----------------:|---------------:|---------------:|--------------:|-----------:|---------------:|------------------:|---------------:|
| logreg_with_inci | True        |          0.469  |         0.0291 |         0.4687 |        0.4707 |     0.4755 |         0.473  |            0.4677 |         0.473  |
| svm_with_inci    | True        |          0.4683 |         0.0277 |         0.4684 |        0.4702 |     0.4721 |         0.4701 |            0.4684 |         0.4701 |
| xgb_with_inci    | True        |          0.4499 |         0.0089 |         0.4498 |        0.4517 |     0.4579 |         0.4553 |            0.4484 |         0.4553 |
| rf_with_inci     | True        |          0.4411 |         0.0263 |         0.4418 |        0.4445 |     0.4613 |         0.4574 |            0.4448 |         0.4574 |
| lgbm_with_inci   | True        |          0.436  |         0.0205 |         0.4357 |        0.4375 |     0.4416 |         0.4393 |            0.4342 |         0.4393 |
| rf_no_inci       | False       |          0.4046 |         0.0259 |         0.405  |        0.4066 |     0.411  |         0.409  |            0.4055 |         0.409  |
| lgbm_no_inci     | False       |          0.3991 |         0.0182 |         0.3995 |        0.4011 |     0.4035 |         0.4017 |            0.3993 |         0.4017 |
| xgb_no_inci      | False       |          0.3979 |         0.0175 |         0.398  |        0.4    |     0.4056 |         0.4031 |            0.3969 |         0.4031 |
| logreg_no_inci   | False       |          0.3709 |         0.037  |         0.3708 |        0.3731 |     0.3865 |         0.3834 |            0.3702 |         0.3834 |
| svm_no_inci      | False       |          0.3671 |         0.0341 |         0.3674 |        0.3701 |     0.392  |         0.3881 |            0.3705 |         0.3881 |
| majority_dummy   | False       |          0.1642 |         0.0064 |         0.2565 |        0.2606 |     0.3268 |         0.3216 |            0.2163 |         0.3216 |

**Best 3-class model:** `logreg_with_inci` (mean macro F1 **0.4690 ± 0.0291**, OOF **0.4687**).

### Held-out results by verdict

|           |   precision |   recall |   f1-score |   support |
|:----------|------------:|---------:|-----------:|----------:|
| Worth it  |      0.4875 |   0.5502 |     0.517  |       498 |
| Mixed     |      0.3797 |   0.3158 |     0.3448 |       475 |
| Overhyped |      0.5359 |   0.5531 |     0.5444 |       499 |

The most frequent error was predicting Worth it for a Mixed product (177 cases). The model called 111 Overhyped products Worth it. This could lead a shopper to mistake a pre-review estimate for a recommendation.

## Binary Unified Model Comparison (`0 = Worth it`, `1 = Mixed or Overhyped`)

| model            | uses_inci   |   mean_macro_f1 |   std_macro_f1 |   accuracy |   balanced_acc |   precision |   recall |   f1_pos |   weighted_f1 |   roc_auc |   pr_auc |   tp |   tn |   fp |   fn |   specificity |    fpr |    fnr |
|:-----------------|:------------|----------------:|---------------:|-----------:|---------------:|------------:|---------:|---------:|--------------:|----------:|---------:|-----:|-----:|-----:|-----:|--------------:|-------:|-------:|
| logreg_with_inci | True        |          0.6362 |         0.0072 |     0.659  |         0.6456 |      0.7725 |   0.6869 |   0.7272 |        0.6656 |    0.6932 |   0.8076 |  669 |  301 |  197 |  305 |        0.6044 | 0.3956 | 0.3131 |
| rf_with_inci     | True        |          0.6156 |         0.012  |     0.6753 |         0.6123 |      0.7305 |   0.807  |   0.7668 |        0.6648 |    0.6647 |   0.7931 |  786 |  208 |  290 |  188 |        0.4177 | 0.5823 | 0.193  |
| svm_with_inci    | True        |          0.6108 |         0.0283 |     0.6386 |         0.617  |      0.7483 |   0.6838 |   0.7146 |        0.6445 |    0.673  |   0.7902 |  666 |  274 |  224 |  308 |        0.5502 | 0.4498 | 0.3162 |
| lgbm_with_inci   | True        |          0.5866 |         0.0258 |     0.6114 |         0.594  |      0.7337 |   0.6478 |   0.6881 |        0.6193 |    0.6343 |   0.768  |  631 |  269 |  229 |  343 |        0.5402 | 0.4598 | 0.3522 |
| rf_no_inci       | False       |          0.5717 |         0.0224 |     0.6005 |         0.577  |      0.7193 |   0.6499 |   0.6828 |        0.6076 |    0.603  |   0.7548 |  633 |  251 |  247 |  341 |        0.504  | 0.496  | 0.3501 |
| logreg_no_inci   | False       |          0.5666 |         0.0325 |     0.5856 |         0.5799 |      0.7275 |   0.5975 |   0.6561 |        0.5961 |    0.5959 |   0.736  |  582 |  280 |  218 |  392 |        0.5622 | 0.4378 | 0.4025 |
| svm_no_inci      | False       |          0.5643 |         0.029  |     0.5836 |         0.5774 |      0.7253 |   0.5965 |   0.6546 |        0.5941 |    0.594  |   0.7346 |  581 |  278 |  220 |  393 |        0.5582 | 0.4418 | 0.4035 |
| lgbm_no_inci     | False       |          0.5594 |         0.0193 |     0.5761 |         0.5732 |      0.7232 |   0.5821 |   0.6451 |        0.5871 |    0.6098 |   0.7592 |  567 |  281 |  217 |  407 |        0.5643 | 0.4357 | 0.4179 |
| xgb_with_inci    | True        |          0.5588 |         0.0194 |     0.6807 |         0.5708 |      0.6984 |   0.9107 |   0.7906 |        0.6343 |    0.6616 |   0.7955 |  887 |  115 |  383 |   87 |        0.2309 | 0.7691 | 0.0893 |
| xgb_no_inci      | False       |          0.4996 |         0.0188 |     0.6522 |         0.5291 |      0.6763 |   0.9097 |   0.7758 |        0.5892 |    0.6108 |   0.7613 |  886 |   74 |  424 |   88 |        0.1486 | 0.8514 | 0.0903 |
| majority_dummy   | False       |          0.3979 |         0.0083 |     0.6617 |         0.5    |      0.6617 |   1      |   0.7964 |        0.527  |    0.5    |   0.6617 |  974 |    0 |  498 |    0 |        0      | 1      | 0      |

**Best binary model:** `logreg_with_inci` (mean macro F1 **0.6362 ± 0.0072**, ROC-AUC **0.6932**, PR-AUC **0.8076**).

## Per-Category Held-Out Performance

| functional_category   |   n |   mc_macro_f1 |   mc_acc |   bin_macro_f1 |   bin_acc |
|:----------------------|----:|--------------:|---------:|---------------:|----------:|
| face_serums           | 334 |        0.4835 |   0.482  |         0.624  |    0.6557 |
| moisturizers          | 322 |        0.4517 |   0.4472 |         0.6334 |    0.6646 |
| cleansers             | 195 |        0.4711 |   0.4821 |         0.6407 |    0.6615 |
| eye_treatments        | 150 |        0.4293 |   0.4467 |         0.6122 |    0.6333 |
| face_masks            | 105 |        0.4981 |   0.5048 |         0.6288 |    0.6571 |
| sunscreens            |  80 |        0.3964 |   0.4125 |         0.6866 |    0.7125 |
| toners                |  67 |        0.5105 |   0.5522 |         0.6857 |    0.7015 |
| face_oils             |  62 |        0.4525 |   0.6129 |         0.6761 |    0.6774 |
| mists_essences        |  54 |        0.45   |   0.6111 |         0.6625 |    0.6667 |
| lip_treatments        |  53 |        0.442  |   0.4528 |         0.5213 |    0.6038 |
| acne_treatments       |  28 |        0.4117 |   0.3929 |         0.5692 |    0.5714 |
| exfoliators           |  22 |        0.2    |   0.2273 |         0.6071 |    0.6364 |

## Original `v1.1` vs. Expanded `v2.0`
- `v1.1` Moisturizers-only (`svm_with_inci`, n=322): OOF macro F1 **`0.4175`**
- `v2.0` Unified (`logreg_with_inci`, n=1,472 overall): OOF macro F1 **`0.4687`**
- `v2.0` Unified (`logreg_with_inci`) evaluated on the Moisturizers subset (n=322): OOF macro F1 **`0.4517`**

## Saved Artifacts
- `models/classifier_v2_multiclass.joblib` (`logreg_with_inci`, reload verified)
- `models/classifier_v2_binary.joblib` (`logreg_with_inci`, reload verified)
- Charts: `reports/figures/v2/01_*.png` through `11_*.png`

## Limitations
- Targets derive from category-specific rule-based rubrics (`v1.1` frozen for Moisturizers, `v2.0` for 11 added categories), so metrics measure **agreement with the rule** under a shared historical reference—not independent clinical or consumer-verified quality.
- Because pre-review features omit customer ratings and `loves_count`, borderline products near `±20` `hype_gap` remain inherently hard to separate.
- Smaller categories (`acne_treatments` n=28, `exfoliators` n=22) have noisier per-category scores.
- Fresh Sephora benchmark remains reserved outside this experiment.
