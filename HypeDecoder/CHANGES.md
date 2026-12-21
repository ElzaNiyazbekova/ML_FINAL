# HypeDecoder handoff | C4 through C8

## 1. What changed

The current method is frozen at v1.1. The handoff supplied code, documentation and aggregate results. Keep local datasets, generated tables and notebook outputs private.

| Task | Work and result |
|---|---|
| C4 | Defined ingredient coverage for moisturizers. A recognized humectant, emollient or occlusive earns one point per group. Divide the total by three and multiply by 100. The rubric documents both versions and their sources. |
| C5 | Joined parsed ingredients and valid review summaries by product ID. Of 4,092 products, 386 were moisturizers, 355 had usable ingredients, 350 had enough reviews and 322 had both (83.4% of moisturizers). Review score = 25 × (mean rating − 1). |
| C6 | Product score = 0.70 × ingredient score + 0.30 × review score. Rank loves and product scores separately by category and price. The groups below $30, $30 to below $60 and $60 or more contain 45, 127 and 150 products. Use ascending ranks, average ties and calculate 100 × (rank − 1) / (group size − 1). Subtract the score percentile from the popularity percentile without rounding. |
| C7 | Assign Worth it for gaps ≤ −20, Mixed strictly between −20 and +20, and Overhyped for gaps ≥ +20. Keep all 4,092 IDs. The 3,770 unscored products have blank verdicts and exclusion reasons. |
| C8 | Compared nine settings and froze option E before external evaluation. Use rubric v1.1, weights 70/30, thresholds ±20, at least 10 valid reviews and at least 20 products per group. Both metrics must vary. The saved reference reproduced both percentiles, gaps and verdicts for all 322 products exactly. |

For unseen products, use the saved distribution in the same category and band. Keep the stored percentile on an exact match, interpolate linearly between points and clip strictly outside the range to 0 or 100. Never insert the new item into the reference.

### Results for the 322 products with both scores

| Rubric | Ingredient 0 | 33.33 | 66.67 | 100 | Worth it | Mixed | Overhyped |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1.0 | 4 | 84 | 136 | 98 | 100 | 129 | 93 |
| v1.1 | 0 | 5 | 87 | 230 | 105 | 118 | 99 |

The following counts apply at each tested ingredient/review split (60/40, 70/30 and 80/20). Changes are relative to each version's own 70/30, ±20 baseline.

| Version | Threshold | Worth it | Mixed | Overhyped | Changed | Changed within one point of either baseline cutoff |
|---|---|---:|---:|---:|---:|---:|
| v1.0 | ±15 | 117 | 99 | 106 | 30 (9.32%) | 8 of 12 |
| v1.0 | ±20 | 100 | 129 | 93 | 0 | 0 of 12 |
| v1.0 | ±25 | 88 | 148 | 86 | 19 (5.90%) | 4 of 12 |
| v1.1 | ±15 | 117 | 96 | 109 | 22 (6.83%) | 5 of 14 |
| v1.1 | ±20 | 105 | 118 | 99 | 0 | 0 of 14 |
| v1.1 | ±25 | 89 | 149 | 84 | 31 (9.63%) | 9 of 14 |

With group minimum 20, review minimums of 5, 10 and 20 covered 333, 322 and 303 products. At 10 reviews, group minimums of 10, 20 and 30 retained 322. A minimum of 50 excluded all 45 budget products. Ten reviews balanced coverage against rating reliability. We retained the pre-specified thresholds to avoid tuning to class balance. The weights reflect project priorities.

## 2. How v1.0 became v1.1

Drunk Elephant Protini Polypeptide Firming Refillable Moisturizer (catalog ID redacted for sharing) originally scored 33.33. Its parsed list contained emollients and an occlusive that v1.0 missed. We screened the 60 most frequent unmatched tokens across eligible products plus the full 58-token Protini list. Of 100 distinct tokens, two already matched, 28 qualified and 70 remained excluded. Protini reached 100.

Accept an explicit role in [Table 1 of the 2022 review](https://www.mdpi.com/2079-9284/9/3/61) or the COSMILE function field. General conditioning or other unrelated roles alone do not qualify. A co-listed solvent or emulsifier role does not disqualify a match. Use one group per token. Table 1 takes precedence in row order (emollient, humectant, occlusive). Otherwise use humectant, emollient, occlusive priority. Propylene glycol moved from humectant to emollient. See [the rubric](docs/ingredient_scoring.md) for the source of each addition.

- Humectants (12) — `bacillus/ folic acid ferment filtrate extract`, `camellia sinensis leaf extract`, `histidine`, `isomalt`, `lactic acid`, `pca`, `propanediol`, `sclerocarya birrea seed oil`, `sodium hyaluronate`, `sodium lactate`, `sodium pca`, `trehalose`.
- Emollients (13) — `behenyl alcohol`, `caprylyl glycol`, `cetearyl alcohol`, `cetearyl olivate`, `coco-caprylate/caprate`, `coconut alkanes`, `dicaprylyl carbonate`, `glyceryl caprylate`, `helianthus annuus (sunflower) seed oil`, `isohexadecane`, `linoleic acid`, `linolenic acid`, `squalane`.
- Occlusives (3) — `caprylic/capric triglyceride`, `lecithin`, `stearic acid`.

Ingredient scores changed for 168 products. Gaps moved by more than five points for 263. Verdicts changed for 137 of 322 (42.55%), including four moves from Overhyped to Worth it. Peer movements can change a product's rank even if its own score stays the same.

## 3. Local integration

The preparation notebook retains C2 and C3 and adds C5 through C8. The two original rank references remain unchanged. Both versions of the historical tables were regenerated locally and checked against their respective references. The current scorer uses v1.1. The archived comparison uses the superseded v1.0 token table and has the suffix `_v1_0`.

Follow [the reproduction steps](README.md#reproduce-days-6-and-7) for the local workflow. Keep the interim inputs and rank reference available privately. The notebooks and figures use lavender and pastel green.
