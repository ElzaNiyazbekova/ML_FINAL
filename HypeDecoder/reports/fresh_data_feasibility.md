# B4 · Can a new product receive the same verdict?

**No, with the current exports.** Both scripts lack a fresh Loves count and linked individual reviews. Record `insufficient_data` until these and the remaining checks pass. This is a local code and schema audit. Live availability and fresh coverage remain unverified.

## Field map

Historical names follow the [dictionary](data_dictionary.md) and README preparation rules. C refers to [scrape_sephora.py](../scripts/scrape_sephora.py), which merges catalog and detail fields into products.jsonl. R refers to [refresh_brand.py](../scripts/refresh_brand.py), which starts from existing data/processed/products.jsonl. Copied fields in R retain their historical meaning.

| Historical name | Fresh name | Unit | Source | Availability |
|---|---|---|---|---|
| product_id | product_id | product ID | C Sephora category linkStore productId | Exported. Detail URL checked against ID. R reuses existing IDs. |
| brand_name, product_name | brand, name, title | text | C listing brandName, displayName and detail heading | Exported for identity checks |
| variation_type, variation_value, variation_desc, size (no historical SKU key) | listing_sku, ingredient_sku, size_displayed | SKU ID, size text | C currentSku.skuId and detail Item and Size | Partial. Require both IDs and equality. Script only rejects mismatches when both exist. |
| primary_category, secondary_category, tertiary_category | catalog_categories, category_path | labels | C requested department and detail JSON-LD breadcrumbs | Partial. Verify breadcrumb mapping to historical product type before grouping. |
| price_usd, sale_price_usd | price_displayed, currency | USD per selected option | C currentSku.salePrice or listPrice | Partial. USD is hardcoded. Verify US currency and positive single-SKU regular price. Sale-first export loses the distinction. |
| No catalog observation column | catalog_observed_at, ingredient_observed_at, ingredient_checked_at | UTC timestamp | C collection clock, R formula source observation | Exported separately. R may reuse cached evidence. No Loves timestamp. |
| ingredients | ingredients_raw, ingredient_status, ingredient_source_url | ingredient text, status, URL | C detail Ingredients panel | Conditional. Presence heuristic cannot establish a usable single formula. |
| ingredients | ingredients_current_raw, formula_status, ingredient_source_url | ingredient text, status, URL | R Sephora or official brand declaration | Conditional for existing products. ingredients_active_raw can fall back to history. Check formula changes before linking reviews. |
| loves_count | absent | product Loves | Neither export measures current Loves | Gap. R inherits historical count. Require a dated comparable product count. |
| catalog rating, reviews → catalog_rating, catalog_review_count | rating, review_count | stars, reviews | C listing rating and reviews | Summary only. Keep separate from cleaned aggregates. |
| review product_id, rating, submission_time | absent | product ID, 1–5 stars, date | Neither script exports review rows | Gap. Need linked dated ratings and enough source fields to reproduce duplicate removal. |
| review_count, mean_rating | unavailable | valid rows, stars | Preparation notebook clean_reviews and aggregate_reviews | Blocked. Recompute from deduplicated valid rows. README proposes at least ten. |

## Selection and unseen products

Proposed candidate source is Sephora US /shop/skincare across all pages, restricted to supported product types. C requests only currentPage. Page order has no verified popularity meaning. For a future sample, require a verified Sephora product-level Loves observation with URL and UTC time for each candidate. No working fresh source for that field was established. Until then, selection by popularity is blocked.

Once available, deduplicate by product ID, sort descending by observed Loves and break ties by product ID. Take the first 500 under the README sample plan and log missing counts and exclusions. This measures accumulated popularity at observation time, not recent growth. Use the frozen category and price-band reference for verdicts. Ranking only the popular subset would change the comparison.

Compare normalized product IDs against the full historical catalog and training IDs. Flag exact matches as repeats, including changed formulas. For different IDs, check normalized brand and base name, variant descriptions, size, available SKU evidence and formula against known families. Separate variants and possible reformulations. Hold ambiguous matches out. Only confirmed distinct families qualify as unseen. Report eligibility separately from novelty.

## Snapshot safeguards

Keep historical processed and interim files read-only. For future collection specify a new empty C --output directory under data/raw/fresh/YYYY-MM-DD/run-id/ so progress and cached details cannot mix dates. Keep products and reviews separate and local. Set --profile to an absolute path outside the repository for either script. Avoid both profile defaults and C's data/sephora default.

Do not run R in the historical workspace. It rewrites data/processed/products.jsonl and products.csv and can update data/processed/hypedecoder.sqlite or data/interim/kaggle/reviews.sqlite. Any later refresh needs an isolated disposable copy with separate data and database paths.

## B5 · Korean skincare pilot · 2026-12-19 UTC

