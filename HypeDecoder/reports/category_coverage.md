# Skincare Category Coverage Audit (v2.0)

Independently verified from `data/interim/products_merged.csv`, `data/interim/ingredient_features.csv`, and `data/labeled/products_labeled.csv`.

## Top-Level Catalog Reconciliation

| Slice | Verified Count |
| --- | ---: |
| Total catalog products | 4,092 |
| Skincare products | 2,140 |
| Skincare — Moisturizers (`tertiary_category == 'Moisturizers'`) | 386 |
| Skincare — All other categories (including missing tertiary) | 1,754 |
| Makeup products (no individual reviews) | 1,952 |

## Full Skincare Coverage Table (All 2,140 Products)

| Primary | Secondary | Tertiary | Total | Valid ingr | Has reviews | ≥10 reviews | Valid ingr & ≥10 rev | Missing/ambig/malf | v1.1 eligible | Top exclusion reasons (v1.1) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Skincare | Moisturizers | Moisturizers | 386 | 355 | 377 | 350 | 322 | 31 | 322 | fewer_than_10_valid_reviews (33); parse_ambiguous (21) |
| Skincare | Treatments | Face Serums | 379 | 357 | 368 | 352 | 334 | 22 | 0 | unsupported_category (379) |
| Skincare | Cleansers | Face Wash & Cleansers | 217 | 208 | 214 | 203 | 195 | 9 | 0 | unsupported_category (217) |
| Skincare | Eye Care | Eye Creams & Treatments | 172 | 161 | 170 | 161 | 150 | 11 | 0 | unsupported_category (172) |
| Skincare | Masks | Face Masks | 134 | 117 | 134 | 120 | 105 | 17 | 0 | unsupported_category (134) |
| Skincare | Mini Size | (missing) | 112 | 100 | 110 | 102 | 92 | 12 | 0 | unsupported_category (112) |
| Skincare | Sunscreen | Face Sunscreen | 95 | 91 | 95 | 83 | 80 | 4 | 0 | unsupported_category (95) |
| Skincare | Cleansers | Toners | 80 | 78 | 77 | 69 | 67 | 2 | 0 | unsupported_category (80) |
| Skincare | Moisturizers | Mists & Essences | 67 | 63 | 63 | 58 | 54 | 4 | 0 | unsupported_category (67) |
| Skincare | Moisturizers | Face Oils | 66 | 62 | 66 | 66 | 62 | 4 | 0 | unsupported_category (66) |
| Skincare | Lip Balms & Treatments | (missing) | 61 | 56 | 61 | 58 | 53 | 5 | 0 | unsupported_category (61) |
| Skincare | Treatments | Facial Peels | 50 | 43 | 49 | 44 | 37 | 7 | 0 | unsupported_category (50) |
| Skincare | Wellness | Beauty Supplements | 44 | 29 | 44 | 40 | 28 | 15 | 0 | unsupported_category (44) |
| Skincare | Cleansers | Exfoliators | 41 | 41 | 41 | 41 | 41 | 0 | 0 | unsupported_category (41) |
| Skincare | Treatments | Blemish & Acne Treatments | 37 | 32 | 35 | 31 | 28 | 5 | 0 | unsupported_category (37) |
| Skincare | Self Tanners | For Body | 34 | 28 | 34 | 30 | 25 | 6 | 0 | unsupported_category (34) |
| Skincare | Masks | Sheet Masks | 32 | 25 | 31 | 29 | 24 | 7 | 0 | unsupported_category (32) |
| Skincare | Wellness | Facial Rollers | 25 | 5 | 25 | 21 | 5 | 20 | 0 | unsupported_category (25) |
| Skincare | Self Tanners | For Face | 18 | 17 | 18 | 17 | 16 | 1 | 0 | unsupported_category (18) |
| Skincare | Moisturizers | Night Creams | 17 | 16 | 17 | 15 | 14 | 1 | 0 | unsupported_category (17) |
| Skincare | Eye Care | Eye Masks | 14 | 13 | 14 | 14 | 13 | 1 | 0 | unsupported_category (14) |
| Skincare | Cleansers | Makeup Removers | 10 | 9 | 9 | 9 | 8 | 1 | 0 | unsupported_category (10) |
| Skincare | Moisturizers | Decollete & Neck Creams | 10 | 9 | 10 | 10 | 9 | 1 | 0 | unsupported_category (10) |
| Skincare | Sunscreen | Body Sunscreen | 10 | 9 | 10 | 9 | 8 | 1 | 0 | unsupported_category (10) |
| Skincare | Wellness | Holistic Wellness | 10 | 6 | 10 | 8 | 5 | 4 | 0 | unsupported_category (10) |
| Skincare | Cleansers | Face Wipes | 6 | 5 | 6 | 6 | 5 | 1 | 0 | unsupported_category (6) |
| Skincare | Moisturizers | BB & CC Creams | 4 | 3 | 4 | 4 | 3 | 1 | 0 | unsupported_category (4) |
| Skincare | Cleansers | (missing) | 3 | 2 | 3 | 2 | 1 | 1 | 0 | unsupported_category (3) |
| Skincare | Sunscreen | (missing) | 3 | 3 | 3 | 2 | 2 | 0 | 0 | unsupported_category (3) |
| Skincare | Moisturizers | (missing) | 1 | 1 | 1 | 1 | 1 | 0 | 0 | unsupported_category (1) |
| Skincare | Self Tanners | (missing) | 1 | 1 | 1 | 1 | 1 | 0 | 0 | unsupported_category (1) |
| Skincare | Shop by Concern | Anti-Aging | 1 | 0 | 1 | 1 | 0 | 1 | 0 | unsupported_category (1) |

## Missing `tertiary_category` Investigation (181 Skincare Rows)

| Secondary category | Rows | Decision |
| --- | ---: | --- |
| `Mini Size` | 112 | Mixed cross-category mini products (moisturizers, serums, cleansers, devices, sets). Flagged `pending_missing_tertiary_category` for review — not guessed. |
| `Lip Balms & Treatments` | 61 | Cohesive lip-care secondary category (53 valid ingr & ≥10 reviews). Included as `lip_treatments` in v2.0. |
| `Cleansers` | 3 | Too small / ambiguous; flagged `pending`. |
| `Sunscreen` | 3 | Too small (only 2 with ≥10 reviews); flagged `pending`. |
| `Moisturizers` | 1 | Single row with missing tertiary; flagged `pending_missing_tertiary_category`. |
| `Self Tanners` | 1 | Single row in unsupported concern area; flagged `pending`. |

Total Skincare products with valid parsed ingredients and ≥10 valid reviews: **1,788** of 2,140 (83.6%).
Total v2.0 candidate products across the 12 supported functional categories before price-band sizing: **1,491**.
