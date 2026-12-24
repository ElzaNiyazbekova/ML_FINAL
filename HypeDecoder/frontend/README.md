# Local HypeDecoder demo

## Docker Compose

Run commands from HypeDecoder. Install Docker with Compose v2 and start
the Linux engine. On first setup only, copy .env.example to .env and set
POSTGRES_PASSWORD to a unique value. Never commit .env. Stop any native
Vite and Uvicorn servers using ports 5186 and 8012 first.

```sh
docker compose up --build
```

For background operation use `docker compose up -d --build --wait`.
Open http://localhost:5186 and http://localhost:8012/docs. Ports are
bound to loopback. This development stack uses Vite and Uvicorn reload.
Source edits in frontend/src and src are mounted read-only into the
containers. Rebuild after dependency changes. Use `docker compose logs -f`
to follow startup and `docker compose down` to stop and retain PostgreSQL.
The -v option deletes the database volume.

Before first startup, obtain at least one snapshot separately. Git excludes datasets.
The web app uses only Sephora products. External snapshots are excluded.
For Sephora include data/labeled/products_labeled_v3.csv,
data/interim/ingredient_features.csv and optionally data/interim/reviews_by_skin_type.csv.
The backend also requires data/interim/reviews_clean.parquet. On first startup,
it computes sentiment aggregates for products with at least ten usable reviews.
Allow several minutes. The local .cache directory stores only aggregate scores
and counts. Clear reviews-*.json there after changing product IDs and restart
the backend. Changes to the model or the Parquet modification time invalidate
the cache automatically on restart.

Manual analysis accepts 10 to 100 English reviews, one per line. Use the full
review history where possible. A sample changes the volume and sentiment
features. The API discards submitted texts after inference. Only catalog
predictions with a product ID can be rerun directly from history.

## Native development with PostgreSQL in Docker

Use Python 3.13, Node 24 and Docker Compose. Run from HypeDecoder with
the Python virtual environment activated. For the first installation
copy .env.example to .env and set a unique POSTGRES_PASSWORD before
initializing the volume. Keep .env local.

```sh
python -m pip install -r requirements-demo.txt
docker compose up -d --wait db
python -m src.store
python -m src.review_cache
python -m uvicorn src.demo_api:app --port 8012
```

In another terminal from HypeDecoder:

```sh
cd frontend
npm ci
npm run dev -- --port 5186
```

Open http://localhost:5186. Vite proxies /api to localhost:8012.
API docs are at http://127.0.0.1:8012/docs.
Use npm run build for a production bundle. A deployment needs its own
/api reverse proxy.

The database uses a named Docker volume. Run python -m src.store after
snapshot updates. It creates missing tables and upserts available
Sephora products by ID. Missing datasets are skipped, old rows retained.
The local database stores product snapshots and versioned predictions.
Deleting a prediction removes its wishlist entry.

## Accounts in the local demo

Open http://localhost:5186/#profile to register or sign in. Registration
moves this browser's guest analyses and wishlist to the new account.
Signing into an existing account keeps guest history separate. Clearing
cookies loses access to anonymous history. Registered users can sign back in.
Sessions expire after 14 days. Change the display name, skin type and
default budget in My profile. Changes in Analyze alone apply to that visit.

Use a unique demo password of at least 12 characters. Email ownership
verification, password recovery and login rate limiting are outside the
local demo. Address these and configure HTTPS before public deployment.

## Model updates

Replace models/v6/nlp_verdict.joblib with a trusted compatible bundle and run
`docker compose up -d --force-recreate --wait backend`. The API expects
the v6 sentiment classifier, product pipeline, feature_schema,
supported_categories, label_names keyed by integer class and model_version.
The decision threshold is 0.5. Use a distinct version for each release.
Existing predictions retain their original labels and versions.

For integration tests set RUN_DB_TESTS=1 and run
`python -m unittest discover -s tests -p "test_*api.py"` from HypeDecoder
against an initialized development database with the Sephora snapshot.

## Comparing v6 products

The web API uses data/processed/product_info.csv for snapshot stock status and
data/interim/cv_folds_v2.csv to exclude known product families. If the family ID
is missing, the app checks normalized brand and name and excludes identical
ingredient sets. Restart the backend after updating these files. Skin ratings
require data/interim/reviews_by_skin_type.csv and at least ten ratings per group.

The comparison shows up to three alternatives within budget. It ranks eligible
products by Jaccard similarity of ingredient names, then by skin rating and price.
A model score above 50% for Worth it qualifies a candidate. Similarity ignores
ingredient amounts. Product prices, stock and reviews are historical.

## US Sephora import

Set RAPIDAPI_KEY, RAPIDAPI_HOST and RAPIDAPI_MONTHLY_LIMIT in .env as in .env.example.
Run docker compose up -d --build. For trusted local use only. Pasting a US Sephora
product URL in Decode a new product sends requests to Happy Endpoint through RapidAPI.
Check the category, variant and ingredient list before predicting.
Each uncached product consumes one details request and one request per 100 reviews,
plus retries. The importer stops on 403 or incomplete pagination. It filters for
English text and matching product IDs, deduplicates review IDs and requires 10 texts.

PostgreSQL stores one shared request counter per host, reconciled with RapidAPI
headers. The app caps requests at 240 per billing period or a lower configured
limit. Other clients sharing the key can consume quota outside this guard.
Cache entries contain metadata and model-specific aggregates for reuse for 24 hours.
Raw reviews are not persisted. Analysis tokens are session-bound for 15 minutes.
