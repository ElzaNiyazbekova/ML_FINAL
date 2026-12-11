# HypeDecoder

HypeDecoder compares the popularity of Sephora products with a score based on ingredients and customer reviews. The planned cart demo will show a **Worth it**, **Mixed**, or **Overhyped** verdict for each eligible product, explain the score, and suggest alternatives based on the user's budget and skin type.

## 1. Project objective

Assess whether a product's popularity on Sephora aligns with its ingredient and review scores. Compare products within the same category and price band to produce a verdict for the cart.

## 2. Dataset audit

**Status:** The main checks are complete in [notebooks/01_obs.ipynb](notebooks/01_obs.ipynb).

| Check | Result |
| --- | --- |
| Dataset size | Loaded all five review CSV files. The catalog contains 4,092 products and the review files contain 1,076,283 reviews. |
| Product uniqueness | All 4,092 product IDs are unique. There are no duplicate product rows. |
| Product and review matching | All review product IDs match the catalog. Of the catalog products, 2,101 have reviews and 1,991 have none. |
| Ingredients and price | 141 products have missing ingredient lists. The main price column, `price_usd`, has no missing values. |
| Review duplicates | Found 224 duplicate review rows when the original index column is excluded from the comparison. |
| Review ratings | All 1,076,283 ratings are numeric and within the 1–5 scale. The mean rating is 4.3002. |

To finish the audit, check whether `loves_count` is usable, measure how many reviews include a skin type, and count the products in each category that have usable ingredients, a price, a popularity measure, and valid reviews. Save the findings in `reports/dataset_audit.md` and the counts in `data/interim/dataset_audit.json`. Duplicate removal and table merging belong to Stage 3.


The input files are in `data/processed/`.

- `product_info.csv` contains product IDs, ingredients, prices, popularity counts, and categories.
- `reviews_0-250.csv`, `reviews_250-500.csv`, `reviews_500-750.csv`, `reviews_750-1250.csv`, and `reviews_1250-end.csv` contain review ratings, review text, skin type, and submission dates.
- `products.jsonl` is an additional product data source. Check that the IDs match and verify the source of any updated fields before joining it.
- `dataset-filter-summary.json` describes the earlier filtering pass, which preserved duplicate reviews and used the existing prices and ingredient lists.

## 3. Data cleaning and merging

| Action | File and purpose |
| --- | --- |
| Update | `src/preprocessing/cleaning.py` — validate types, missing values, and duplicates. |
| Update | `src/preprocessing/merge.py` — join on `product_id`. |
| Create | `notebooks/02_data_preparation.ipynb` — run the preparation functions and inspect the results. |
| Output | `data/interim/products_clean.csv` — one row per product. |
| Output | `data/interim/product_review_features.csv` — valid review count, mean rating, and available summaries by skin type. |

Standardize IDs, categories, numerical fields, and skin type values. Aggregate the cleaned reviews by `product_id`, then join the summaries to the catalog. Confirm that the result still has one row per product. Use a review count of zero and a missing mean rating for products without reviews. Keep the source CSV files as inputs for future runs.

## 4. Ingredient and review scoring

| Action | File and purpose |
| --- | --- |
| Update | `src/preprocessing/ingredients_parser.py` — parse ingredient lists and normalize INCI names. |
| Update | `src/features/tabular_features.py` — calculate ingredient features and numerical summaries. |
| If needed | `src/features/nlp_features.py` — extract features from review text. |
| Create | `docs/ingredient_scoring.md` — document category criteria, sources, formulas, and examples. |
| Output | `data/interim/ingredient_features.csv` — ingredient features and score for each product. |

Define scoring criteria for comparable products and record which criteria each product meets so the interface can explain its score. Ingredient lists show the declared ingredients. Concentrations and the effectiveness of the finished formulation are generally unknown.

Use a 0–100 scale for both scores. An initial review score is `review_score = 25 * (mean_rating - 1)`, where `mean_rating` is the mean of the cleaned ratings on the 1–5 scale. Use the audit results to choose and document a minimum review count.

## 5. Product Score, Hype Gap, and labels

| Action | File and purpose |
| --- | --- |
| Create | `docs/scoring_and_labels.md` — define the scales, popularity measure, price bands, minimum data coverage, and thresholds. |
| Update | `src/labeling/hype_gap.py` — calculate the final score, ranks, and gap. |
| Update | `src/labeling/weak_labels.py` — assign labels using the thresholds. |
| Output | `data/labeled/products_labeled.csv` — one row per product with scores, ranks, gap, and verdict. |

```text
Product Score = 0.70 × Ingredient Score + 0.30 × Review Score
Hype Gap      = Popularity Rank − Product Score Rank
```

