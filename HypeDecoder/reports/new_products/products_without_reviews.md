# Products without enough reviews

413 of the 500 external products have fewer than 10 collected reviews. The system gives none of them a verdict. Instead it shows what their ingredients do and which Sephora products have a similar formula.

| Part | Coverage |
| --- | --- |
| Ingredient analysis | 413 of 413 products, 96% of ingredient entries explained |
| Similar Sephora product found | 217 of 413 products (26 close, 191 partial) |
| No similar product found | 196 of 413 products |
| Own verdict | 0 of 413 products |

## Review coverage

| Status | Products |
| --- | --- |
| Not enough reviews (none collected) | 402 |
| 10 or more reviews collected | 79 |
| Not enough reviews (fewer than 10) | 11 |
| Reviews collected under another listing | 8 |

10 reviews is the minimum the project already uses for a v6 prediction. "Under another listing" means that the same product, sometimes in another size, was collected separately and has at least 10 reviews there. Those 8 pairs were matched by hand from the brand and name, and are left out of the 413. Medicube Triple Collagen Toner 4.0 and Cream 4.0 and beplain Chamomile pH-Balanced Lotion resemble reviewed products too, but may be different versions, so they stay in.

| Category | Products | Not enough reviews |
| --- | --- | --- |
| toners | 85 | 64 |
| moisturizers | 84 | 61 |
| cleansers | 74 | 60 |
| face_serums | 85 | 58 |
| sunscreens | 47 | 45 |
| mists_essences | 36 | 36 |
| lip_treatments | 23 | 23 |
| face_masks | 22 | 22 |
| eye_treatments | 21 | 21 |
| exfoliators | 18 | 18 |
| acne_treatments | 3 | 3 |
| face_oils | 2 | 2 |

## Ingredient analysis

Every external product has an ingredient list. The table counts products with at least one ingredient of each kind. UV filters are counted only in sunscreens, because elsewhere they are mostly pigments or stabilisers.

| Function | Meaning | Products | Most common |
| --- | --- | --- | --- |
| humectant | Draws water into the skin | 404 | butylene glycol, 1,2-hexanediol, glycerin |
| soothing | Used to calm the skin | 347 | niacinamide, allantoin, centella asiatica extract |
| antioxidant | Helps protect the skin or the formula from oxidation | 284 | tocopherol, tocopheryl acetate, camellia sinensis leaf extract |
| brightening | Used to even out skin tone | 207 | niacinamide, glutathione, ascorbic acid |
| barrier lipid | Skin-type lipid that supports the barrier | 167 | ceramide np, cholesterol, ceramide ap |
| exfoliant | Loosens dead skin cells | 110 | gluconolactone, capryloyl salicylic acid, salicylic acid |
| peptide | Peptide, used as a skin conditioner | 105 | acetyl hexapeptide-8, copper tripeptide-1, palmitoyl pentapeptide-4 |
| occlusive | Forms a layer that slows water loss | 97 | hydrogenated polyisobutene, polyisobutene, synthetic wax |
| nucleic acid | DNA-derived ingredient (PDRN type), used as a skin conditioner | 61 | sodium dna, hydrolyzed sodium dna, hydrolyzed dna |
| blemish | Used against blemishes | 43 | salicylic acid, zinc pca, azelaic acid |
| retinoid | Vitamin A type or retinol-like ingredient for texture and lines | 42 | retinol, bakuchiol, retinal |
| uv filter | Filters UV light | 41 | ethylhexyl triazone, diethylamino hydroxybenzoyl hexyl benzoate, bis-ethylhexyloxyphenol methoxyphenyl triazine |

17% of ingredient entries were explained by the project's own dictionary, 17% by project entries whose function was changed for display, 37% by names added for this analysis, 25% by the form of the name (for example "seed oil") and 4% were not recognised. The added and changed entries come from general cosmetic-chemistry knowledge and were not checked one by one against a published source. An example of a change is citric acid, shown as a pH adjuster instead of an exfoliant. The project's own dictionary file was not edited.

4 of the 45 sunscreens have no UV filter in the shop's ingredient list. A sunscreen needs one, so those lists are probably incomplete, and their analysis and matches are less reliable. Other lists may have gaps that are harder to notice.

An ingredient list shows what is in a product, not how much. It cannot show that a product works.

## Similar Sephora products

Each product was compared with the Sephora products in its category (1,613 in total). Overlap is the number of shared ingredients divided by all ingredients in both products. The verdict comes from the project's 70/30 reference rule and **belongs to the Sephora product, not to the new one**.

