# HypeDecoder UI

From frontend/ run:

```sh
npm ci
python prepare_search.py
npm run dev
```

Run the Python script again after updating the datasets. It uses the local
K-beauty sources and features, Sephora v3 labels, ingredient features and
optional review aggregates by skin type. Missing datasets are skipped.
Manual entry works without the index. The generated public/products.json
is ignored by git and will be served to visitors and copied into dist by Vite.
Keep this demo local.

Run `npm run build` to type-check and bundle. For predictions install requirements-demo.txt and run python -m uvicorn src.demo_api:app --port 8012 from HypeDecoder in a second terminal. Requires models/unified_v3_2.joblib and its original src/features/formula_patterns.py. Vite proxies /api to the local server.
