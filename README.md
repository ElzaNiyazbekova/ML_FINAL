# HypeDecoder

Does a Sephora product's popularity match what its ingredients and customer reviews suggest?

## 1. Project objective and current status

**HypeDecoder analyzes existing customer reviews and product ingredients together.** The v6 classifier covers 1,613 skincare products across 12 categories. See the [project README](HypeDecoder/README.md) for commands, local inputs and the [evaluation report](HypeDecoder/reports/nlp_verdict.md) for measured results.

**Original pilot.** The team cleaned 1,076,283 review rows, retained 4,092 catalog products and checked the ingredient lists. Of 345 historical moisturizer candidates, 322 passed the parser checks. The scope later expanded to other skincare categories.

| Stage | Status | Where to find the work |
| --- | --- | --- |
| 2 · Audit | Main checks complete | [Audit notebook](HypeDecoder/notebooks/01_obs.ipynb), [data dictionary](HypeDecoder/reports/audit/data_dictionary.md) and [audit summary](HypeDecoder/reports/audit/dataset_audit.md) |
| 3 · Preparation | Complete | [Preparation notebook](HypeDecoder/notebooks/02_data_preparation.ipynb) |
| 4A · Ingredient parsing | Complete | [Parser](HypeDecoder/src/preprocessing/ingredients_parser.py) and the C2–C3 cells in the preparation notebook |
| 4B · Ingredient and review scoring | Complete | Historical formula and star-based scores |
| 7A · Fresh data feasibility | Pilot complete, benchmark pending | [Field mapping and pilot results](HypeDecoder/reports/audit/fresh_data_feasibility.md) |
| 5–6 · Reference labels, review NLP and verdict | Evaluated on historical data | [Results by task](HypeDecoder/reports/nlp_evaluation.csv) |
| 7B and 8–9 | Planned | External evaluation, cart and defense |

### Start here on a new machine

Open the `HypeDecoder/` directory in VS Code. All paths below are relative to this directory. The datasets are excluded from Git, so a fresh clone contains only the directory structure under `data/`.