- **Close (0.30 or more):** 26 products.
- **Partial (0.20 to 0.29):** 191 products.
- **No similar product found (under 0.20):** 196 products.

Two random Sephora products in the same category have a median overlap of 0.09, and 2% of pairs reach 0.20. The cutoffs were chosen by looking at these overlaps, so they are a reasonable convention and not a proven boundary. Even the best match shares less than half of the combined ingredients: the highest overlap is 0.41.

Verdicts of the closest Sephora products: Worth it 97, Mixed 89, Overhyped 31. This is not a forecast for the new products.

Twelve highest overlaps:

| New product (no verdict) | Closest Sephora product | Overlap | Shared | Verdict of the Sephora product |
| --- | --- | --- | --- | --- |
| epii New Skin Toner Snow Mushroom & PHA | LANEIGE Water Bank Blue Hyaluronic Revitalizing Toner | 0.41 | 13 | Mixed |
| Etude House Baking Powder BB Deep Cleansing Foam | innisfree Volcanic Pore Clearing Facial Cleanser with AHA + BHA | 0.38 | 15 | Worth it |
| ROUND LAB Pine Cica Ampoule | Dr. Jart+ Cicapair Tiger Grass Serum | 0.37 | 18 | Overhyped |
| MIXSOON Hyaluronic Acid Toner Pad | LANEIGE Water Bank Blue Hyaluronic Revitalizing Toner | 0.35 | 11 | Mixed |
| Anessa Mineral UV Sunscreen Mild Gel for Sensitive Skin SPF35 PA+++ | Shiseido Urban Environment Oil-Free Mineral Sunscreen Broad-Spectrum SPF 42 | 0.35 | 22 | Worth it |
| AESTURA Atobarrier 365 Cream Mist | LANEIGE Cream Skin Mist | 0.35 | 8 | Mixed |
| SUNGBOON EDITOR Deep Collagen Power Boosting Cream In Serum | First Aid Beauty Bounce-Boosting Serum with Collagen + Peptides | 0.35 | 25 | Worth it |
| Dr. Althea Pore Refresh Grinding Cleansing Balm | belif Aqua Bomb Cleansing Balm | 0.35 | 18 | Mixed |
| VT Cosmetics Red Booster Reedle Shot 100 | Dr. Jart+ Cicapair Tiger Grass Serum | 0.34 | 21 | Overhyped |
| Kaine Hyaluronic Cooling Booster Gel | MERIT Great Skin Instant Glow Serum with Niacinamide and Hyaluronic Acid | 0.34 | 13 | Mixed |
| ROUND LAB Birch Juice Mild-Up Sunscreen | Dr. Jart+ Every Sun Day Mineral Sunscreen SPF 50+ | 0.33 | 15 | Mixed |
| Niche Beauty Lab Transparent Lab Retinal Age Reverse Cream | First Aid Beauty Ultra Repair Hydra-Firm Night Cream | 0.33 | 19 | Mixed |

## Can the similar product's verdict be passed on?

No. This was tested on Sephora products, where the verdicts are known:

| Comparison | Overlap | Sephora products | Same verdict | Expected by chance |
| --- | --- | --- | --- | --- |
| Closest formula, any brand | all | 1613 | 42% | 34% |
| Closest formula, any brand | overlap 0.20+ | 1209 | 42% | 34% |
| Closest formula, any brand | overlap 0.30+ | 501 | 47% | 34% |
| Closest formula, other brand | all | 1613 | 37% | 34% |
| Closest formula, other brand | overlap 0.20+ | 1014 | 37% | 34% |
| Closest formula, other brand | overlap 0.30+ | 150 | 38% | 33% |

Between different brands, which is the situation for nearly all new products, the closest formula has the same verdict only slightly more often than chance. The result is stronger when products of the same brand are allowed. So a similar formula is useful as a comparison, but it does not tell us whether the new product is worth it.

## Files

Run `python3 -m src.new_products.no_review_products` from the HypeDecoder folder to rebuild everything.

- `data/new_products/no_reviews/no_review_products.xlsx`: all results in one workbook
- `data/new_products/no_reviews/no_review_products.csv`: one row per product
- `data/new_products/no_reviews/no_review_ingredients.csv`: every ingredient and its function
- `data/new_products/no_reviews/no_review_similar.csv`: up to 3 Sephora matches per product
- `data/new_products/no_reviews/no_review_coverage.csv`: review status of all 500 products

No model was trained or run, and the website, API and saved models were not changed.
