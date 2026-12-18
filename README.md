# HypeDecoder

Machine Learning System Design — Final Project

**Team:** Elza Niyazbekova and Dastan  
**Status:** Data preparation complete; ingredient analysis is next.  
**Live website:** Pending deployment.

## 1. Project overview

HypeDecoder helps cosmetics shoppers assess whether a product's popularity is justified by its ingredients and customer reviews compared with similarly priced products of the same type. The system will also analyze a shopping cart, identify potentially overhyped products and suggest suitable alternatives within a budget.

Our proposed contribution is to combine ingredient-based evidence, customer feedback, relative popularity and budget-aware recommendations in one system. We will test whether ingredient features improve ML predictions rather than assume that they do. Ingredient lists alone cannot establish clinical effectiveness or individual suitability.

## 2. Dataset audit — substantially complete

We use a historical Sephora product catalog and five customer review CSV files. The audit is in `notebooks/01_obs.ipynb`.

| Metric | Observed result |
|---|---:|
| Unique products | 4,092 |
| Skincare products | 2,140 |
| Makeup products | 1,952 |
| Original review rows | 1,076,283 |
| Duplicate review rows | 224 |
| Products with matched reviews | 2,101 |
| Products without matched reviews | 1,991 |
| Missing ingredient lists | 141 |
| Skincare candidates with ingredients and at least 10 reviews, valid price and popularity | 1,896 |

All matched reviews belong to skincare products. Makeup remains searchable but must not receive a review-based verdict without sufficient evidence. We will start with moisturizers (326 preliminary candidates after additional single-entry ingredient filtering), then consider serums and cleansers. These are candidate counts, not final labeled sample sizes.

Remaining audit work: ensure reports can be regenerated from a fresh notebook run, document dependencies and verify all ingredient-format checks.

## 3. Data cleaning and merging — functionally complete

In `notebooks/02_data_preparation.ipynb`, we removed duplicate review rows, checked ratings, dates and product IDs, aggregated reviews by product and skin type, and joined the resulting features to the catalog. The merge preserves products without reviews and original ingredient fields.

Results: 1,076,059 cleaned reviews, 4,092 unique merged products and no orphan reviews or invalid ratings/dates in the previously checked cleaned data. Missing review averages remain missing rather than being replaced with zero.

Generated local files under `data/interim/`:

- `products_clean.csv`
- `reviews_clean.parquet`
- `product_review_features.csv`
- `reviews_by_skin_type.csv`
- `products_merged.csv`

Remaining engineering work: move reusable cleaning and aggregation logic into `src/preprocessing/cleaning.py` and `src/preprocessing/merge.py`, pin tested dependencies and rerun both notebooks from fresh kernels.

## 4. Ingredient and review scoring — next stage

1. Read `data/interim/products_merged.csv`.
2. Implement safe ingredient parsing and INCI normalization in `src/preprocessing/ingredients_parser.py`. Preserve raw strings, distinguish formula variants and flag ambiguous or missing lists.
3. Define a category-specific, evidence-supported ingredient rubric; document ingredient roles and uncertainties. Do not infer exact concentrations from ingredient order.
4. Compute ingredient features and a normalized ingredient score. Aggregate customer ratings with review-count reliability and use skin-type evidence only where sufficient.
5. Validate a sample manually, test malformed inputs and save the resulting features locally.

## 5. Hype Gap and labeling — planned

Both component scores are normalized to a common 0–100 scale.

```text
Product Score = 0.70 × Ingredient Score + 0.30 × Review Score
Hype Gap = Popularity Percentile − Product Score Percentile
```

Calculate percentiles within the same product type and price band, with higher percentiles representing higher values. Popularity is based on `loves_count`. Proposed initial USD bands: below $30, $30–below $60, and $60 or more.

| Proposed Hype Gap | Verdict |
|---|---|
| Below −20 | Worth it |
| −20 through +20 | Mixed |
| Above +20 | Overhyped |

The weights and thresholds are proposed methodological choices, not validated scientific cutoffs. Test sensitivity, handle small peer groups and missing evidence, and freeze the scoring rule before external evaluation. Implement labeling in `src/labeling/weak_labels.py`; save `data/labeled/products_labeled.csv` locally.

## 6. ML training and evaluation — planned

The classifier predicts the eventual rule-based verdict before reviews are available. This is a separate task from computing a known catalog verdict.

- Compare a majority-class baseline, logistic regression and linear SVM using identical grouped splits (five stratified group folds where feasible).
- Use category, price and normalized ingredient tokens; compare against a model without ingredient features.
- Exclude popularity, reviews, calculated scores, ranks, labels and IDs from predictors. Group product families and repeated formulas to reduce leakage; fit preprocessing within training folds.
- Report macro F1, per-class precision/recall/F1, confusion matrix, fold variability and error analysis. Do not claim independent quality validation from agreement with weak labels.
- Save the fitted pipeline as `models/classifier.joblib` and document versions, schema and a verified example prediction.

Planned files: `notebooks/03_modeling.ipynb`, `src/models/train.py`, `src/models/evaluate.py`, `src/models/predict.py`.

## 7. Fresh product evaluation — planned

