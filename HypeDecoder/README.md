# HypeDecoder v6

HypeDecoder uses English customer reviews and a skincare product’s ingredients, category, price and size to assess whether its popularity is justified. The saved model covers 12 skincare categories.

<<<<<<< Updated upstream
## Run the web demo

Place a [local product snapshot](frontend/README.md) in data/ before startup.
From HypeDecoder with Docker Compose v2, copy .env.example to .env on
first setup and fill in POSTGRES_PASSWORD. Keep the existing password
when reusing a database. Start all services with `docker compose up --build`.
Open [HypeDecoder](http://localhost:5186) or [API docs](http://localhost:8012/docs).
See [demo setup](frontend/README.md) for model changes and local development.

## 1. Project objective and current status
=======
**Yes** groups Mixed and Overhyped. **No** means Worth it. With fewer than ten usable review texts or an ambiguous formula, the model withholds a verdict.
>>>>>>> Stashed changes

| Task | Accuracy | Macro F1 | Evaluation set |
| --- | ---: | ---: | --- |
| Review polarity | 91.51% | 86.14% | 755,278 texts with a recommendation |
| Product verdict | 80.35% | 78.77% | 1,613 products |

These estimates use five historical folds grouped by product family. The product target measures agreement with a rule based on ingredient scores, star ratings and relative popularity. [Methods and limitations](reports/nlp_verdict.md) · [Metrics and confusion counts](reports/nlp_evaluation.csv) · [External evaluation status](reports/fresh_product_evaluation.md)

## Run the saved model

From `HypeDecoder/`, use a Python environment with the packages in [requirements.txt](requirements.txt). The [v6 bundle](models/v6/nlp_verdict.joblib) includes both classifiers. Keep the bundle and the source modules together.

Try two illustrative English sentences.

```python
from src.models.predict_nlp import analyze_reviews, predict_nlp

print(analyze_reviews(["I love it.", "I don't love it."]))
```

For the product API, pass a single ingredient declaration and the full cleaned, deduplicated review history for one product. Only the columns `product_id` and `review_text` are required for reviews. At least ten texts must produce usable English features. Supplying a sample instead of the complete history understates review volume.

```python
result = predict_nlp(
    product_id=product_id, price_usd=price_usd, functional_category=functional_category,
    ingredients=ingredients_raw, reviews=clean_product_reviews, size=size,
)
```

The response includes the binary flag, its meaning, counts of predicted positive and negative texts, and matched ingredient roles. Yes includes Mixed and Overhyped. No means Worth it. See the [evaluation and limitations](reports/nlp_verdict.md) before using historical results in the website.

## Training and evaluation

| Local input | Purpose |
| --- | --- |
| `data/labeled/products_labeled_v2.csv` | Normalized ingredient tokens joined by product ID |
| `data/labeled/products_labeled_v4.csv` | Frozen cohort, product attributes, targets and grouped folds |
| `data/interim/reviews_clean.parquet` | Review text and training labels from the same snapshot |

The version numbers identify input tables. Training starts from the saved cohort and folds. The [preparation notebook](notebooks/02_data_preparation.ipynb) regenerates review and catalog tables from the six processed CSVs. It does not rebuild the frozen cohort. Run it only when rebuilding the intermediate data. See the [data dictionary](reports/data_dictionary.md) and [ingredient checks](docs/ingredient_scoring.md).

- [train_nlp.py](src/models/train_nlp.py) trains and evaluates v6. Running `python -m src.models.train_nlp` replaces the saved bundle and metrics.
- [predict_nlp.py](src/models/predict_nlp.py) scores reviews and products using the saved bundle.
- [train_v4.py](src/models/train_v4.py) holds shared feature and evaluation functions. The saved v6 file loads `RichDomainTransformer` and `split_inci` by this module path.
- [view_mlflow.py](src/models/view_mlflow.py) imports the saved v6 metrics locally. With MLflow installed, run `python -m src.models.view_mlflow` to open experiments 07 and 08.

## Local checks

The [recommendation checks](docs/demo_scenarios.md) also use `products_merged.csv`, `reviews_by_skin_type.csv` and `ingredient_features.csv` under `data/interim/`. The first run builds a local cache of aggregate counts and predictions.

```bash
python -m unittest discover -s tests
python -m app.main --demo
```

<details>
<summary>Shopper interface and integration plan</summary>

## 8. Cart and recommendations (planned)

1. Select **Dry, Oily, Normal, Combination** or **All skin types** and set a USD budget. Search by brand or product name, or browse a skincare category. Choose the matching size or verified variant. The site supplies the formula and existing review evidence.
2. Open the product card to see the overall hype flag, customer opinions and ingredient functions. Choose a quantity and add it to the cart.
3. The **analysis receipt** shows the selected skin type, unit prices, quantities, subtotals, total and budget difference. Each product has an overall verdict and a separate “Reviews from shoppers with your skin type” section. Compare swaps and accept or decline each change.

The current skin-type table contains counts and mean stars. We propose showing a group average after ten matched ratings. Otherwise show the count and explain the gap. Computing polarity by skin type is planned. Changing the selection should refresh the subgroup evidence and swap ordering while keeping the overall v6 verdict and current cart total stable. See the [shopping flow and receipt specification](docs/SHOPPER_FLOW.md).

| Action | File and purpose |
| --- | --- |
| Create | `app/main.py` — FastAPI application and `POST /cart/analyze` endpoint. |
| Create | `app/static/index.html`, `app/static/app.js`, and `app/static/styles.css` — cart form and results page. |
| Update | `src/recommender/similarity.py` — identify similar products in the same category. |
| Output | `data/processed/scored_catalog.csv` — prices, ingredients, scores, and verdicts for the API. |

The planned API will accept product IDs, quantities, a total budget, and skin type. It will return an explanation for each product, the cart total, and suggested replacements with an updated total. Compare normalized ingredient lists within the same category and account for the full cart budget. Show positive and negative review counts, matched ingredient roles and the v6 result. Label the historical rule separately. Withhold the v6 result when review or formula evidence is insufficient. Keep individual texts private. Show skin-type summaries separately when coverage is sufficient. Display the price currency and observation date.

</details>
