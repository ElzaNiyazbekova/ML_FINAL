![HypeDecoder — Decode the hype. Discover the worth.](docs/cover.svg)

<p align="center"><a href="../README.md">Project home</a> · <a href="https://drive.google.com/file/d/1n1P4SgpBBk8ajVZkH50ze5cuf6cCoH60/view?usp=sharing"><b>🎀 Get the data</b></a> · <a href="reports/nlp_verdict.md">Model results</a></p>

## 🫧 Set up your shelf

Start in the folder containing this README and `docker-compose.yml`. The trained models are included in Git. The catalog and reviews are stored separately.

### 1. Unpack the data

[Download data (2).zip from Google Drive](https://drive.google.com/file/d/1n1P4SgpBBk8ajVZkH50ze5cuf6cCoH60/view?usp=sharing). Extract the archive and place the dataset folders directly inside `HypeDecoder/data/`. If you see `data/data/labeled/`, move the inner folders up one level.

| What you want to run | Files relative to `data/` |
| --- | --- |
| Sephora catalog | `labeled/products_labeled_v3.csv` and `interim/ingredient_features.csv` |
| Reviews and skin-type summaries | `interim/reviews_clean.parquet` and `interim/reviews_by_skin_type.csv` |
| Train and evaluate v6 | `labeled/products_labeled_v2.csv`, `labeled/products_labeled_v4.csv` and `interim/reviews_clean.parquet` |
| Evaluate new listings | `new_products/collected/fresh_products_2026-12-24.csv` and `fresh_reviews_2026-12-24.csv` alongside it |

The app imports the Sephora catalog from the v3 table. If startup stops during import, check the extracted Sephora file paths first.

### 2. Start the demo

With Docker Compose v2 installed, copy `.env.example` to `.env` on first setup. Choose a unique `POSTGRES_PASSWORD`. Keep the original password when reusing an existing database.

```sh
docker compose up --build
```

Visit [HypeDecoder](http://localhost:5186) or [FastAPI docs](http://localhost:8012/docs). Stop the services with `docker compose down` to keep the database volume.

## 🪞 From search to verdict

```mermaid
flowchart LR
    A[React dashboard] --> B[FastAPI]
    B <--> C[(PostgreSQL)]
    B --> D[Review text model]
    D --> E[Review summaries]
    B --> F[Ingredients, category, price and size]
    E --> G[Product classifier]
    F --> G
    G --> H[Verdict]
    H --> A
    classDef blush fill:#fae1e9,stroke:#ae6786,color:#493447
    class A,D,G,H blush
```

The v6 review-based verdict needs at least ten usable English review texts and an unambiguous ingredient list. The app can suggest up to three **Worth it** options within budget. A separate Sephora suggestion with limited reviews needs at least two shared ingredients and 10% Jaccard similarity. Ingredient overlap cannot reveal concentrations.

## 🧁 Reproduce the experiments

Use Python 3.13 in a virtual environment. Install the ML dependencies with `python -m pip install -r requirements.txt`. Open the [notebooks](notebooks/) in numerical order for data preparation, evaluation on fresh listings and final charts.

Notebook 02 rebuilds intermediate tables. Keep the frozen v4 cohort for the original labels and folds. The demo and notebooks 03 and 04 can use the prepared files without rerunning notebook 02.

Before running notebook 02, check that all six files below are in `data/processed/`. If the download contains only `product_info.csv` there, you will also need the five original review CSVs.

```text
product_info.csv
reviews_0-250.csv
reviews_250-500.csv
reviews_500-750.csv
reviews_750-1250.csv
reviews_1250-end.csv
```

> [!IMPORTANT]
> Running `python -m src.models.train_nlp` replaces the saved v6 bundle and metrics. Back them up first if you want to compare runs. The demo can use the saved model directly.

| Model | Role |
| --- | --- |
| `models/v6/nlp_verdict.joblib` | Main website model with review text |
| `models/unified_v3_2.joblib` | Ingredient-based fallback in the prediction module |
| `models/v6_no_count_simple/` | Experiment for new products without review volume |
| `models/v6_no_count/` | Earlier version of the volume-free experiment |

Only load trusted, compatible joblib files. See [training](src/models/train_nlp.py), [prediction](src/models/predict_nlp.py), [historical metrics](reports/nlp_evaluation.csv) and [external evaluation](reports/new_products/fresh_product_evaluation.md).

## 🛠️ Local development

For separate API and frontend processes, use Python 3.13 and Node 24. With the virtual environment activated and the database configured, run the following commands.

```sh
python -m pip install -r requirements-demo.txt
docker compose up -d --wait db
python -m src.store
python -m uvicorn src.demo_api:app --port 8012
```

In another terminal, start the React app.

```sh
cd frontend
npm ci
npm run dev -- --port 5186
```

### Checks

From `HypeDecoder/` with frontend dependencies installed, run the test suites and production build.

```sh
python -m unittest discover -s tests
cd frontend
node --test *.test.mjs
npm run build
```

Set `RUN_DB_TESTS=1` only with a prepared test database. Registration is designed for a local demo. Public deployment needs HTTPS, email verification and login rate limiting.

### Project map

| Folder | What lives here |
| --- | --- |
| [frontend](frontend/) | React views and frontend tests |
| [src](src/) | API, accounts, library, catalog import and review cache |
| [features](src/features/) · [preprocessing](src/preprocessing/) | Formula parsing and feature engineering |
| [recommender](src/recommender/) | Similar products and shopping basket |
| [data collection](src/data_collection/) · [new products](src/new_products/) | Store data and fresh-product experiments |
| [reports](reports/) · [docs](docs/) | Results, charts, scoring rules and demo scenarios |
| [scripts](scripts/) · [tests](tests/) | Demo checks and Python tests |
| [archive](archive/) | Earlier labeling and MLflow utilities |
