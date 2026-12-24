# Ingredient evidence

The historical rule combines ingredient evidence with review stars. The [v6 analysis](../reports/nlp_verdict.md) separately reads existing review text and combines its polarity with INCI names and category-specific ingredient functions. The 70/30 weights apply to the reference rule.

## C1 · Historical formula formats

Run the read-only inspection from HypeDecoder/ with standard Python 3.

```bash
python3 -B src/preprocessing/ingredients_parser.py
```

The [inspection](../src/preprocessing/ingredients_parser.py) reads only `data/interim/products_merged.csv`. It checks product ID uniqueness and examines the outer list in each nonblank `ingredients` cell using `ast.literal_eval`. It prints counts without creating tokens, features or scores.

### Historical audit comparison

| Cell shape | First audit | C1 | Difference |
|---|---:|---:|---:|
| Empty or whitespace only | 141 | 141 | 0 |
| List with one string | 3,534 | 3,534 | 0 |
| List with multiple strings | 417 | 417 | 0 |
| Total unique products | 4,092 | 4,092 | 0 |

All 3,951 nonblank cells decoded as nonempty lists of strings. This checks the container only. The number of strings does not establish how many formulas are present or usable.

### Evidence from individual products

Excerpts below retain source spelling. Counts in this section overlap. Each product counts once per matching pattern across all its entries.

| Format | Product and excerpt | Implication |
|---|---|---|
| Blank | `P282935` has an empty field | Preserve the product and record missing evidence. |
| One entry | `P296413` starts with `Water, Sodium Cocoyl Isethionate, Glyceryl Stearate SE` | One string contains many ingredients in order. |
| Shade labels | `P409118` has 23 entries. The first is `Tempera:`, the second starts with `Mica, Dimethicone` and the third is `Buon Fresco:`. | A heading can occupy its own entry. Counting each entry as a formula overcounts shades. |
| Possible fragments | `P467602` has three entries. The first ends in `Pentylene` and the next starts with `Glycol, Glyceryl Stearate SE`. | This may be a broken line. Keep the boundary until the source confirms the intended reading. |
| Semicolons | `P398965` starts with `Polybutene; Hydrogenated Polyisobutene; Dextrin Palmitate`. `P122718` contains `&lt;ILN46335&gt;`. | 23 products contain a semicolon, 20 at depth zero in at least one entry. HTML entities and prose can also contain semicolons. |
| Nested parentheses | `P296413` includes `Hamamelis Virginiana Water (Hamamelis Virginiana (Witch Hazel) Water)`. | 79 products match the nested-pair pattern. Closing the inner pair leaves the outer pair open. |
| Optional colorants | `P441817` includes `Aluminum Hydroxide; May Contain: Ci 77891/Titanium Dioxide`. `P398965` includes `[+/- Titanium Dioxide (Ci 77891)`. | 641 products contain the case-insensitive phrase “may contain” and 431 contain a bracketed `+/-` or `+-` marker. Preserve optional content separately. |

### Why a comma split fails

In `P421277`, splitting `Water (Aqua, Eau)` at every comma produces `Water (Aqua` and `Eau)`. Both fragments lose the relationship between the ingredient and its alternate names. A comma inside a simple parenthesis pair occurs in 826 products.

The same product also contains `1,2-Hexanediol`. The [parser](../src/preprocessing/ingredients_parser.py) protects the numeric prefix before splitting top-level separators. It keeps optional colorants separate and rejects ambiguous variant lists.

## C3 · Parser quality review

Run the C2 build cell followed by the C3 cells in [02_data_preparation.ipynb](../notebooks/02_data_preparation.ipynb). The notebook checks the original IDs and ingredient text, reports the status counts, and compares raw excerpts with tokens. The input remains `data/interim/products_merged.csv`. Only the derived `ingredient_features.csv` is regenerated.

### Catalog reconciliation

| Department | Parsed | Ambiguous | Missing | Malformed | Total |
|---|---:|---:|---:|---:|---:|
| Skincare | 1,945 | 115 | 71 | 9 | 2,140 |
| Makeup | 1,495 | 346 | 70 | 41 | 1,952 |
| All products | 3,440 | 461 | 141 | 50 | 4,092 |

The most frequent exclusions were multiple entries (417), blank cells (141), unresolved headings or markup (30) and unclosed brackets (21). All 652 excluded products retain a reason, the original field, empty arrays and a blank count. Neither token column contains empty strings. An `ok` status means the declaration passed structural checks. Scoring eligibility still requires review evidence and a supported category.

### Checks and corrections