Check scraping feasibility on a small sample before targeting 500–1,000 fresh Sephora products. Collect dated product IDs, category, price, comparable popularity, ingredients for the same SKU and linked reviews using permitted access methods. Keep new snapshots separate from historical inputs. Exclude overlaps and reformulations from genuinely unseen evaluation where appropriate. Use frozen rules and report missing evidence, sampling bias and actual external metrics. Never fabricate reviews or scores. If comparable fresh data is unavailable, document the limitation and retain the historical demo.

## 8. Website, FastAPI and deployment — Dastan

Dastan owns website development and deployment, including integration with the ML pipeline. He can begin the interface while the model is being developed.

### 8A. API and model integration

Planned `app/main.py` endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /` | Website |
| `GET /health` | Readiness and artifact versions |
| `GET /products` | Proposed catalog search endpoint |
| `POST /predict` | Pre-review ML estimate |
| `POST /cart/analyze` | Evidence-based catalog verdicts, totals and recommendations |

Load the saved pipeline and approved scored catalog at startup. Validate inputs, handle unsupported products and missing artifacts, and keep ML estimates distinct from evidence-based verdicts.

### 8B. Website and recommendations

Build a polished, responsive cosmetics interface with product search, cart quantities, budget, optional skin type, ingredient and review explanations, verdicts and alternative-product previews. Use same-category ingredient similarity (Jaccard) for eligible alternatives; recalculate the full cart using accurate currency arithmetic. Allow the user to accept or decline swaps. Explain when no feasible alternative exists.

Planned files: `app/static/index.html`, `app/static/styles.css`, `app/static/app.js`, `src/recommender/similarity.py`.

### 8C. Deployment

Dastan will complete `Dockerfile`, `docker-compose.yml`, `requirements.txt` and `.env.example`; deploy the website and FastAPI service to an HTTPS host; and test the live URL on another device. Keep raw datasets, credentials and browser profiles out of Git, container images and logs. Provision only approved serving artifacts privately. Verify offline/online prediction parity, cart totals, invalid inputs, readiness, restart behavior and a local backup demo. Record deployment instructions and results in `reports/deployment.md`. Hosting provider is not yet selected.

## 9. Final exam and defense — planned

Both teammates contribute to the report, presentation and Q&A. The final submission must include:

| Requirement | Evidence to prepare |
|---|---|
| Problem, actuality and relevance | Shopping problem, real-world importance and potential impact |
| Novelty and originality | Comparison with existing approaches and ingredient-feature experiment |
| Related work | Cited research on ingredient analysis, reviews, ranking and recommendations |
| Methodology | Data sources, collection, preprocessing, features, algorithm and metric justification |
| Mandatory system architecture | End-to-end methodology, production architecture and input → processing → model → output |
| Front perspective | Shopper decision flow, verdict explanations, alternatives and budget impact |
| Results | Actual model metrics, interpretation, limitations and improvements |
| Visualization | Data coverage, label distribution, model comparison, confusion matrix and cart example |
| Presentation quality | Readable slides, structured story, timed rehearsal and Q&A |

Submit an 8–10 page PDF report with architecture diagrams and system description, a clickable GitHub link on page 2, a presentation in PDF/PPTX, and the GitHub source repository link in Teams. Both students submit as required. Ensure notebooks run from start to finish and code is clean, documented and reproducible. Demonstrate the deployed website and keep a tested local backup.

## Team responsibilities

| Workstream | Owner |
|---|---|
| Dataset audit, preparation, ingredient scoring, labeling and ML evaluation | Elza (proposed allocation) |
| Website, API integration, Docker, hosting and live demo verification | Dastan |
| Model handoff, end-to-end testing, report, slides and defense | Both |

Elza's model handoff should include the fitted pipeline, supported categories, input schema, class names, model and scoring versions, approved catalog and an example request with expected prediction.

## Getting started

Clone the repository and open the `HypeDecoder` project directory. Obtain the authorized historical dataset separately from the team; it is intentionally not included in GitHub. Place `product_info.csv` and all five `reviews_*.csv` files in `data/processed/`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The dependency file still needs to be completed and verified. The planned notebook environment requires pandas, pyarrow and Jupyter; ML and API dependencies will be pinned as those stages are implemented. Run `01_obs.ipynb` and `02_data_preparation.ipynb` in order using the environment's kernel. Confirm the merged CSV exists before starting Stage 4.

Planned launch after implementation:

```bash
uvicorn app.main:app --reload
# or, after Docker configuration is complete:
docker compose up --build
```

## Repository organization

| Path | Purpose |
|---|---|
| `notebooks/` | Audit, preparation and modeling experiments |
| `src/` | Reusable preprocessing, scoring, ML and recommendation logic |
| `scripts/` | Data collection and maintenance utilities |
| `data/` | Local datasets and generated tables; excluded from Git |
| `models/` | Trained artifacts; release privately as appropriate |
| `app/` | FastAPI and website |
| `reports/` | Analysis, evaluation and deployment evidence |
| `presentation/` | Defense slides |

Do not commit datasets, raw reviews, author identifiers, secrets, virtual environments or browser profiles. Check staged files before pushing. Share data and serving artifacts through an approved private channel.

**Next action:** Elza starts Stage 4A with ingredient parsing; Dastan starts the website layout and API contract. Implement and verify one stage at a time before moving forward.
