# Local HypeDecoder demo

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
History, wishlist and stats use an anonymous HTTP-only cookie. Clearing it
loses access to the guest history. Deleting a prediction removes its wishlist entry.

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
