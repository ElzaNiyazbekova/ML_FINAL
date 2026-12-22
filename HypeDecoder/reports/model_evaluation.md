# Model Evaluation Report (Stage 6B)

**The pre-review model is a modest predictor of the historical rule.** The linear SVM got 134 of 322 held-out products right (41.6%). Always predicting Mixed got 118 right (36.6%). The SVM gained 16 correct predictions overall and predicted all three verdicts. The majority baseline never identified Worth it or Overhyped. When all inputs are available, the cart can use the rule directly.

## Setup
- **Dataset:** 322 eligible historical Moisturizers (`label_status == "eligible"`).
- **Split:** 5-fold `StratifiedGroupKFold` (`303` distinct groups, `seed=42`) saved in `data/interim/cv_folds.csv`.
- **Features (`X`):** Normalized INCI tokens (`tokens_text`, exact token per ingredient via `TfidfVectorizer` with custom tokenizer) and `price_usd` (`SimpleImputer` + `StandardScaler`). `tertiary_category` is omitted because all 322 eligible rows are `Moisturizers`.
- **Excluded from `X`:** All review fields, `loves_count`, ranks, percentiles, component scores, `product_score`, `hype_gap`, `label_status`, `exclusion_reason`, `verdict`, and identifiers.
- **Label order:** `["Worth it", "Mixed", "Overhyped"]`.
- **Fit discipline:** Preprocessing (vocabulary, median imputation, scaling) is fit inside each training fold only.
- **Model selection note:** Historical CV is used strictly as a model selection estimate under a shared catalog reference (`rank_reference.json`). The fresh Sephora sample remains reserved outside this experiment for final external evaluation.

## Class balance and fold checks

The 322 eligible rows contain 105 Worth it (32.6%), 118 Mixed (36.6%) and 99 Overhyped (30.7%). The largest class is 1.19 times the size of the smallest. The 3,770 unsupported or incomplete rows are outside the classification task. They do not form a fourth class.

The 303 linked groups span 104, 115 and 95 distinct groups per class, respectively. A group can contain multiple verdicts. Every product appears once in validation. No recorded group or identical normalized formula crosses fold boundaries. All training and validation partitions contain every class.

| Fold | Train Worth it | Train Mixed | Train Overhyped | Held-out Worth it | Held-out Mixed | Held-out Overhyped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 86 | 92 | 78 | 19 | 26 | 21 |
| 1 | 82 | 97 | 83 | 23 | 21 | 16 |
| 2 | 81 | 91 | 85 | 24 | 27 | 14 |
| 3 | 89 | 94 | 70 | 16 | 24 | 29 |
| 4 | 82 | 98 | 80 | 23 | 20 | 19 |

**Day 8 limitation.** Matching exact formulas and simplified product names does not identify every product family. Two Origins Mega-Mushroom products, P443550 and P443549, shared 46 of 49 distinct ingredient names in their union but landed in folds 0 and 4. The formulas are similar, and the names describe different products. Keep the original comparison for reproducibility. Before claiming family-independent performance, review links like these and freeze a revised grouping policy. The separate brand holdout below tests a stricter scenario.

## Model Comparison (same 5 grouped folds)

| Model | Uses ingredients | Mean Macro F1 | Std | OOF Macro F1 | Accuracy | Macro Precision | Macro Recall |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `svm_with_inci` | Yes | 0.4153 | 0.0116 | 0.4175 | 0.4161 | 0.4212 | 0.4160 |
| `lgbm_with_inci` | Yes | 0.4126 | 0.0522 | 0.4132 | 0.4130 | 0.4123 | 0.4151 |
| `xgb_with_inci` | Yes | 0.3883 | 0.0266 | 0.3893 | 0.3882 | 0.3890 | 0.3921 |
| `logreg_with_inci` | Yes | 0.3800 | 0.0548 | 0.3849 | 0.3882 | 0.4006 | 0.3832 |
| `lgbm_price_only` | No | 0.3169 | 0.0253 | 0.3196 | 0.3230 | 0.3191 | 0.3204 |
| `xgb_price_only` | No | 0.3144 | 0.0270 | 0.3217 | 0.3261 | 0.3217 | 0.3224 |
| `logreg_price_only` | No | 0.2385 | 0.0198 | 0.2535 | 0.3509 | 0.3207 | 0.3263 |
| `svm_price_only` | No | 0.2311 | 0.0175 | 0.2467 | 0.3385 | 0.2952 | 0.3150 |
| `majority_dummy` | No | 0.1783 | 0.0120 | 0.1788 | 0.3665 | 0.1222 | 0.3333 |

**Effect of normalized ingredient features (mean macro F1):**
- `LinearSVC`: **`+0.1842`** (`0.2311` → `0.4153`)
- `LogisticRegression`: **`+0.1415`** (`0.2385` → `0.3800`)
- `LGBMClassifier`: **`+0.0957`** (`0.3169` → `0.4126`)
- `XGBClassifier`: **`+0.0739`** (`0.3144` → `0.3883`)

**Selected model.** LinearSVC with price and ingredient TF-IDF achieved the highest mean macro F1 (0.4153). LightGBM was close at 0.4126. The 0.0027 difference does not establish a reliable advantage. Linear models are a reasonable starting point for sparse ingredient vectors with relatively few training products. The tree models also test nonlinear effects. Exact settings are in [get_models](../src/models/evaluate.py).

Mean macro F1 averages five fold scores. The reported standard deviation uses those five scores with a population denominator. Pooled metrics combine all 322 predictions before computing the score. Each product contributes one prediction per model. Macro F1 gives the three verdicts equal weight.

## Held-out counts for the selected SVM

