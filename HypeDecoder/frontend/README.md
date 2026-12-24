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
For K-beauty place sources.csv and features.csv under data/external/kbeauty_2024_2026/.
For Sephora include data/labeled/products_labeled_v3.csv,
data/interim/ingredient_features.csv and optionally data/interim/reviews_by_skin_type.csv.
The backend reads data/ and models/ from the host. Use a relative MODEL_PATH
under models/ and run `docker compose up -d --force-recreate --wait backend`
after changing the model or its configuration.

## Native development with PostgreSQL in Docker

Use Python 3.13, Node 24 and Docker Compose. Run from HypeDecoder with
the Python virtual environment activated. For the first installation
copy .env.example to .env and set a unique POSTGRES_PASSWORD before
initializing the volume. Keep .env local.

```sh
python -m pip install -r requirements-demo.txt
docker compose up -d --wait db
python -m src.store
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
snapshot updates. It creates missing tables and upserts available K-beauty
and Sephora products by ID. Missing datasets are skipped, old rows retained.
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

Set MODEL_PATH in HypeDecoder/.env to a trusted joblib bundle relative to
HypeDecoder or an absolute path. Restart the API after changes. The bundle
must include pipeline, feature_schema, supported_categories, threshold,
label_names and model_version. It must use compatible preprocessing modules,
predict_proba and binary classes 0 and 1. Provide a distinct model_version
for each release. Existing predictions retain their original labels and versions.

For integration tests set RUN_DB_TESTS=1 and run
`python -m unittest discover -s tests -p "test_*api.py"` from HypeDecoder
against an initialized development database with COSRX products.
