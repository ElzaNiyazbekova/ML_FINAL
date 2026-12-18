# HypeDecoder

Does a Sephora product's popularity match what its ingredients and customer reviews suggest?

## 1. Project objective and current status

We want to compare products of the same type and price range. Our proposed method combines an ingredient score with customer ratings and compares the result with each product's popularity on Sephora. The planned cart will explain the verdict for each item and recommend alternatives within the shopper's budget.

**We have finished preparing the historical data. Our next task is to parse ingredient lists.** The two notebooks take us from 1,076,283 review rows to a catalog of 4,092 unique products. Every matched review belongs to Skincare. We plan to start with moisturizers because 345 have a nonblank ingredient field and at least ten valid reviews.

| Stage | Status | Where to start |
| --- | --- | --- |
| 2 · Audit | Main checks complete | [01_obs.ipynb](notebooks/01_obs.ipynb) shows coverage, missing values and duplicates. |
| 3 · Preparation | Complete in the notebook | [02_data_preparation.ipynb](notebooks/02_data_preparation.ipynb) cleans, aggregates and joins the data. |
| 4 · Ingredients and reviews | Next | Read `data/interim/products_merged.csv` and implement the [ingredient parser](src/preprocessing/ingredients_parser.py). |
| 5–9 · Labels, ML, fresh data, cart and defense | Planned | The remaining sections describe the proposed method and deliverables. |

### Start here on a new machine

Open the `HypeDecoder/` directory in VS Code. All paths below are relative to this directory. The datasets are excluded from Git, so a fresh clone contains only the directory structure under `data/`.

