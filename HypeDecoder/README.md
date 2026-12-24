# HypeDecoder

Does a Sephora product's popularity match what its ingredients and customer reviews suggest?

## Run the web demo

Place a [local product snapshot](frontend/README.md) in data/ before startup.
From HypeDecoder with Docker Compose v2, copy .env.example to .env on
first setup and fill in POSTGRES_PASSWORD. Keep the existing password
when reusing a database. Start all services with `docker compose up --build`.
Open [HypeDecoder](http://localhost:5186) or [API docs](http://localhost:8012/docs).
See [demo setup](frontend/README.md) for model changes and local development.

## 1. Project objective and current status

We want to compare products of the same type and price range. Our historical pilot combines an ingredient score with customer ratings and compares the result with each product's popularity on Sephora. The planned cart will explain the verdict for each item and recommend alternatives within the shopper's budget.

**Historical modeling complete.** We cleaned 1,076,283 review rows and kept all 4,092 catalog products. The frozen v1.1 rules assigned a verdict to **322 of 386 moisturizers**. Of these, 105 were Worth it, 118 Mixed and 99 Overhyped. These are rule-based comparisons within price bands. Independent evaluation is still pending.

| Stage | Status | Where to find the work |
| --- | --- | --- |
| 2 · Audit | Main checks complete | [Audit notebook](notebooks/01_obs.ipynb), [data dictionary](reports/data_dictionary.md) and [audit summary](reports/dataset_audit.md) |
| 3 · Preparation | Complete | [Preparation notebook](notebooks/02_data_preparation.ipynb) |
| 4A · Ingredient parsing | Complete | [Parser](src/preprocessing/ingredients_parser.py) and the C2–C3 cells in the preparation notebook |
| 4B · Ingredient and review scoring | Complete | [Component scores](src/features/tabular_features.py) and C5 in the preparation notebook |
| 5 · Hype Gap and labels | Complete | [Ranks](src/labeling/hype_gap.py), [weak labels](src/labeling/weak_labels.py) and [sensitivity analysis](src/labeling/label_sensitivity.py) |
| 7A · Fresh data feasibility | Pilot complete, benchmark pending | [Field mapping and pilot results](reports/fresh_data_feasibility.md) |
| 6 · Historical modeling | Evaluated | [Three-class comparison](reports/model_evaluation_v2.md) and [binary model comparison](reports/model_comparison_v3.md) |
| 7B and 8–9 | Planned | External evaluation, cart and defense |

### Start here on a new machine

Open the `HypeDecoder/` directory in VS Code. All paths below are relative to this directory. The datasets are excluded from Git, so a fresh clone contains only the directory structure under `data/`.

- **To rerun ingredient parsing**, get the team's `products_merged.csv` privately and place it in `data/interim/`. This one file contains the original ingredient text and the computed review summaries.
- **To reproduce the preparation**, get the six filtered CSVs listed under [Reproducing the preparation](#reproducing-the-preparation), then run both notebooks in order. Use the same historical snapshot on both machines. The collection scripts are for gathering or refreshing data and can be skipped here.

For the notebooks, use Python 3.11 with the following environment. Run these commands from `HypeDecoder/` on macOS or Linux.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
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

We loaded the product catalog and five review files, checked the product IDs, and compared the catalog's summary ratings with the availability of individual reviews. The [data dictionary](reports/data_dictionary.md) describes all 46 source columns. The [audit notebook](notebooks/01_obs.ipynb) checks coverage at minimums of 1, 5, 10, 20 and 50 valid reviews and writes the summary to `data/interim/dataset_audit.json`.

| Check | Finding |
| --- | --- |
| Product IDs | All 4,092 IDs were unique. Every review matched a catalog product. |
| Ingredients and prices | 141 products lacked an ingredient list. All 4,092 had a positive USD price. |
| Popularity | All `loves_count` values were nonnegative. They ranged from 0 to 1,401,068, with 33 products at zero. |
| Review ratings | All ratings were between 1 and 5. The mean before deduplication was 4.3002. |
| Duplicate reviews | We found 224 repeated rows after excluding the exported row index from the comparison. |
| Skin type | After deduplication, 966,602 reviews (89.83%) included a skin type. |

### Which products have enough review data?

We counted valid reviews per product after removing duplicates. The last column uses a preliminary screen requiring a nonblank ingredient field, a positive price, a nonnegative popularity count and at least ten valid reviews. We then checked the ingredient lists of the moisturizer candidates in Stage 4A.

| Category | Catalog products | With individual reviews | Passing the preliminary screen |
| --- | ---: | ---: | ---: |
| Skincare | 2,140 | 2,101 | 1,896 |
| Makeup | 1,952 | 0 | 0 |
| **Total** | **4,092** | **2,101** | **1,896** |

![Catalog products and products with individual reviews in Skincare and Makeup](reports/figures/coverage.png)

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
| `products_merged.csv` | 4,092 | Complete catalog with review summaries |
| `ingredient_features.csv` | 4,092 | Original ingredient text, ordered tokens, optional colorants, ingredient count, parse status and exclusion reason |

### Reproducing the preparation

Use a Python environment with pandas, PyArrow, Matplotlib and a Jupyter kernel. Place the filtered catalog `product_info.csv` and all five review files in `data/processed/`.

- `reviews_0-250.csv`
- `reviews_250-500.csv`
- `reviews_500-750.csv`
- `reviews_750-1250.csv`
- `reviews_1250-end.csv`

Run `notebooks/01_obs.ipynb` to inspect coverage, then run `notebooks/02_data_preparation.ipynb` through C3 to regenerate the six preparation tables. The preparation notebook contains checks for the row counts in this historical snapshot.

## 4. Ingredients and review scoring

### 4A. Ingredient parsing and quality checks (complete)

**C1 · Inspect the source.** We found 141 blank cells, 3,534 lists with one entry and 417 lists with multiple entries. One entry can contain many ingredients. Multiple entries can represent shades, headings or fragments, so we kept them separate and withheld those products from scoring.

**C2 · Normalize names.** The [parser](src/preprocessing/ingredients_parser.py) safely decodes serialized lists and preserves the original text and ingredient order. It splits on commas and semicolons outside parentheses and brackets while protecting names such as `1,2-Hexanediol`. It standardizes case, spacing and common water and fragrance aliases. It stores optional colorants separately from the base ingredients.

**C3 · Check the results.** We compared source excerpts with the parsed names, corrected spaced numeric prefixes and removed trailing formula references such as `(F.I.L B270143/1)`. We verified one row per original ID, unchanged source text and no empty tokens.

| Parse status | Products | Meaning |
| --- | ---: | --- |
| `ok` | 3,440 | The declaration passed the structural checks. |
| `ambiguous` | 461 | The variant, section boundary or reference needs review. |
| `missing` | 141 | The source has no ingredient list. |
| `malformed` | 50 | The parser found broken syntax, an internal gap or an invalid token. |

For the 652 unresolved products, we retained the raw field and a reason, left the count blank and saved empty token arrays. The `ingredient_count` for parsed products counts only the base ingredients.

#### Why the moisturizer counts differ

| Historical filter | Products remaining |
| --- | ---: |
| Moisturizers with nonblank ingredients, positive USD price, nonnegative Loves and at least ten valid reviews | 345 |
| Exactly one list entry | 326 |
| Passed the parser checks | 322 |

Of the 23 exclusions, 19 had multiple entries, two had unclear section boundaries and two had gaps between separators. The [preparation notebook](notebooks/02_data_preparation.ipynb) shows these filters in a bar chart and includes examples of the parsing checks. Passing those checks tells us we can use the ingredient names. It does not establish product effectiveness.

#### Reproduce the ingredient checks

With `data/interim/products_merged.csv` available locally, run these commands from `HypeDecoder/`.

```bash
# Inspect the original formats without writing files.
python3 src/preprocessing/ingredients_parser.py

# Regenerate data/interim/ingredient_features.csv.
python3 src/preprocessing/ingredients_parser.py --build
```

Alternatively, run the C2 and C3 cells in the preparation notebook in order to rebuild the table and review the results.

### 4B. Day 6 · Score ingredients and reviews

The [component scorer](src/features/tabular_features.py) checks the base ingredient list for three groups. Humectants, emollients and occlusives earn at most one point each. We divide the number of matched groups by three and multiply by 100. Matching multiple ingredients within one group adds no extra points. The v1.1 rubric, sources and two worked examples are in the local file `docs/ingredient_scoring.md`.

We converted the mean of at least ten valid individual ratings to a 0–100 score using `25 × (mean_rating − 1)`. Of 386 moisturizers, 355 had usable ingredient lists and 350 had enough reviews. **322 had both scores**. Among these, 230 reached the maximum ingredient score. The review component determines the order of those products within each price band.

## 5. Day 7 · Calculate and check the verdicts

We grouped the 322 eligible moisturizers by historical USD price. Each group needed at least 20 products and variation in both popularity and score. We ranked Loves and product scores separately within each group, averaging tied ranks.

```text
Product Score = 0.70 × Ingredient Score + 0.30 × Review Score
Percentile    = 100 × (average rank − 1) / (group size − 1)
Hype Gap      = Popularity Percentile − Product Score Percentile
```

Using the unrounded gap, **Worth it** means −20 or lower, **Overhyped** means +20 or higher and **Mixed** covers values strictly between them.

| Price band | Worth it | Mixed | Overhyped | Total |
| --- | ---: | ---: | ---: | ---: |
| Under $30 | 16 | 16 | 13 | 45 |
| $30 to under $60 | 42 | 49 | 36 | 127 |
| $60 and above | 47 | 53 | 50 | 150 |
| **Total** | **105** | **118** | **99** | **322** |

![Historical verdict counts for the 322 eligible moisturizers](reports/figures/moisturizer_verdicts.png)

The other 3,770 products retain a blank verdict and an exclusion reason. They include 3,706 products outside the moisturizer scope and 64 moisturizers missing at least one component.

### Sensitivity and replay

All nine combinations of weights and cutoffs were tested against the 70/30, ±20 baseline. Changing the weights to 60/40 or 80/20 left ranks unchanged in this snapshot. Moving the cutoffs to ±15 changed **22 verdicts (6.83%)**. Moving them to ±25 changed **31 (9.63%)**.

![Verdict changes by price band, ingredient weight and Hype Gap threshold](reports/figures/label_sensitivity.png)

### Reproduce Days 6 and 7

Start with the matching local `products_merged.csv`, `ingredient_features.csv` and frozen `rank_reference.json` in `data/interim/`. The reference comes from the Day 7 handoff and is excluded from Git. The C8 check reads it without modifying it.

Run **C5 through C8** in [02_data_preparation.ipynb](notebooks/02_data_preparation.ipynb) in order. C5 creates `data/interim/products_scored.csv`. C6 creates `data/interim/products_ranked.csv` and C7 creates `data/labeled/products_labeled.csv`. Each file preserves all 4,092 IDs. C8 reproduced all 322 eligible verdicts, ranks and gaps exactly.

After C5, you can also run the tests and the remaining steps from the project directory.

```bash
python3 -m unittest discover -s tests
python3 -m src.labeling.hype_gap
python3 -m src.labeling.weak_labels
python3 -m src.labeling.label_sensitivity
```

## 6. Modeling and historical evaluation

The [moisturizer pilot](reports/model_evaluation.md) compares the majority baseline with classifiers trained on 322 products. [Notebook 03](notebooks/03_modeling.ipynb) covers training and evaluation. The original three-class pipeline stays in `models/classifier.joblib`. Sections 10 and 11 extend the experiment to multiple categories.

Historical results measure agreement with the scoring rule. At prediction time we can use category, ingredients, price and optional product size. The model has no access to ratings, review counts, Loves or calculated scores. The cart must keep pre-review estimates separate from evidence-based verdicts.

## 7. Fresh Sephora sample

### 7A. Feasibility pilot (Day 4)

We mapped the historical fields to the existing collection scripts, then tested a local export of four Korean skincare products from publicly indexed Sephora pages inspected on 2026-12-19 UTC. Three page item numbers matched their requested SKUs. Two product IDs already appeared in the historical catalog. A different ID alone does not establish that a product is unseen.

**None of the four records had every required input.** We could not verify exact Loves counts, USD prices or matching product categories. Individual dated review rows were unavailable, so we could not reproduce the historical review calculation. The [feasibility report](reports/fresh_data_feasibility.md) explains the gaps and why the external benchmark remains pending.

The [local importer](src/data_collection/scraper_sephora.py) reads `data/raw/pilot_products_2026-12-19.csv` and compares its IDs with `data/processed/product_info.csv`. Run the check with those local files available.

```bash
python3 src/data_collection/scraper_sephora.py 2026-12-19
```

### Full collection and external evaluation (pending)

Keep these four pilot products and their variants out of the final evaluation. Verify the missing fields with an authorized source before expanding collection.

| Action | File and purpose |
| --- | --- |
| Update | `src/data_collection/scraper_sephora.py` — extend validation to a full dated export. |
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

## 10. Multi-Category Skincare Extension (v2.0 — Complete)

The frozen `v1.1` Moisturizers pilot (`322` products) and all original artifacts remain unchanged. A versioned **v2.0** extension expands HypeDecoder to **12 functional skincare categories** (**1,472 eligible labeled products**, **+1,150** over `v1.1`). All 4,092 catalog product IDs remain accounted for, and Makeup (`1,952`) plus unsupported/pending skincare categories stay unscored (`insufficient_data`).

- **Audit:** [category_coverage.md](reports/category_coverage.md) and [category_coverage.png](reports/figures/category_coverage.png) (all 2,140 skincare rows inspected; 181 missing `tertiary_category` rows investigated — 61 `Lip Balms & Treatments` included, 112 `Mini Size` flagged pending).
- **Rubrics & scoring:** [category_scoring_v2.md](docs/category_scoring_v2.md), [category_rubrics.py](src/features/category_rubrics.py), `data/interim/products_scored_v2.csv`. Moisturizers keep exact `v1.1` parity (`322 / 322`, `max |diff| = 0.0`).
- **Ranks & labels:** [scoring_and_labels_v2.md](docs/scoring_and_labels_v2.md), [hype_gap_v2.py](src/labeling/hype_gap_v2.py), `data/interim/products_ranked_v2.csv`, `data/labeled/products_labeled_v2.csv`, `data/interim/rank_reference_v2.json`. Both 3-class `verdict` (`Overhyped`: 499, `Worth it`: 498, `Mixed`: 475) and binary `target_binary` (`0 = Worth it`: 498, `1 = Mixed or Overhyped`: 974) are saved separately.
- **ML evaluation & charts:** [train_v2.py](src/models/train_v2.py), [model_evaluation_v2.md](reports/model_evaluation_v2.md), `reports/figures/v2/01_*.png`–`11_*.png`, [04_multicategory_modeling.ipynb](notebooks/04_multicategory_modeling.ipynb).
- **Saved pipelines (reload verified):** `models/classifier_v2_multiclass.joblib` and `models/classifier_v2_binary.joblib`.

### Corrected v2.1 models on v2.0 labels (5-Fold `StratifiedGroupKFold`, `1,405` Groups, `seed=42`)

| Task | Best Model | Mean Macro F1 | Accuracy | ROC-AUC | PR-AUC |
| --- | --- | ---: | ---: | ---: | ---: |
| 3-Class (`Worth it`, `Mixed`, `Overhyped`) | `logreg_with_inci` | **0.4690 ± 0.0291** | 0.4755 | — | — |
| Binary (`0 = Worth it`, `1 = Mixed/Overhyped`) | `logreg_with_inci` (balanced) | **0.6362 ± 0.0072** | 0.6590 | **0.6932** | **0.8076** |

On the exact same 322 Moisturizers, the unified `v2.0` model improved OOF 3-class macro F1 from **`0.4175` (`v1.1` SVM) → `0.4517`**.

Both model versions use the shared tokenizer and size parser in [model_inputs.py](src/preprocessing/model_inputs.py). The model uses explicit mL or fluid ounces only. Plain ounces can represent weight. The original v2.0 labels and product folds stay fixed.

### Reproduce the multi-category experiment

Run the first two commands only when rebuilding the local v2 tables from the historical inputs. Training also reads the pilot predictions in `data/interim/oof_predictions.csv`, produced by `python -m src.models.evaluate` after `python -m src.models.train`. With the existing labeled table and pilot predictions, start with the third command.

```bash
python3 -m src.features.category_rubrics
python3 -m src.labeling.hype_gap_v2
python3 -m src.models.train_v2
```


## 11. Unified versus category-specific models (v3.1)

We retained all **2,140 skincare products**. The primary rule requires ten valid reviews. Lower thresholds are sensitivity checks. The remaining 568 products lack enough evidence, a supported category or a valid comparison group even after relaxing the review minimum.

| Minimum reviews | Eligible | Logistic regression macro F1 on the same 1,472 IDs | Macro F1 on all eligible IDs |
| ---: | ---: | ---: | ---: |
| 10 | 1,472 | 0.6362 | 0.6362 |
| 5 | 1,519 | 0.6372 | 0.6423 |
| 1 | 1,572 | 0.6328 | 0.6429 |

The [comparison report](reports/model_comparison_v3.md) evaluates model selection separately. In each outer fold the other four folds selected the algorithm and category routes. The unified strategy scored **0.6183** macro F1 and the hybrid **0.6031** across all 1,472 products. On the 1,315 products with independent category models, unified scored **0.6174** and separate scored **0.5869**. Results use a shared historical reference. Fresh-product validation remains pending.

### Reproduce and check the models

Run from `HypeDecoder/` using the installed requirements. The corrected run used Python 3.13.9. The [v3 notebook](notebooks/05_unified_vs_category_models.ipynb) runs the same experiment. Local inputs are `data/labeled/products_labeled_v2.csv`, `data/interim/rank_reference_v2.json` and `data/interim/cv_folds_v2.csv`.

```bash
# Optional coverage-only rebuild. Training also performs this step.
python -m src.labeling.coverage_v3
python -m src.models.train_v3
python -m unittest discover -s tests
```

Coverage rebuilds `data/interim/skincare_coverage_v3.csv`, `data/interim/rank_reference_v3.json` and `data/labeled/products_labeled_v3.csv`. It replays historical ranks with ties before scoring additional products. Training saves held-out predictions locally, [threshold metrics](reports/threshold_metrics_v3.csv), [strategy metrics](reports/strategy_metrics_v3.csv), [per-class metrics](reports/per_class_metrics_v3.csv) and [nine charts](reports/figures/v3/).

### Offline prediction for the website

Use the unified balanced logistic regression model by default. The private `models/v3/` directory contains `unified_best.joblib`, the specialist files and `hybrid_manifest.json`. Keep the project package importable and use the same dependency versions. The manifest lists the 12 supported category keys, snapshot digest and rubric version.

```python
from src.models.predict import predict_skincare

print(predict_skincare(32, "moisturizers", "Water, Glycerin, Squalane", "50 mL"))
```

The synthetic example returns `Mixed or Overhyped` with `pre_review=True`. A positive prediction includes Mixed products. Unsupported categories and unresolved ingredient declarations raise `ValueError`. Keep historical data and fitted bundles local.
