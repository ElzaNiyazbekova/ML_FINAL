# Historical data dictionary

Source files are local under `data/processed/`. Types are intended logical types. Missing counts include empty and whitespace-only cells before cleaning or deduplication. Zero is a value. Keep IDs as strings. Join many reviews to one product on `product_id`.

## Catalog · product_info.csv · 4,092 product rows

| Historical name | Type | Unit | Missing | Meaning and use |
|---|---|---|---:|---|
| product_id | string | ID | 0 | Product key for joins and overlap checks |
| product_name | text | name | 0 | Display name for identity checks |
| brand_id | string | ID | 0 | Brand key for grouping |
| brand_name | text | name | 0 | Brand label for matching |
| loves_count | integer | Loves | 0 | Popularity input for ranking |
| rating | decimal | stars | 60 | Catalog average for comparison only |
| reviews | integer | reviews | 60 | Catalog total for comparison only |
| size | text | displayed size | 442 | Package size helps distinguish variants |
| variation_type | text | category | 344 | Variant dimension for matching |
| variation_value | text | label | 410 | Selected option for matching |
| variation_desc | text | description | 2,935 | Extra variant details for disambiguation |
| ingredients | serialized text | lists | 141 | Formula input, may contain multiple variants |
| price_usd | decimal | USD | 0 | Catalog price for comparison bands |
| value_price_usd | decimal | USD | 4,049 | Stated value, separate from band price |
| sale_price_usd | decimal | USD | 3,953 | Discount price for promotion checks |
| limited_edition | flag | 0/1 | 0 | Limited release status for context |
| new | flag | 0/1 | 0 | Listing novelty at snapshot, insufficient to prove unseen status |
| online_only | flag | 0/1 | 0 | Sales channel restriction for context |
| out_of_stock | flag | 0/1 | 0 | Stock status at snapshot |
| sephora_exclusive | flag | 0/1 | 0 | Retail exclusivity for context |
| highlights | serialized text | tags | 871 | Product claims for reference |
| primary_category | text | category | 0 | Department for scope filtering |
| secondary_category | text | category | 0 | Subgroup for taxonomy checks |
| tertiary_category | text | category | 292 | Product type for peer ranking |
| child_count | integer | variants | 0 | Number of child options for ambiguity checks |
| child_max_price | decimal | USD | 2,474 | Upper child price for range checks |
| child_min_price | decimal | USD | 2,474 | Lower child price for range checks |

## Reviews · five reviews_*.csv files · 1,076,283 submitted rows

| Historical name | Type | Unit | Missing | Meaning and use |
|---|---|---|---:|---|
| (unnamed) | integer | row index | 0 | Technical export index excluded from duplicate comparison |
| author_id | string | ID | 0 | Local reviewer identifier for duplicate checks |
| rating | integer | stars 1–5 | 0 | Individual rating for valid count and mean |
| is_recommended | flag | 0/1 | 165,956 | Training and evaluation label for review polarity in v6. Missing responses stay unlabeled |
| helpfulness | decimal | proportion | 555,282 | Reported helpfulness for context |
| total_feedback_count | integer | votes | 0 | All feedback for consistency checks |
| total_neg_feedback_count | integer | votes | 0 | Negative feedback component |
| total_pos_feedback_count | integer | votes | 0 | Positive feedback component |
| submission_time | date | calendar day | 0 | Review submission date for validation |
| review_text | text | free text | 1,429 | Local review body for duplicate checks and v6 text analysis. Keep individual texts private |
| review_title | text | free text | 305,667 | Local heading for duplicate checks |
| skin_tone | text | category | 167,244 | Optional reviewer attribute for coverage checks |
| eye_color | text | category | 206,597 | Optional reviewer attribute for coverage checks |
| skin_type | text | category | 109,565 | Review subgroup, retain unknown in overall mean |
| hair_color | text | category | 222,948 | Optional reviewer attribute for coverage checks |
| product_id | string | ID | 0 | Foreign key to catalog |
| product_name | text | name | 0 | Listing label for join checks |
| brand_name | text | name | 0 | Brand label for join checks |
| price_usd | decimal | USD | 0 | Review table price for cross-checking |

## Reproduce missing counts from HypeDecoder/

```bash
python3 - <<'PY'
import csv, glob
for paths in [['data/processed/product_info.csv'], sorted(glob.glob('data/processed/reviews_*.csv'))]:
    assert len(paths) == (1 if 'product_info' in paths[0] else 5)
    n = 0
    for path in paths:
        with open(path, encoding='utf-8-sig', newline='') as stream:
            rows = csv.reader(stream)
            header = next(rows)
            if not n:
                names, missing = header, [0] * len(header)
            assert names == header
            for row in rows:
                assert len(row) == len(names)
                n += 1
                for i, value in enumerate(row):
                    if not value.strip():
                        missing[i] += 1
    print(n, dict(zip(names, missing)))
PY
```
