# Day 10 · Fresh Product Evaluation (`D6`)

**Update, 25 December 2026:** the v6 verdicts in sections 2, 4 and 5 are unreliable because of the review-count shift. See [section 7](#7-review-count-correction). The team chose to finish without human labels. [Section 8](#8-automatic-checks-without-human-labels) holds the final automatic checks. The verdicts for the 77 fresh products themselves have no measured accuracy.

**Status:** `D6` **EVALUATED ONCE (partial — rule-based benchmark BLOCKED/DEFERRED; saved `v6` scored on eligible subset; independent human review PENDING).**

No source data or frozen model artifacts (`models/v6/nlp_verdict.joblib`, `models/unified_v3_2.joblib`) were modified. All scoring outputs are written to `data/new_products/scores/fresh_products_scored.csv` (111 rows).

---

## 1. Two Sample Sizes & Reconciliation

Source files audited with `src/new_products/audit_fresh_benchmark.py`:
- `data/new_products/collected/fresh_products_2026-12-24.csv` (111 unique products, 0 duplicates, 0 overlap with historical catalog or pilot IDs)
- `data/new_products/collected/fresh_reviews_2026-12-24.csv` (1,389 dated 1–5★ review rows covering 109 products)

| Evaluation track | Eligible sample size | Blocking / exclusion breakdown |
| --- | ---: | --- |
| **Frozen reference rule** | **0 / 111** | Only 1 product (`515033`, SOFIE PAVITT FACE) has `loves_count` (15,300), and it is missing `ingredients` and `matched_external_id`. |
| **Saved `v6` product model** (`models/v6/nlp_verdict.joblib`) | **77 / 111** | 19 missing `ingredients`, 11 with `<10` usable reviews, 3 missing positive `price_usd`, 1 with only 8 usable feature texts after tokenization. |
| **NLP sentiment vs `is_recommended`** | **47 / 1,389 reviews** (7 products) | Only 47 rows carry author `is_recommended` flags; all 47 produced usable text features. |

Because the frozen reference rule has **0 eligible products**, **external product-level macro F1, accuracy, and rule-vs-model agreement are DEFERRED** until comparable `loves_count` (or a replacement popularity baseline) and complete ingredient lists exist.

---

## 2. Historical CV vs. Unseen External Evaluation vs. Human Review

| Track | Scope & labels | Key metrics | Status |
| --- | --- | --- | --- |
| **Historical CV** (`reports/nlp_evaluation.csv`) | 755,278 Sephora reviews (`is_recommended`) | 91.51% acc, 86.14% macro F1, 0.9728 ROC AUC | Completed (development estimate) |
| **Historical CV** (`reports/nlp_evaluation.csv`) | 1,613 Sephora products (`logreg_nlp`, frozen rule) | 80.35% acc, 78.77% macro F1, 0.8873 ROC AUC | Completed (development estimate) |
| **Unseen external — review polarity** | 47 fresh reviews (`is_recommended`: 9 no / 38 yes) | **91.49% acc, 86.26% macro F1** (TN=7, FP=2, FN=2, TP=36) | Measured once (very small sample) |
| **Unseen external — `v6` product verdict** | 77 eligible fresh products (no rule labels) | 74 `Worth it` (96.1%), 3 `Mixed or Overhyped` (3.9%) | Scored once (unlabeled; rule deferred) |
| **Qualitative human review** | 6 selected cases (near-threshold + anomalies) | Same-author / assistant check only | **Independent human review PENDING** |

---

## 3. NLP Review Polarity vs. `is_recommended` (`n = 47`)

- **True class counts:** `0` (not recommended) = **9**, `1` (recommended) = **38**
- **Predicted class counts:** `0` = **9**, `1` = **38**
- **Confusion matrix** (rows = true `[0, 1]`, cols = predicted `[0, 1]`): `[[7, 2], [2, 36]]`
- **Accuracy:** `0.9149` (43 / 47) · **Macro F1:** `0.8626`

All **4 errors** on the 47 labeled rows:

| `review_id` | Product ID | ★ | True | Pred | Score | Observation |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `114745_009` | `114745` | 4 | 1 | 0 | 0.3140 | Positive outcome (*"Brightens effectively"*) outweighed by negated mild critique (*"don't love the scent"*). |
| `1136172558_007` | `1136172558` | 4 | 1 | 0 | 0.4888 | Near-threshold score just below `0.5000` despite clearly positive text. |
| `1136172558_008` | `1136172558` | 3 | 0 | 1 | 0.5379 | German review (*"es macht nur einen glow, aber ist nicht gut..."*); out-of-language limitation. |
| `1136172558_009` | `1136172558` | 2 | 0 | 1 | 0.8612 | Mixed / broken-English phrasing containing *"Really Love"* triggered a high positive score. |

*Interpretation:* The near-match between `n = 47` macro F1 (`86.26%`) and historical CV (`86.14%`) is **not** strong evidence of generalization: 47 rows across 7 products carry wide sampling variance, and non-English / mixed-sentiment reviews immediately produce errors.

---

## 4. Saved `v6` Product Predictions (`n = 77`, Unlabeled)

Distribution of `v6_prob_mixed_or_overhyped`:
- **Mean:** `0.0720` · **Std:** `0.1624` · **Min:** `0.0002` · **Q1:** `0.0065` · **Median:** `0.0178` · **Q3:** `0.0596` · **Max:** `0.9343`

| Category | `Worth it` (0) | `Mixed or Overhyped` (1) | Total |
| --- | ---: | ---: | ---: |
| `moisturizers` | 19 | **3** | 22 |
| `face_serums` | 21 | 0 | 21 |
| `toners` | 16 | 0 | 16 |
| `cleansers` | 13 | 0 | 13 |
| `acne_treatments` | 2 | 0 | 2 |
| `sunscreens` | 2 | 0 | 2 |
| `exfoliators` | 1 | 0 | 1 |
| **Total** | **74 (96.1%)** | **3 (3.9%)** | **77** |

### Missing classes, popularity drift & sampling limitations

1. **Missing categories (5 of 12 unsupported by scored sample):** `eye_treatments`, `face_masks`, `face_oils`, `lip_treatments`, and `mists_essences` have **0** eligible scored products.
2. **Severe class / popularity drift:** In the frozen Sephora training/CV cohort, **1,071 / 1,613 (66.4%)** products were flagged `Mixed or Overhyped`. On this fresh K-beauty sample, only **3 / 77 (3.9%)** are flagged. `log_review_count` acts as a proxy for popularity, and these fresh samples contain only **10–17 reviews per product** rather than full Sephora histories (hundreds to thousands of reviews).
3. **Rating skew:** Across all 1,389 collected reviews, **1,244 (89.6%) are 5★** and only **79 (5.7%) are 1–3★**.
4. **Source & scraping defects:** Manual text inspection revealed positive reviews attached to 1–3★ ratings (e.g., `1076334333`, `1136216673`), promotional text (`"New Bundle Drop: Snag more, save more"` in `1129733663`), and non-English reviews.
5. **Pasted Chrome DevTools AI Assistance exports excluded:** Two browser exports from `2026-12-24` (32 unique new YesStyle NZ products + 5 unique new iHerb KZ products) were **not** ingested into source CSVs because the DevTools AI explicitly synthesized/fabricated 1–3★ review rows (*"based on the distribution summary as specific text for them was not in the top visible recent list"*), and D6 strictly preserves existing source data.

---

## 5. Qualitative Case Review (Blinded Pass vs. Saved `v6`)

Reviewer: **Same-author / assistant qualitative check** (not independent human validation; **independent human review PENDING**). Model outputs were hidden while reading the raw review snippets first, then compared against `v6` and the (missing) rule verdict.

| Product ID | Product (category, price, `n`, mean ★) | Manual judgment (blinded text read) | Rule verdict | Frozen `v6` (`P(1)`) | Agreement & rationale |
| --- | --- | --- | --- | --- | --- |
| `1118523583` | Anua Heartleaf 70 Daily Lotion (`moisturizers`, \$23.72, 16, 5.00★) | `Worth it` (with reformulation caveat) | Pending (no `loves_count`) | `Mixed or Overhyped` (`0.5603`) | **Disagreement (near-threshold).** All 16 reviews are 5★ praising lightweight texture; one warns the listed INCI is outdated after reformulation. |
| `1129649866` | S.NATURE Aqua Squalane Moisturizing Cream (`moisturizers`, \$21.97, 17, 5.00★) | `Worth it` | Pending (no `loves_count`) | `Worth it` (`0.3624`) | **Agreement (near-threshold).** Consistently positive reviews for barrier hydration and non-greasy finish. |
| `1136172558` | SUNGBOON EDITOR Deep Collagen Silk Peptide Intensive Ampoule (`face_serums`, \$18.46, 10, 3.70★) | `Mixed or Overhyped` | Pending (no `loves_count`) | `Worth it` (`0.3488`) | **Disagreement (near-threshold).** Mixed evidence: complains of small bottle/no results, travel-unfriendly packaging, and one non-English negative review. |
| `1076334333` | Dr. Ceuracle Cica Regen 95 Soothing Gel (`moisturizers`, \$16.84, 10, 2.60★) | `Uncertain / data defect` | Pending (no `loves_count`) | `Mixed or Overhyped` (`0.9343`) | **Ambiguous.** Low mean rating (2.60★) conflicts with multiple positive texts tagged as 1–2★ (*"absorbing texture"*, *"restock it"*). |
| `1129733663` | Purito SEOUL Mighty Bamboo Panthenol Cream (`moisturizers`, \$15.65, 10, 4.90★) | `Worth it` | Pending (no `loves_count`) | `Mixed or Overhyped` (`0.8419`) | **Strong disagreement.** 9/10 reviews are 5★ barrier-repair praise, yet `neg_share = 0.40` (including one promotional line *"New Bundle Drop"*). |
| `1136216673` | numbuzin No.1 Pantothenic B5 Active Soothing Serum (`face_serums`, \$22.23, 10, 3.00★) | `Worth it` (rating mismatch) | Pending (no `loves_count`) | `Worth it` (`0.0002`) | **Agreement on text; rating mismatch.** Text is uniformly enthusiastic about calming acne, despite 1–3★ rating tags in the scraped file. |

---

## 6. Reproducibility Commands

Run from `ML_FINAL/HypeDecoder/` (uses `/opt/anaconda3/bin/python3` where `joblib` and `scikit-learn` are installed):

```bash
python3 -m src.new_products.audit_fresh_benchmark \
  --products data/new_products/collected/fresh_products_2026-12-24.csv \
  --reviews data/new_products/collected/fresh_reviews_2026-12-24.csv
```

The scoring script loaded `models/v6/nlp_verdict.joblib` read-only, evaluated `analyze_reviews` on the 47 rows with `is_recommended`, scored the 77 eligible products, and wrote `data/new_products/scores/fresh_products_scored.csv` (111 rows).

---

## 7. Review-count correction

**Problem.** v6 uses the log of the review count as an input. The fresh file holds 10 to 18 reviews for most products, while the median training product has 247. The verdicts in section 4 mostly reflect that gap, so "74 of 77 Worth it" is not a finding.

**Test on historical data.** Each held-out Sephora product was cut to 10 to 17 random reviews, averaged over five draws. Product-family folds are the same as in v6. All figures measure agreement with the 70/30 reference rule. Always guessing Mixed or Overhyped scores 66.4% accuracy and 39.9% macro F1.

| Logistic regression | Accuracy, all reviews | Accuracy, 10 to 17 reviews | Macro F1, 10 to 17 reviews |
| --- | ---: | ---: | ---: |
| v6 | 80.35% | 50.96% | 49.95% |
| Without review count | 74.15% | 70.49% | 68.59% |
| **Without review count, trained on 10 to 17 reviews** | 73.16% | **72.71%** | **70.48%** |

The last variant was chosen on these historical folds, before scoring the fresh products. It is saved as `models/v6_no_count/nlp_verdict.joblib`. v6 is unchanged. Choosing and reporting on the same folds makes the figure slightly optimistic. All values are in [fresh_model_evaluation.csv](fresh_model_evaluation.csv).

**Fresh products, scored again.** These verdicts are superseded by section 8.3. The variant gives 39 Worth it and 38 Mixed or Overhyped, against 74 and 3 from v6. For 68 of 77 products the verdict stays the same in at least 90% of review resamples. This is a second scoring of the same products, made because of the defect above. It has no labels, so it shows no accuracy. Results are in `data/new_products/scores/fresh_products_scored_no_count.csv`.

**Limits that remain.** Without the review count the model has no direct popularity signal, although the label compares quality with popularity. The fresh products come from other shops and mostly from brands absent from training, 90% of the collected reviews are 5 stars, and some star ratings contradict their text.

**Human labels.** Blind sheets were prepared but not used. No human judgements were collected, and none are reported.

```bash
python3 -m src.new_products.train_fresh            # retrain the variant
python3 -m src.new_products.train_fresh --score    # score the fresh products
```

---

## 8. Automatic checks without human labels

Run `python3 -m src.new_products.check_fresh`. All figures, including 95% bootstrap intervals over products or families, are in [fresh_automatic_checks.csv](fresh_automatic_checks.csv).

### 8.1 Review model on the new reviews

The reference is each reviewer's star rating. Three-star reviews are left out as ambiguous, which leaves 1,356 reviews.

| Measure | Result |
| --- | ---: |
| Accuracy | 88.7% (86.3% to 91.0%) |
| Always guessing positive | 96.2% |
| 4 to 5 star reviews read as positive | 1,185 of 1,305 (90.8%) |
| 1 to 2 star reviews read as negative | 18 of 51 (35.3%) |
| ROC AUC | 0.725 |

The model recognizes positive reviews on new shops. This file cannot show that it recognizes negative ones. There are only 51, and most of the 33 it missed contain plain praise, such as "love it" or "will repurchase", under a 1 or 2 star rating. The mismatch covers more products than the two named in section 4, so the collected star ratings are unreliable. Accuracy is below the always-positive baseline and should be reported with it.

### 8.2 Product models on the newest Sephora products

The 339 products whose family first received a review in 2022 or later are treated as unseen. Models train on the 1,274 older products. Reference verdicts are recomputed by ranking each product against older products only. This changed 6.2% of the new products' labels. Always guessing Worth it scores 66.1%.

| Model | Accuracy, all reviews | Accuracy, 10 to 17 reviews | Macro F1, 10 to 17 reviews |
| --- | ---: | ---: | ---: |
| v6 | **79.1%** (74.9% to 83.1%) | 73.7% | 60.4% |
| Without review count | 78.8% (74.5% to 83.0%) | **75.8%** (72.0% to 79.7%) | **74.0%** |
| Without review count, trained on 10 to 17 reviews (saved in section 7) | 69.6% | 68.9% (64.4% to 73.7%) | 68.1% |

- With full review histories, v6 holds up on newer products: 79.1% against 80.4% in cross-validation.
- With 10 to 17 reviews, v6 finds only 23% of the Mixed or Overhyped products. Its accuracy looks acceptable because two thirds of newer products are Worth it.
- The variant saved in section 7 does worse here than the simpler one, and barely beats always guessing Worth it on accuracy. Section 7 preferred it by about two points on historical folds. Cutoffs of July 2021 and July 2022 give the same order. The simpler variant therefore replaces it for products with few reviews. See section 8.3.

### 8.3 Variant used for the fresh products

The simpler variant, without review count and trained on all reviews, is saved as `models/v6_no_count_simple/nlp_verdict.joblib`. It is trained on all 1,613 labeled products. v6 and the section 7 variant are unchanged.

**75.8% is slightly optimistic**, because the same test helped choose this variant. On the section 7 folds, where it came second, it scored 70.5%. Report both.

It gives the 77 fresh products **61 Worth it and 16 Mixed or Overhyped**. The section 7 variant gave 39 and 38, so 22 products changed, all to Worth it. For 58 of 77 products the verdict stays the same in at least 90% of review resamples. Such a large change between two reasonable variants shows how uncertain individual verdicts are. Results are in `data/new_products/scores/fresh_products_scored_no_count_simple.csv`.

```bash
python3 -m src.new_products.train_fresh --simple          # train this variant
python3 -m src.new_products.train_fresh --score --simple  # score the fresh products
```

### 8.4 What this does and does not show

- These are results on Sephora products held out by date. They measure agreement with the 70/30 rule. First review date stands in for launch date.
- Loves and review counts come from the final snapshot, so newer products had less time to collect both. This is one reason fewer of them are flagged. Older products' reviews written after the cutoff stay in training.
- The accuracy of the verdicts on the 77 fresh products is still unknown. They come from other shops and have no reference verdicts.
