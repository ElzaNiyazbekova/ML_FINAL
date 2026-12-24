# Day 10 · Fresh Product Evaluation (`D5` & `D6`)

**Overall status:** `D5` **BLOCKED (external metrics pending)** · `D6` **DEFERRED**.

The 500-product external dataset is now located in `data/kbeauty_2024_2026/` inside `HypeDecoder/` and was audited directly against the historical catalog (`data/processed/product_info.csv`) and pilot list (`data/raw/pilot_products_2026-12-19.csv`) using `src/models/audit_fresh_benchmark.py`. All 500 products are genuinely unseen by exact ID, normalized `(brand, name)` family, and exact normalized formula, **but 0 / 500 are eligible** for either the frozen reference rule or `v6` NLP evaluation because comparable Sephora `loves_count` and individual dated reviews are missing.

## D5 · Benchmark Preparation & Reconciliation

### 1. Live reconciliation (`data/kbeauty_2024_2026/products_external.csv`)

Run command:

```bash
python3 -m src.models.audit_fresh_benchmark \
  --products data/kbeauty_2024_2026/products_external.csv
```

| Reconciliation step | Count |
| --- | ---: |
| Collected rows | 500 |
| Duplicate `product_id`s | 0 |
| Unique `product_id`s | 500 |
| Excluded — pilot IDs (`pilot_products_2026-12-19.csv`) | 0 |
| Excluded — exact historical `product_id` | 0 |
| Excluded — normalized `(brand, name)` family | 0 |
| Excluded — exact normalized formula | 0 |
| **Remaining unseen products** | **500** |
| Has category (`tertiary_category` in `products_external.csv`) | 477 |
| Has `functional_category` (`products_external_v3.csv` / `features.csv`) | 500 |
| Has positive `price_usd` | 500 |
| Has formula text | 500 |
| Has `loves_count` | **0** |
| Review rows loaded (`fresh_reviews_YYYY-MM-DD.csv`) | **0** |
| Dated ratings (1–5) | **0** |
| Rows with `is_recommended` | **0** |
| Rows with `skin_type` | **0** |
| Unseen products with ≥10 usable English reviews | **0** |
| **Eligible for both frozen rule and `v6`** | **0** |

*Category note:* The 23 rows missing `tertiary_category` in `products_external.csv` are all `lip_treatments`, which are properly mapped in `products_external_v3.csv` and `features.csv` (500/500).

### 2. Sample characteristics & blockers

- **Freshness:** `published_at` spans `2024` (82), `2025` (193), and `2026` (225).
- **Store & currency mix:** `SS` (343), `KS` (155), `SA` (1), `PL` (1); 345 USD and 155 EUR (converted at fixed 1.1306 USD/EUR).
- **Price (`price_usd`):** \$3.00–\$102.00 (mean \$22.11, median \$21.99, IQR \$18.03–\$24.99).
- **Missing unit price / size:** `size_ml` and `price_per_ml` are missing in 84 / 500 (16.8%) rows in `features.csv`.
- **Categories (12):** `face_serums` (85), `toners` (85), `moisturizers` (84), `cleansers` (74), `sunscreens` (47), `mists_essences` (36), `lip_treatments` (23), `face_masks` (22), `eye_treatments` (21), `exfoliators` (18), `acne_treatments` (3), `face_oils` (2).
- **Target columns in `products_external_v3.csv`:** `review_count`, `hype_gap`, `hype_gap_v3`, `review_score_v3`, `product_score_v3`, `popularity_percentile_v3`, `score_percentile_v3`, and all `verdict_*` / `target_*` columns have **0 / 500 non-null values** (only `ingredient_score` is populated: 500/500).
## External evaluation is pending

The product export alone has no comparable Loves counts or linked review histories. A supervised check needs a comparable popularity measure and dated ratings for the reference rule, plus complete cleaned histories with at least ten usable English texts per product for v6. Separate pilot review samples do not establish full coverage. Author recommendation flags are needed for a separate review polarity evaluation. Skin type is optional for the overall verdict.

The reported v6 accuracy and macro F1 are historical cross-validation results. External performance and individual disagreements remain unmeasured.
