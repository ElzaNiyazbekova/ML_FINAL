# Day 12 · Recommendations and basket budgets (E3 and E4)

## Reproduce the local checks

Run from HypeDecoder with the project requirements, the private historical data and the saved v6 bundle.

```bash
python -m unittest discover -s tests
python -m scripts.recommendation_demo
```

The existing command-line demo picks example IDs from historical labels. The recommender evaluates the original items and all eligible replacements using v6. The reference verdict stays in the catalog for comparison. Mixed and Overhyped share one positive flag. Missing model evidence cannot qualify an alternative as Worth it.

On first use, `src/recommender/evidence.py` reads the v2 ingredient tokens, v4 cohort, cleaned review parquet and `models/v6/nlp_verdict.joblib`. It caches aggregate flags and counts under `.cache/day12/`. The cache depends on the local model, data and feature code. No retraining is needed. The recommendation module adds historical stock and ratings from `products_merged.csv` and `reviews_by_skin_type.csv`.

## Evidence checks

The frozen model analyzed 896,080 usable English texts across 1,613 products in 12 categories. It assigned 694,669 positive and 201,411 negative review polarities. The resulting catalog contained 1,004 flagged products and 609 Worth it products. These are fitted-model outputs on historical data. For held-out metrics use [the v6 evaluation](../reports/nlp_verdict.md).

The overall verdict uses all available reviews. The selected skin type provides a rating tie-breaker only with at least ten matched ratings. Display positive and negative counts only with at least ten usable texts for that group. There were 5,175 qualifying product and skin-type pairs, including 1,510 combination, 1,297 dry, 1,223 normal and 1,145 oily. Reviews without a known type contribute to the overall analysis.

## Jaccard Similarity Check (`E3`)

- Inputs: `["water", "glycerin", "niacinamide"]` vs `["water", "glycerin", "squalane"]`
- Shared (`|A ∩ B|`): `2` (`['glycerin', 'water']`)
- Union (`|A ∪ B|`): `4`
- Observed similarity: **`0.5000`** (`ingredient overlap (Jaccard)`). Empty ingredient sets return `(None, [])` and are never scored.

## Which alternatives qualify?

Use the same functional category and a v6 Worth it result. Exclude the original ID, the entire known family, out-of-stock products and empty formulas. Rank ingredient overlap to four decimal places, then the supported skin-type mean, then price and ID. Show the shared INCI names, evidence count and unit-price change. Ingredient overlap cannot establish equivalent effectiveness. Prices compare packages. Sizes can differ.

## Budget search

Aggregate duplicate IDs and preserve each line's full quantity. A line can stay unchanged or switch to one eligible alternative. Search all such choices with dynamic programming in integer cents. Keep the best score per subtotal and discard any state equaled or beaten by a cheaper state. First maximize the number of flagged lines replaced, then total Jaccard overlap, then supported skin ratings. Break remaining ties by lower total cost. The old search limits remain accepted for compatibility and never truncate the search. Frontiers can grow for very large baskets. The search assumes independent line choices without stock quantity limits or discounts.

The lowest achievable total is the sum of the cheapest option on each line, including the option to keep it. If it exceeds the budget, return the shortfall and no proposed cart. Otherwise return a separate proposal. Spending more than the original is possible within budget. A negative savings value means the proposal costs more.

## Verified examples

| Scenario | Input | Observed result |
| --- | --- | --- |
| Single replacement | 1 × P375854, oily skin, $400 budget | P480162 at $60. Overlap 0.1525, 38 oily ratings averaging 4.58/5, 34 positive and 4 negative texts. Savings $340. |
| Multiple quantities | 2 × P375854 and 1 × P461949, combination skin, $1,225 budget | 2 × P480162 at $60 and 1 × P501178 at $45. Total $165, savings $1,060. |
| Sparse evidence | The Intensive Revitalizing Mask, oily skin | P416538 and P173622 have five and four matched ratings. Both means are withheld. P415620 has 46 ratings averaging 4.46/5. |
| No affordable basket | 2 × P375854, $5 budget | Original $800. Cheapest eligible basket $30. Shortfall $25. Original unchanged. |
| Previously missed option | 2 × P375854, $50 budget | 2 × P427641 at $20, total $40. The $30 minimum is also feasible. The $40 basket ranks higher on overlap. P427641 is a mini size. |

Reproduce the additional budget check with the recommendation module alone.

```python
from src.recommender.similarity import optimize_cart

result = optimize_cart([{"product_id": "P375854", "quantity": 2}], budget=50)
print(result["status"], result["revised_total"], result["cheapest_possible_total"])
```

The Day 12 tests also compare the optimizer with a brute-force search on 50 deterministic synthetic baskets and check invalid quantities, budgets, duplicate lines, source and candidate flags, unavailable alternatives, subgroup thresholds and inference parity across categories.
