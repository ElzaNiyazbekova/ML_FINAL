# HypeDecoder v3.1 | Skincare model comparison

## Decision

Use the strict unified **LogisticRegression** model for a pre-review estimate. The historical cart verdict still requires reviews and popularity. The binary positive class combines Mixed and Overhyped, so a positive result alone cannot establish overhype. The [three-class experiment](model_evaluation_v2.md) keeps the distinction.

## Coverage and review thresholds

All 2,140 skincare IDs remain in the output. The frozen evaluation uses the same 1,472 IDs and folds for each training setting. The own-cohort column evaluates every eligible product at that threshold. Both columns show pooled out-of-fold macro F1 for balanced logistic regression.

|   reviews |   eligible |   worth_it |   mixed_or_overhyped |   frozen_F1 |   own_F1 |
|----------:|-----------:|-----------:|---------------------:|------------:|---------:|
|        10 |       1472 |        498 |                  974 |      0.6362 |   0.6362 |
|         5 |       1519 |        526 |                  993 |      0.6372 |   0.6423 |
|         1 |       1572 |        571 |                 1001 |      0.6328 |   0.6429 |

Changing the minimum from ten to five reviews changes frozen macro F1 by +0.0010. Keep ten as the primary rule. One rating can determine the whole review component for a one-review product. These comparisons measure sensitivity to weaker evidence. They do not establish a statistically reliable gain.

### Remaining exclusions (568)

Each product appears once, with zero reviews taking priority over a formula issue. Products marked `low_reviews_only` have a usable formula but lack a supported category or reference. See [detailed reasons](exclusions_v3.csv).

| group                         |   products |
|:------------------------------|-----------:|
| category_or_peer_gap          |        316 |
| formula_issue_only            |        169 |
| no_reviews                    |         39 |
| low_reviews_only              |         23 |
| low_reviews_and_formula_issue |         21 |

No ratings, formulas or categories were inferred. The baseline exclusion reason stays in `exclusion_reason`. Use `exclusion_expanded` for the expanded cohort. The v3 reference restores repeated observations from eligible v2 products. All original popularity and score percentiles must replay before adding rows. Exact ties get their average rank, intermediate values use linear interpolation and values beyond the range get 0 or 100.

## Unified candidates on the strict cohort

| model             |   macro_f1 |   cv_mean_f1 |   cv_std_f1 |   accuracy |   balanced_acc |   roc_auc |   average_precision |
|:------------------|-----------:|-------------:|------------:|-----------:|---------------:|----------:|--------------------:|
| logreg            |     0.6362 |       0.6362 |      0.0072 |     0.659  |         0.6456 |    0.6932 |              0.8076 |
| rf                |     0.6131 |       0.6131 |      0.0141 |     0.6671 |         0.6101 |    0.6635 |              0.7935 |
| svm               |     0.611  |       0.6108 |      0.0283 |     0.6386 |         0.617  |    0.673  |              0.7902 |
| lgbm              |     0.5862 |       0.586  |      0.0223 |     0.6148 |         0.5917 |    0.6308 |              0.7693 |
| logreg_no_inci    |     0.5674 |       0.5666 |      0.0325 |     0.5856 |         0.5799 |    0.5959 |              0.736  |
| xgb               |     0.5596 |       0.5588 |      0.0194 |     0.6807 |         0.5708 |    0.6616 |              0.7955 |
| logreg_unweighted |     0.5576 |       0.5573 |      0.0275 |     0.6827 |         0.5704 |    0.6915 |              0.806  |
| dummy             |     0.3982 |       0.3979 |      0.0083 |     0.6617 |         0.5    |    0.5    |              0.6617 |

The majority baseline shows how accuracy can reward always predicting the larger class. Macro F1 weights each verdict equally. The linear models use sparse ingredient indicators. Trees provide a comparison for nonlinear interactions. Against the same logistic regression without INCI token features, adding tokens changed pooled macro F1 by +0.0688. Both versions retain ingredient count. Balanced weights changed macro F1 by +0.0786 versus the unweighted model.

[All threshold metrics](threshold_metrics_v3.csv) include the fitted controls, confusion counts and both evaluation populations. Average precision summarizes the precision–recall curve.

## Grouped nested validation

Five frozen outer folds keep product families and identical formulas together. For each held-out fold, the remaining four folds select the unified algorithm and the best algorithm per supported category. A specialist is used only when its inner macro F1 beats the unified model on that category. Ties use the unified route. Eligibility requires 60 strict products, all five folds and at least five independent groups per class. Smaller categories use the unified fallback. All preprocessing is fitted inside training partitions.

The selected unified algorithms across the five outer folds were logreg in 3 folds, svm in 2 folds. The nested unified score measures the whole selection procedure. The fixed logistic regression score above measures one algorithm on all five folds.

For pooled ROC and precision–recall curves, each selected algorithm's scores are mapped to a common probability scale by logistic regression on inner out-of-fold predictions. Confusion counts and F1 use the original class decisions. The candidate table uses each algorithm's original ranking scores.