**Decision — leave the external benchmark pending.** None of four products had all required fields. This pilot demonstrates a collection gap. It cannot estimate the yield, time or cost for 500–1,000 eligible products. Keep the historical workflow unchanged.

### What was observed

The local raw files were backups of historical data. A direct request for the innisfree page returned HTTP 403. I stopped direct requests and used publicly indexed Sephora product-page text for a small manual export. The date is the UTC inspection date, not a retailer update timestamp. The four indexed views reported a same-day crawl. A live automated collection run remains unverified.

I selected four Korean skincare moisturizer candidates with a public product ID, SKU query and Ingredients section. This convenience sample tests field availability. Selection did not use historical overlap or a measured popularity ranking. The innisfree and belif descriptions used bestseller language. Treat that as a marketing claim only. The product pages reference Korean skincare or beauty, and Sephora lists [AESTURA in Korean Beauty](https://www.sephora.com/brand/aestura/korean-beauty-products).

| Source and product ID | Requested SKU | Page Item | Historical ID check |
|---|---|---|---|
| [innisfree Green Tea](https://www.sephora.com/product/green-tea-seed-hyaluronic-acid-hydrating-cream-P503891?icid2=moisturizers_productlist_15off_101526_us&skuId=2740520) · P503891 | 2740520 | 2740520 | Repeat |
| [belif Aqua Bomb](https://www.sephora.com/product/belif-the-true-cream-aqua-bomb-with-hyaluronic-acid-niacinamide-P510117?skuId=2747517) · P510117 | 2747517 | 2747517 | Absent by ID. Historical P394639 has the same brand and base name. Hold for family review. |
| [LANEIGE Water Bank](https://www.sephora.com/product/laneige-water-bank-blue-hyaluronic-cream-moisturizer-P482693?country_switch=us&gclsrc=aw.ds&lang=en&om_mmc=ppc-GG_17791296883___2569804__9067609_c&skuId=2569804) · P482693 | 2569804 | 2735843 | Repeat. Exclude the mismatched formula. |
| [AESTURA ATOBARRIER365](https://www.sephora.com/product/atobarrier365-cream-with-ceramides-niacinamide-for-skin-moisture-barrier-repair-P515494?icid2=seop_3_img&skuId=2844942) · P515494 | 2844942 | 2844942 | Absent by ID. Novelty unconfirmed. |

| Check | Observed |
|---|---:|
| Product rows / distinct product IDs | 4 / 4 |
| Dated product pages / ingredient sections with list text | 4 / 4 |
| Ingredient lists with matching URL SKU and page Item | 3 of 4 |
| Exact historical product IDs among 4,092 catalog IDs | 2 of 4 |
| Verified historical tertiary category / verified USD price | 0 / 0 |
| Comparable, sourced, exact Loves counts | 0 of 4 |
| Individual review rows available / products with linked reviews | 0 / 0 |
| All required fields / also meeting the proposed ten-review minimum | 0 / 0 |

In this CSV, listing_sku comes from the requested URL and ingredient_sku comes from the displayed Item on the page with the ingredient list. This checks consistency within the page. It does not independently verify a formulation or its period of use. Dollar amounts and summary displays remain in price_displayed, count_displayed and unlabeled_display. A dollar sign alone does not resolve currency. A rounded, unlabeled number cannot supply exact Loves. Product names alone do not establish the historical breadcrumb. No review export was available, so no rating, submission date or formula linkage could be checked. Zero imported reviews says nothing about how many customers reviewed these products.

**No Overhyped verdict is supported.** The proposed gap needs a popularity rank and a score rank among comparable products. A bestseller description cannot establish either rank.

### Repeat the local check

From HypeDecoder/ with Python 3.10+ and the local files present, run

```bash
python3 src/data_collection/scraper_sephora.py 2026-12-19
```

The importer reads data/raw/pilot_products_2026-12-19.csv and data/processed/product_info.csv. It prints aggregates only. For another authorized export use the same product headers and a new ISO date in the filename and command. Leave unavailable fields blank. Supply price_usd only after verifying the regular USD amount and loves_count only with a same-day product-level source URL. The importer checks field structure. It cannot authenticate source claims.

Optional data/raw/pilot_reviews_YYYY-MM-DD.csv needs product_id, sku, review_id, rating and submission_time (ISO day). Only unique nonblank review IDs linked to the requested product and SKU with integer ratings 1–5 and dates through the pilot day count. Duplicate IDs are held out. This is a feasibility screen. Reproducing historical deduplication and checking review dates against formula changes remain prerequisites. No review file was created for this pilot.

### Before scaling

Obtain an authorized, dated export with explicit US pricing, mapped categories, exact product Loves and dated review rows with variant evidence. Resolve the LANEIGE selection issue, verify the formula applicable to each review and check possible product-family matches. Reserve another collection and validation session to test coverage and throughput before estimating the full collection schedule. Keep all four pilot IDs and related variants out of final evaluation because they informed these checks. Use historical data for Day 5.