- **To start the ingredient parser**, get the team's `products_merged.csv` privately and place it in `data/interim/`. This one file contains the original ingredient text and the computed review summaries.
- **To reproduce the preparation**, get the six filtered CSVs listed under [Reproducing the preparation](#reproducing-the-preparation), then run both notebooks in order. Use the same historical snapshot on both machines. The collection scripts are for gathering or refreshing data and can be skipped here.

For the notebooks, use Python 3.11 with the following environment. Run these commands from `HypeDecoder/` on macOS or Linux.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install pandas==2.3.3 pyarrow==21.0.0 ipykernel
```

Select `.venv` as the notebook kernel in VS Code. The preparation functions currently live in the second notebook. The Python modules `cleaning.py` and `merge.py` are placeholders.

### Which columns should we use?

| Column in `products_merged.csv` | Meaning and intended use |
| --- | --- |
| `product_id` | Unique string used to join ingredient features and scores back to each product. |
| `ingredients` | Original ingredient field. It can contain several entries for different variants. |
| `tertiary_category`, `price_usd` | Product type and historical price used to form comparison groups. |
| `loves_count` | Catalog popularity measure. Zero is a valid count. |
| `review_count`, `mean_rating` | Calculated from the cleaned review rows. Use these for eligibility and review scoring. |
| `catalog_review_count`, `catalog_rating` | Values supplied by the original catalog. Keep these for comparison. |

A product can have a catalog rating and zero linked reviews. In that case, `mean_rating` stays empty and the product needs more evidence before it can receive a verdict.

## 2. Dataset audit

We loaded the product catalog and five review files, checked the product IDs, and compared the catalog's summary ratings with the availability of individual reviews. The [audit notebook](notebooks/01_obs.ipynb) contains the checks and results.

| Check | Finding |
| --- | --- |
| Product IDs | All 4,092 IDs were unique. Every review matched a catalog product. |
| Ingredients and prices | 141 products lacked an ingredient list. All 4,092 had a positive USD price. |
| Popularity | All `loves_count` values were nonnegative. They ranged from 0 to 1,401,068, with 33 products at zero. |
| Review ratings | All ratings were between 1 and 5. The mean before deduplication was 4.3002. |
| Duplicate reviews | We found 224 repeated rows after excluding the exported row index from the comparison. |
| Skin type | After deduplication, 966,602 reviews (89.83%) included a skin type. |

### Which products have enough review data?

We counted valid reviews per product after removing duplicates. The last column uses a preliminary screen requiring a nonblank ingredient field, a positive price, a nonnegative popularity count and at least ten valid reviews. Ingredient parsing will determine which formulas can be scored.

| Category | Catalog products | With individual reviews | Passing the preliminary screen |
| --- | ---: | ---: | ---: |
| Skincare | 2,140 | 2,101 | 1,896 |
| Makeup | 1,952 | 0 | 0 |
| **Total** | **4,092** | **2,101** | **1,896** |

The catalog includes summary ratings for 1,931 Makeup products. The five review files contain no individual reviews for those products, so we kept them in the catalog with their review evidence marked as missing.

## 3. Data cleaning and merging

The [preparation notebook](notebooks/02_data_preparation.ipynb) contains four functions. Run the cells in order to rebuild the tables.

1. **`clean_products()`** standardizes product IDs, categories and numeric fields. It preserves the original ingredients and renames the catalog rating and review count so we can distinguish them from our own calculations.
2. **`clean_reviews()`** removes duplicate rows across all five files, ignoring the exported index. It standardizes skin types, parses dates and flags invalid ratings, dates and unknown product IDs. Removing 224 duplicates left **1,076,059 reviews**.
3. **`aggregate_reviews()`** calculates counts and mean ratings by product, then by product and skin type. The 109,457 reviews with missing skin type contribute to the overall ratings and appear under `unknown` in the skin type breakdown.
4. **`merge_products_and_reviews()`** joins the overall summary to the catalog by `product_id`. A one-to-one left join keeps all 4,092 products. The 1,991 products without individual reviews have a zero review count and an empty mean.

We verified that every original product ID appears exactly once and that each review summary accounts for all 1,076,059 cleaned reviews. As a spot check, product `P107306` had 253 reviews with a mean of 4.0316 in both the cleaned rows and the product summary.

### Generated files

The preparation notebook writes these files to `data/interim/`. The datasets stay local and are excluded from Git.

| File | Rows | Contents |
| --- | ---: | --- |
| `products_clean.csv` | 4,092 | Cleaned catalog with original ingredients and validation flags |
| `reviews_clean.parquet` | 1,076,059 | Deduplicated reviews with normalized dates and skin types |
| `product_review_features.csv` | 2,101 | Review count and mean rating for each reviewed product |
| `reviews_by_skin_type.csv` | 9,744 | Review count and mean rating for each observed product and skin type combination |
| `products_merged.csv` | 4,092 | Complete catalog with review summaries, ready for Stage 4 |

### Reproducing the preparation

Use a Python environment with pandas, PyArrow and a Jupyter kernel. Place the filtered catalog `product_info.csv` and all five review files in `data/processed/`.

- `reviews_0-250.csv`
- `reviews_250-500.csv`
- `reviews_500-750.csv`
- `reviews_750-1250.csv`
- `reviews_1250-end.csv`

Run `notebooks/01_obs.ipynb` to inspect coverage, then run `notebooks/02_data_preparation.ipynb` from top to bottom to regenerate the five tables. The preparation notebook contains checks for the row counts in this historical snapshot.

## 4. Ingredient and review scoring (next step)

### 4A. Parse the ingredient lists

Start with `data/interim/products_merged.csv`. The first milestone is a table of normalized ingredients that both teammates can inspect.

1. Implement the parser in `src/preprocessing/ingredients_parser.py`. Decode list values safely, preserve the original text and keep possible variants separate.
2. Split on commas or semicolons outside parentheses and brackets. Preserve ingredient order, normalize spacing and case, and record any aliases we use.
3. Save `data/interim/ingredient_features.csv` with one row per `product_id`. Include the normalized tokens, ingredient count, parse status and a reason for missing or ambiguous entries.
4. Check that all 4,092 IDs appear exactly once. Review examples of a single formula, a missing list and a multi-entry list together. Record how many of the 345 candidate moisturizers have a usable formula.

### 4B. Agree on the scoring rules

**Suggested split for two people.** One teammate can implement the parser while the other drafts the moisturizer criteria and works through two examples by hand. Agree on the token format and how to treat ambiguous variants before combining the work.

| Decision | Proposed starting point |
| --- | --- |
| Ingredient score | Document the source, points and cap for each criterion. Save the matched criteria so we can explain the result. |
| Review score | Use `25 * (mean_rating - 1)` to map ratings from 1–5 to 0–100. |
| Minimum evidence | Start with ten valid reviews and a usable formula. Check how the cutoff changes coverage. |

Implement both scores in `src/features/tabular_features.py`. Join the ingredient features to the prepared catalog by `product_id` and save `data/interim/products_scored.csv`. Compare the code's output with the two hand calculations before assigning labels. Ingredient lists describe declared ingredients. Concentrations and clinical performance generally remain unknown.

## 5. Product Score, Hype Gap, and labels (planned)

| Action | File and purpose |
| --- | --- |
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

## 6. Modeling and historical evaluation (planned)

| Action | File and purpose |
| --- | --- |
| Update | `src/models/train.py`, `src/models/evaluate.py`, and `src/models/predict.py` — train, compare, and run models. |
| Create | `notebooks/03_modeling.ipynb` — run reproducible experiments. |
| Output | `reports/model_evaluation.md` — report metrics, class distribution, confusion matrix, and limitations. |
| Output | `models/classifier.joblib` — save the selected model and its preprocessing pipeline. |

Compare a majority class baseline, logistic regression, and one additional model. Use stratified five-fold cross-validation if each class has enough examples. Keep one row per product and place variants of the same product in the same fold. Fit preprocessing within each training fold. Report macro F1 and recall by class.

The labels come from a rule, so model evaluation measures how well the available features reproduce that rule. Define the prediction use case and the features available at prediction time. Exclude the Hype Gap, both ranks, the Product Score, and direct inputs that would reveal the target. When all scoring inputs are available, the cart can calculate the verdict directly.

## 7. Fresh Sephora sample (planned)

| Action | File and purpose |
| --- | --- |
| Update | `src/data_collection/scraper_sephora.py` — collect fresh product data and map it to the common schema. |
| Input after collection | `data/raw/fresh_products_YYYY-MM-DD.csv` and `data/raw/fresh_reviews_YYYY-MM-DD.csv` — dated snapshots. |
| Output | `data/interim/fresh_products_scored.csv` — scores, rule-based labels, and model predictions. |
| Output | `reports/fresh_product_evaluation.md` — coverage, overlap with training data, and evaluation results. |

We plan to collect 500–1,000 currently popular products. Record the collection date, selection rules, and popularity source. Exclude products and variants that overlap with the training set when evaluating unseen products. Apply the fixed weights and thresholds using a comparable ranking reference. Report the metrics in the context of the popular-product sample. Agreement with the scoring rule measures transfer to fresh products. Independent validation of the verdicts requires separately collected assessments based on predefined criteria.

## 8. Cart and recommendations (planned)

| Action | File and purpose |
| --- | --- |
| Create | `app/main.py` — FastAPI application and `POST /cart/analyze` endpoint. |
| Create | `app/static/index.html`, `app/static/app.js`, and `app/static/styles.css` — cart form and results page. |
| Update | `src/recommender/similarity.py` — identify similar products in the same category. |
| Output | `data/processed/scored_catalog.csv` — prices, ingredients, scores, and verdicts for the API. |

The planned API will accept product IDs, quantities, a total budget, and skin type. It will return an explanation for each product, the cart total, and suggested replacements with an updated total. Compare normalized ingredient lists within the same category and account for the full cart budget. Show reviews for the selected skin type when coverage is sufficient. Display the price currency and observation date.

## 9. Final deliverables (planned)

| File | Content |
| --- | --- |
| `reports/final_report.md` → `reports/final_report.pdf` | Problem, source data, audit, scoring method, evaluation, demo, and limitations. |
| `reports/figures/*.png` | Data coverage, Hype Gap distribution, and model comparison charts. |
| `presentation/HypeDecoder.pptx` | Project presentation and cart walkthrough. |
| `README.md` | Add the exact commands for data preparation, training, and launching the app once implemented. |