| model                     |    n |   macro_f1 |   cv_mean_f1 |   cv_std_f1 |   accuracy |   roc_auc |   average_precision |   tp |   tn |   fp |   fn |
|:--------------------------|-----:|-----------:|-------------:|------------:|-----------:|----------:|--------------------:|-----:|-----:|-----:|-----:|
| Unified                   | 1472 |     0.6183 |       0.6183 |      0.0237 |     0.6433 |    0.6774 |              0.7986 |  662 |  285 |  213 |  312 |
| Hybrid                    | 1472 |     0.6031 |       0.6029 |      0.0102 |     0.6318 |    0.6488 |              0.7753 |  663 |  267 |  231 |  311 |
| Unified, matched          | 1315 |     0.6174 |       0.6172 |      0.0276 |     0.6456 |    0.6799 |              0.8037 |  603 |  246 |  195 |  271 |
| Separate, matched         | 1315 |     0.5869 |       0.5855 |      0.0182 |     0.6327 |    0.5993 |              0.7229 |  635 |  197 |  244 |  239 |
| Hybrid, matched           | 1315 |     0.6    |       0.5992 |      0.0133 |     0.6327 |    0.6472 |              0.7782 |  604 |  228 |  213 |  270 |
| Fixed logistic regression | 1472 |     0.6362 |       0.6362 |      0.0072 |     0.659  |    0.6932 |              0.8076 |  669 |  301 |  197 |  305 |

The fixed logistic regression row uses its own raw probability scores and does not select among algorithms. The matched rows compare the same IDs in the 8 categories with specialists. The full comparison includes fallback categories. [Full strategy metrics](strategy_metrics_v3.csv) include specificity and weighted F1.

| functional_category   |   n | status   |   uni_macro_f1 | sep_macro_f1   |   hybrid_macro_f1 |   specialist_folds |
|:----------------------|----:|:---------|---------------:|:---------------|------------------:|-------------------:|
| face_serums           | 334 | trained  |         0.5823 | 0.5896         |            0.5738 |                  3 |
| moisturizers          | 322 | trained  |         0.6198 | 0.5644         |            0.5926 |                  2 |
| cleansers             | 195 | trained  |         0.6516 | 0.6092         |            0.6075 |                  3 |
| eye_treatments        | 150 | trained  |         0.5868 | 0.5224         |            0.5515 |                  1 |
| face_masks            | 105 | trained  |         0.6244 | 0.5875         |            0.6196 |                  2 |
| sunscreens            |  80 | trained  |         0.6484 | 0.5879         |            0.6484 |                  0 |
| toners                |  67 | trained  |         0.63   | 0.5576         |            0.6171 |                  3 |
| face_oils             |  62 | trained  |         0.6605 | 0.724          |            0.724  |                  5 |
| mists_essences        |  54 | fallback |         0.6825 | —              |            0.6825 |                  0 |
| lip_treatments        |  53 | fallback |         0.5095 | —              |            0.5095 |                  0 |
| acne_treatments       |  28 | fallback |         0.6026 | —              |            0.6026 |                  0 |
| exfoliators           |  22 | fallback |         0.6239 | —              |            0.6239 |                  0 |

Specialist folds count how often a category was routed to its own classifier across the five outer folds. Final refitting uses all strict products after evaluation. The optional hybrid manifest selects cleansers, face_masks, face_oils, face_serums. Its routes can differ from individual outer folds.

### Per-class held-out results

| strategy                  | verdict            |   support |   precision |   recall |     f1 |
|:--------------------------|:-------------------|----------:|------------:|---------:|-------:|
| Unified                   | Worth it           |       498 |      0.4774 |   0.5723 | 0.5205 |
| Unified                   | Mixed or Overhyped |       974 |      0.7566 |   0.6797 | 0.7161 |
| Hybrid                    | Worth it           |       498 |      0.4619 |   0.5361 | 0.4963 |
| Hybrid                    | Mixed or Overhyped |       974 |      0.7416 |   0.6807 | 0.7099 |
| Unified, matched          | Worth it           |       441 |      0.4758 |   0.5578 | 0.5136 |
| Unified, matched          | Mixed or Overhyped |       874 |      0.7556 |   0.6899 | 0.7213 |
| Separate, matched         | Worth it           |       441 |      0.4518 |   0.4467 | 0.4493 |
| Separate, matched         | Mixed or Overhyped |       874 |      0.7224 |   0.7265 | 0.7245 |
| Hybrid, matched           | Worth it           |       441 |      0.4578 |   0.517  | 0.4856 |
| Hybrid, matched           | Mixed or Overhyped |       874 |      0.7393 |   0.6911 | 0.7144 |
| Fixed logistic regression | Worth it           |       498 |      0.4967 |   0.6044 | 0.5453 |
| Fixed logistic regression | Mixed or Overhyped |       974 |      0.7725 |   0.6869 | 0.7272 |

The nested unified strategy incorrectly flagged 213 Worth it products and called 312 Mixed or Overhyped products Worth it. A shopper could interpret the latter as a recommendation despite missing popularity and customer evidence.

## Reproduce and use

Run `python -m src.models.train_v3` from HypeDecoder after the v2 steps in the README. Seed 42. Python 3.13.9, scikit-learn 1.7.2, pandas 2.3.3, numpy 2.3.5, xgboost 3.4.1, lightgbm 4.7.0, joblib 1.5.2. The model settings live in `get_models()` in `src/models/train_v3.py`. The manifest stores the source snapshot digest, rubric version and category list. Only explicit mL or fluid-ounce sizes are used. Ambiguous sizes are imputed from training medians.

Synthetic request with one ingredient declaration and a USD price

```python
from src.models.predict import predict_skincare
print(predict_skincare(**{'price_usd': 32.0, 'functional_category': 'moisturizers', 'ingredients': 'Water, Glycerin, Squalane', 'size': '50 mL'}))
```

Expected offline output

```text
{'estimate': 'Mixed or Overhyped', 'model': 'logreg', 'model_version': 'v3.1', 'pre_review': True}
```

The nine [figures](figures/v3/) describe historical agreement with fixed catalog labels. The catalog reference is shared across folds. External evaluation and independent shopper judgments remain pending.