Calculate ranks **within the same category and price band**. For the first version, use percentile ranks on a 0–100 scale, with higher values indicating greater popularity or a higher Product Score. Assign average ranks for ties. The historical catalog can use `loves_count` as a proxy for Sephora popularity. Record a comparable popularity measure and its observation date for fresh products. Mark records with missing inputs or too few comparable products as `insufficient_data`.

The thresholds below are **proposed starting values**. Check them on historical data and fix them before evaluating the fresh sample.

| Rule | Label | Interpretation |
| --- | --- | --- |
| `gap <= -20` | Worth it | The product ranks substantially higher by score than by popularity. |
| `-20 < gap < 20` | Mixed | The two ranks are close. |
| `gap >= 20` | Overhyped | The product ranks substantially higher by popularity than by score. |
| Insufficient data | No label | Store the reason in `label_status`. |

For example, an ingredient score of 80 and a review score of 60 yield a Product Score of 74. If the popularity rank is 90 and the Product Score rank is 60, the Hype Gap is +30, which gives **Overhyped** under the proposed rule. The score of 74 and its rank of 60 measure different things.

Explain the choice of the 70/30 weighting and report how often verdicts change under other weights or thresholds. The verdicts describe a product's relative standing within its comparison group.

## 6. Modeling and historical evaluation

| Action | File and purpose |
| --- | --- |
| Update | `src/models/train.py`, `src/models/evaluate.py`, and `src/models/predict.py` — train, compare, and run models. |
| Create | `notebooks/03_modeling.ipynb` — run reproducible experiments. |
| Output | `reports/model_evaluation.md` — report metrics, class distribution, confusion matrix, and limitations. |
| Output | `models/classifier.joblib` — save the selected model and its preprocessing pipeline. |

Compare a majority class baseline, logistic regression, and one additional model. Use stratified five-fold cross-validation if each class has enough examples. Keep one row per product and place variants of the same product in the same fold. Fit preprocessing within each training fold. Report macro F1 and recall by class.

The labels come from a rule, so model evaluation measures how well the available features reproduce that rule. Define the prediction use case and the features available at prediction time. Exclude the Hype Gap, both ranks, the Product Score, and direct inputs that would reveal the target. When all scoring inputs are available, the cart can calculate the verdict directly.

## 7. Fresh Sephora sample

| Action | File and purpose |
| --- | --- |
| Update | `src/data_collection/scraper_sephora.py` — collect fresh product data and map it to the common schema. |
| Input after collection | `data/raw/fresh_products_YYYY-MM-DD.csv` and `data/raw/fresh_reviews_YYYY-MM-DD.csv` — dated snapshots. |
| Output | `data/interim/fresh_products_scored.csv` — scores, rule-based labels, and model predictions. |
| Output | `reports/fresh_product_evaluation.md` — coverage, overlap with training data, and evaluation results. |

The diagram targets 500–1,000 currently popular products. Record the collection date, selection rules, and popularity source. Exclude products and variants that overlap with the training set when evaluating unseen products. Apply the fixed weights and thresholds using a comparable ranking reference. Report the metrics in the context of the popular-product sample. Agreement with the scoring rule measures transfer to fresh products. Independent validation of the verdicts requires separately collected assessments based on predefined criteria.

## 8. Cart and recommendations

| Action | File and purpose |
| --- | --- |
| Create | `app/main.py` — FastAPI application and `POST /cart/analyze` endpoint. |
| Create | `app/static/index.html`, `app/static/app.js`, and `app/static/styles.css` — cart form and results page. |
| Update | `src/recommender/similarity.py` — identify similar products in the same category. |
| Output | `data/processed/scored_catalog.csv` — prices, ingredients, scores, and verdicts for the API. |
| Create | `docs/demo_scenarios.md` — sample carts and expected results. |

The API accepts product IDs, quantities, a total budget, and skin type. It returns an explanation for each product, the cart total, and suggested replacements with an updated total. Compare normalized ingredient lists within the same category and account for the full cart budget. Show reviews for the selected skin type when coverage is sufficient. Display the price currency and observation date.

## 9. Final deliverables

| File | Content |
| --- | --- |
| `reports/final_report.md` → `reports/final_report.pdf` | Problem, source data, audit, scoring method, evaluation, demo, and limitations. |
| `reports/figures/*.png` | Data coverage, Hype Gap distribution, and model comparison charts. |
| `docs/presentation_outline.md` → `presentation/HypeDecoder.pptx` | Outline and slides for the final presentation. |
| `README.md` | Add the exact commands for data preparation, training, and launching the app once implemented. |