- **To rerun ingredient parsing**, get the team's `products_merged.csv` privately and place it in `data/interim/`. This one file contains the original ingredient text and the computed review summaries.
- **To reproduce the preparation**, get the six filtered CSVs listed under [Reproducing the preparation](#reproducing-the-preparation), then run both notebooks in order. Use the same historical snapshot on both machines. The collection scripts are for gathering or refreshing data and can be skipped here.

For the notebooks, use Python 3.11 with the following environment. Run these commands from `HypeDecoder/` on macOS or Linux.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install pandas==2.3.3 pyarrow==21.0.0 matplotlib ipykernel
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

We loaded the product catalog and five review files, checked the product IDs, and compared the catalog's summary ratings with the availability of individual reviews. The [data dictionary](HypeDecoder/reports/audit/data_dictionary.md) describes all 46 source columns. The [audit notebook](HypeDecoder/notebooks/01_obs.ipynb) checks coverage at minimums of 1, 5, 10, 20 and 50 valid reviews and writes the summary to `data/interim/dataset_audit.json`.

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

![Catalog products and products with individual reviews in Skincare and Makeup](HypeDecoder/reports/figures/coverage.png)

The catalog includes summary ratings for 1,931 Makeup products. The five review files contain no individual reviews for those products, so we kept them in the catalog with their review evidence marked as missing.

## 3. Data cleaning and merging

The [preparation notebook](HypeDecoder/notebooks/02_data_preparation.ipynb) contains four functions. Run the cells in order to rebuild the tables.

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

Run `notebooks/01_obs.ipynb` to inspect coverage, then run `notebooks/02_data_preparation.ipynb` from top to bottom to regenerate the six tables. The preparation notebook contains checks for the row counts in this historical snapshot.

## 4. Ingredients and review scoring

### 4A. Ingredient parsing and quality checks (complete)

**C1 · Inspect the source.** We found 141 blank cells, 3,534 lists with one entry and 417 lists with multiple entries. One entry can contain many ingredients. Multiple entries can represent shades, headings or fragments, so we kept them separate and withheld those products from scoring.

**C2 · Normalize names.** The [parser](HypeDecoder/src/preprocessing/ingredients_parser.py) safely decodes serialized lists and preserves the original text and ingredient order. It splits on commas and semicolons outside parentheses and brackets while protecting names such as `1,2-Hexanediol`. It standardizes case, spacing and common water and fragrance aliases. It stores optional colorants separately from the base ingredients.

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

Of the 23 exclusions, 19 had multiple entries, two had unclear section boundaries and two had gaps between separators. The [preparation notebook](HypeDecoder/notebooks/02_data_preparation.ipynb) shows these filters in a bar chart and includes examples of the parsing checks. Passing those checks tells us we can use the ingredient names. It does not establish product effectiveness.

#### Reproduce the ingredient checks

With `data/interim/products_merged.csv` available locally, run these commands from `HypeDecoder/`.

```bash
# Inspect the original formats without writing files.
python3 src/preprocessing/ingredients_parser.py

# Regenerate data/interim/ingredient_features.csv.
python3 src/preprocessing/ingredients_parser.py --build
```

Alternatively, run the C2 and C3 cells in the preparation notebook in order to rebuild the table and review the results.

### 4B. Historical scoring rules

The moisturizer pilot established the ingredient and star-based evidence used for historical reference labels. Review language enters the v6 model separately in section 6.

| Decision | Proposed starting point |
| --- | --- |
| Ingredient score | Document the source, points and cap for each criterion. Save the matched criteria so we can explain the result. |
| Review score | Use `25 * (mean_rating - 1)` to map ratings from 1–5 to 0–100. |
| Minimum evidence | Start with ten valid reviews and a usable formula. Check how the cutoff changes coverage. |

Implement both scores in `src/features/tabular_features.py`. Join the ingredient features to the prepared catalog by `product_id` and save `data/interim/products_scored.csv`. Compare the code's output with the two hand calculations before assigning labels. Ingredient lists describe declared ingredients. Concentrations and clinical performance generally remain unknown.

## 5. Historical Product Score, Hype Gap and labels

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

The historical comparison uses the following thresholds. Keep them fixed for fresh evaluation.

| Rule | Label | Interpretation |
| --- | --- | --- |
| `gap <= -20` | Worth it | The product ranks substantially higher by score than by popularity. |
| `-20 < gap < 20` | Mixed | The two ranks are close. |
| `gap >= 20` | Overhyped | The product ranks substantially higher by popularity than by score. |
| Insufficient data | No label | Store the reason in `label_status`. |

For example, an ingredient score of 80 and a review score of 60 yield a Product Score of 74. If the popularity rank is 90 and the Product Score rank is 60, the Hype Gap is +30, which gives **Overhyped** under the proposed rule. The score of 74 and its rank of 60 measure different things.

Explain the choice of the 70/30 weighting and report how often verdicts change under other weights or thresholds. The verdicts describe a product's relative standing within its comparison group.

## 6. Review NLP and product evaluation

**How does the customer feel?** The text model learns words, word pairs and short negations from historical recommendations. The author’s yes or no response is a proxy for opinion. A score of 0.5 or higher means positive and a lower score means negative. Texts without usable tokens stay unclassified. For example, the saved model classifies “I love it” as favorable and “I don’t love it” as unfavorable. Review-level accuracy was 91.51% against 755,278 observed responses.

**Is the product overhyped?** Use the full cleaned history and at least ten usable review texts. Combine the mean opinion score, negative share, variation and review volume with INCI names, ingredient functions, price, size and category. Yes covers Mixed or Overhyped and No means Worth it. The historical 70/30 rule provides training labels. The model learns its own weights. It achieved 80.35% accuracy and 78.77% macro F1 against the historical labels on 1,613 products in five family-grouped folds. Fresh evaluation remains pending.

From the HypeDecoder directory, use `python -m src.models.train_nlp` with the private inputs described in the [training guide](HypeDecoder/README.md#14-nlp-and-ingredient-functions-v6). The bundle `models/v6/nlp_verdict.joblib` includes both classifiers.

## 7. Fresh Sephora sample

### 7A. Feasibility pilot (Day 4)

We mapped the historical fields to the existing collection scripts, then tested a local export of four Korean skincare products from publicly indexed Sephora pages inspected on 2026-12-19 UTC. Three page item numbers matched their requested SKUs. Two product IDs already appeared in the historical catalog. A different ID alone does not establish that a product is unseen.

**None of the four records had every required input.** We could not verify exact Loves counts, USD prices or matching product categories. Individual dated review rows were unavailable, so we could not reproduce the historical review calculation. The [feasibility report](HypeDecoder/reports/audit/fresh_data_feasibility.md) explains the gaps and why the external benchmark remains pending.

The [local importer](HypeDecoder/src/data_collection/scraper_sephora.py) reads `data/raw/pilot_products_2026-12-19.csv` and compares its IDs with `data/processed/product_info.csv`. Run the check with those local files available.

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

Choose Dry, Oily, Combination, Normal or All skin types and enter a budget. Browse by category or search for a product or brand, select the correct item and quantity, then open the analysis receipt. Each line will show the overall hype verdict, ingredient functions, review polarity counts, a separate summary for the selected skin type and the subtotal. Display matched counts and explain sparse evidence. Changing skin type updates the subgroup view and can change swap ordering. The general v6 result uses all reviews. The shopper can accept or decline a replacement and check the revised total against the budget.

## 9. Final deliverables (planned)

| File | Content |
| --- | --- |
| `reports/final_report.md` → `reports/final_report.pdf` | Problem, source data, audit, scoring method, evaluation, demo, and limitations. |
| `reports/figures/*.png` | Data coverage, Hype Gap distribution, and model comparison charts. |
| `presentation/HypeDecoder.pptx` | Project presentation and cart walkthrough. |
| `README.md` | Add the exact commands for data preparation, training, and launching the app once implemented. |
