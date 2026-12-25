# Results on the newest Sephora products

![Accuracy, macro F1 and recall on the newest Sephora products](newest_sephora_products.png)

**Figure caption.** Performance on 339 Sephora products whose family first received a review in 2022 or later. With all reviews, v6 reaches 79.1% accuracy against 66.1% for always guessing Worth it. With 10–17 reviews it catches only 23.3% of flagged products, while the model without review count catches 72.9%. "Flagged" means Mixed or Overhyped. Error bars on accuracy show 95% bootstrap intervals over product families.

**Why this is a fair test.** The models trained only on older products. No product family appears on both sides, and the text model never saw the new products' reviews. Reference verdicts rank each new product against older products only.

**What it does not show.** The scores measure agreement with the project's 70/30 rule, not whether a product is truly overhyped. First review date stands in for launch date. Loves and review counts come from the final snapshot, and older products' reviews written after the cutoff stay in training. This test also helped choose the model without review count, so its 75.8% is slightly optimistic. The 77 products from other shops have no reference verdicts and are shown as a demonstration only.

## Full results

| Reviews per product | Model | Accuracy (95% interval) | Macro F1 | Mixed or Overhyped caught |
| --- | --- | ---: | ---: | ---: |
| Any | Always guess “Worth it” | 66.1% | 39.8% | 0.0% |
| All | v6 | 79.1% (74.9% to 83.1%) | 76.1% | 64.3% |
| All | Without review count | 78.8% (74.5% to 83.0%) | 77.1% | 76.5% |
| All | Without review count, trained on 10–17 reviews | 69.6% (65.0% to 74.6%) | 68.9% | 80.9% |
| 10–17 | v6 | 73.7% (69.3% to 78.1%) | 60.4% | 23.3% |
| 10–17 | Without review count | 75.8% (72.0% to 79.7%) | 74.0% | 72.9% |
| 10–17 | Without review count, trained on 10–17 reviews | 68.9% (64.4% to 73.7%) | 68.1% | 78.4% |

Source: `reports/new_products/fresh_automatic_checks.csv`. Rebuild with `python3 -m src.new_products.plot_newest`.