For each row, treat that verdict as positive and both others together as negative. TP counts correct calls, FP counts false alarms, FN counts missed cases and TN counts correct rejections. Each row covers the same 322 products. Do not sum the three rows to estimate the number of products.

| Verdict | Actual | Predicted | TP | FP | FN | TN | Precision | Recall | Specificity | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Worth it | 105 | 114 | 45 | 69 | 60 | 148 | 0.395 | 0.429 | 0.682 | 0.411 |
| Mixed | 118 | 123 | 49 | 74 | 69 | 130 | 0.398 | 0.415 | 0.637 | 0.407 |
| Overhyped | 99 | 85 | 40 | 45 | 59 | 178 | 0.471 | 0.404 | 0.798 | 0.435 |

Precision = TP / (TP + FP). Recall = TP / (TP + FN). Specificity = TN / (TN + FP). The [per-class CSV](per_class_metrics.csv) includes false positive and false negative rates for all nine models. Metrics with zero denominators are reported as zero. The three TP counts sum to 134 correct predictions, leaving 188 errors.

## Confusion Matrix

![Held-out confusion matrix for svm_with_inci](figures/confusion_matrix.png)

## Error Analysis & Borderline Mistakes

The five mistakes closest to the ±20 `hype_gap` cutoffs:

| product_id | product_name | price_usd | hype_gap | True verdict | Predicted |
| --- | --- | ---: | ---: | --- | --- |
| `P268700` | Hydro-Dynamic Ultimate Moisture | 83.0 | +20.13 | Overhyped | Mixed |
| `P453824` | Vital-E Antioxidant Recovery Cream | 75.0 | −20.13 | Worth it | Mixed |
| `P375534` | Ultra Repair Face Moisturizer | 28.0 | +20.45 | Overhyped | Mixed |
| `P500094` | Hydrating Oil-Free Gel Moisturizer | 25.0 | −20.45 | Worth it | Mixed |
| `P448563` | Clinique Smart Clinical MD Multi-Dimensional Age Transformer Revolumize | 74.0 | −19.46 | Mixed | Worth it |

The most frequent error was calling a Mixed product Worth it (44 cases). More seriously, the model called 25 rule-labeled Overhyped products Worth it. A shopper could treat that prediction as a recommendation despite the missing review and popularity evidence.

The SVM cannot see either customer ratings or Loves, both of which enter the rule. Also, 230 of the 322 products earned the same maximum ingredient score. Within each band, the relative order of those tied products depends on review means. These constraints make the prediction task difficult. The evaluation cannot isolate a single cause for each mistake.

## Can weighting or tuning help?

The following exploratory checks use the same historical products. The first five rows use the original outer folds. Balanced weights are computed from training labels only. Nested tuning tries 12 SVM configurations inside each training partition using three stratified group folds, C of 0.1, 1 or 10, default or balanced class weights, and a minimum document frequency of 1 or 3. Vocabulary, imputation and scaling are refit in every inner fold.

| Experiment | Mean macro F1 | Fold SD |
| --- | ---: | ---: |
| Logistic regression | 0.3800 | 0.0548 |
| Logistic regression, balanced | 0.4115 | 0.0523 |
| Original SVM | 0.4153 | 0.0116 |
| SVM, balanced | 0.4139 | 0.0365 |
| SVM, nested tuning | 0.4206 | 0.0509 |
| SVM, separate holdout of entire brands | 0.3671 | 0.0302 |

Balanced weighting helped logistic regression but slightly lowered SVM macro F1. The small class skew is unlikely to be the main constraint. Nested tuning improved mean F1 by 0.0053, with substantially more variation between folds. We retained the original SVM. These follow-up comparisons use the same historical data and need confirmation on unseen products.

The stricter check grouped all 87 brands, retaining any existing links. The change to 0.3671 suggests caution when predicting a new brand. It is a different split and cannot establish the effect of any individual product pair. More independent product families with valid review and popularity evidence could help future training. Keep the unseen benchmark separate and keep label inputs out of the predictors.

## Rule Agreement vs. Independent Validation
- The target labels (`Worth it`, `Mixed`, `Overhyped`) come from the Stage 5 rubric (`v1.1`). High or moderate macro F1 therefore measures **agreement with our rule** from pre-review features—not independent clinical or shopper-verified product quality.
- The historical CV labels share a single catalog reference (`rank_reference.json`). The fresh Sephora sample stays outside this experiment for the final unseen check.

## Saved Artifact
- **Path:** `models/classifier.joblib` (refit on all 322 eligible rows with `svm_with_inci`).
- **Stored metadata:** `feature_schema`, `label_order`, `seed=42`, `rubric_version`, `sklearn_version`, `pandas_version`, `python_version`, and `reference_note`.
- **Reload check:** Verified identical predictions before and after `joblib.load`.


## Reproduce the checks

Use the environment in `requirements.txt`. The tested implementation is under `src/models/`. Run [03_modeling.ipynb](../notebooks/03_modeling.ipynb) in order or run the commands below from the project directory. Training rebuilds the fold file. Evaluation writes the held-out predictions, per-class CSV and confusion matrix. Diagnostics writes separate predictions to `data/interim/model_diagnostics.csv`. The final command refits and saves the selected pipeline.

```bash
python3 -m src.models.train
python3 -m src.models.evaluate
python3 -m src.models.diagnostics
python3 -m src.models.predict svm_with_inci
```

The saved folds and all nine original prediction columns were reproduced exactly in a separate run. Each held-out SVM fold produced identical predictions before and after serialization. A new full-data fit also matched the existing saved pipeline on all 322 rows. That final comparison checks persistence only and contributes no validation metrics.