| Source evidence | Parser outcome |
|---|---|
| `P296413` includes `Sodium Cocoyl Isethionate` and nested witch hazel parentheses. | Each multiword name stays intact. |
| `P421277` contains `Water (Aqua, Eau)`. | The complete name maps to one water token. |
| `P398965` uses semicolons and a bracketed optional list. | The iron oxides and their parenthesized CI numbers stay together in the optional array, outside the 14 base tokens. |
| `P417867` uses `1, 2-Hexanediol`. | Preserve the numeric prefix and normalize to `1,2-hexanediol`. |
| `P375854` ends with a comma after Ethylparaben. | Keep the final name without an empty token. Interior gaps still trigger review. |
| `P474604` ends with `Parfum/Fragrance, (F.I.L B270143/1)`. | The labeled reference stays in the raw field. The base list ends with fragrance and contains 33 names instead of 34. |
| `P409118` contains shade headings and `P467602` contains possible fragments. | Both remain ambiguous with their complete original lists preserved. |

Across the catalog, correcting spaced numeric prefixes and trailing separators recovered 14 rows. Three previously accepted rows with unlabeled reference-like codes moved to review. The parsed total changed from 3,429 to 3,440. In the moisturizer subset, the fixes recovered `P417867` and `P375854`.

## Ingredient function evidence

The [v6 dictionaries](../src/features/category_rubrics.py) include twelve ingredient families. The names below document the original evidence for the moisturizer groups used in those dictionaries. Category-specific features count matches without making a clinical claim.

### Accepted names and evidence

H means humectant, E means emollient and O means occlusive.

| Group | Normalized token | Change | Function source | Accessed |
|---|---|---|---|---|
| H | `glycerin` | Retained | [COSMILE](https://cosmileeurope.eu/inci/detail/5951/glycerin/) | 2026-12-20 |
| H | `glycerine` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `glycerol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `urea` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `panthenol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `hyaluronic acid` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `sorbitol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `butylene glycol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `bacillus/ folic acid ferment filtrate extract` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/24513/bacillus-folic-acid-ferment-filtrate-extract/) | 2026-12-20 |
| H | `camellia sinensis leaf extract` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/2499/camellia-sinensis-leaf-extract/) | 2026-12-20 |
| H | `histidine` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/6499/histidine/) | 2026-12-20 |
| H | `isomalt` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/7451/isomalt/) | 2026-12-20 |
| H | `lactic acid` | Added | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `pca` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/10309/pca/) | 2026-12-20 |
| H | `propanediol` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/13169/propanediol/) | 2026-12-20 |
| H | `sclerocarya birrea seed oil` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/14250/sclerocarya-birrea-seed-oil/) | 2026-12-20 |
| H | `sodium hyaluronate` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/14809/sodium-hyaluronate/) | 2026-12-20 |
| H | `sodium lactate` | Added | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| H | `sodium pca` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/15008/sodium-pca/) | 2026-12-20 |
| H | `trehalose` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/16284/trehalose/) | 2026-12-20 |
| E | `propylene glycol` | Reassigned | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `glyceryl stearate` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `dimethicone` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `isopropyl palmitate` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `isopropyl myristate` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `jojoba oil` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `castor oil` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| E | `behenyl alcohol` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/1533/behenyl-alcohol/) | 2026-12-20 |
| E | `caprylyl glycol` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/2612/caprylyl-glycol/) | 2026-12-20 |
| E | `cetearyl alcohol` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/2895/cetearyl-alcohol/) | 2026-12-20 |
| E | `cetearyl olivate` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/2907/cetearyl-olivate/) | 2026-12-20 |
| E | `coco-caprylate/caprate` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/3639/coco-caprylate-caprate/) | 2026-12-20 |
| E | `coconut alkanes` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/3667/coconut-alkanes/) | 2026-12-20 |
| E | `dicaprylyl carbonate` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/4341/dicaprylyl-carbonate/) | 2026-12-20 |
| E | `glyceryl caprylate` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/5978/glyceryl-caprylate/) | 2026-12-20 |
| E | `helianthus annuus (sunflower) seed oil` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/6310/helianthus-annuus-seed-oil/) | 2026-12-20 |
| E | `isohexadecane` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/7437/isohexadecane/) | 2026-12-20 |
| E | `linoleic acid` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/8326/linoleic-acid/) | 2026-12-20 |
| E | `linolenic acid` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/8327/linolenic-acid/) | 2026-12-20 |
| E | `squalane` | Added | [COSMILE](https://cosmileeurope.eu/inci/detail/15418/squalane/) | 2026-12-20 |
| O | `petrolatum` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `mineral oil` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `paraffin` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `beeswax` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `cholesterol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `stearyl alcohol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `cetyl alcohol` | Retained | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `caprylic/capric triglyceride` | Added | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `lecithin` | Added | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
| O | `stearic acid` | Added | [Table 1](https://www.mdpi.com/2079-9284/9/3/61) | 2026-12-20 |
