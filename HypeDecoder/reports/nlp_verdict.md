# HypeDecoder v6 | Learning from reviews and ingredient functions

## What the models learn

1. **Review text.** A linear classifier trained by stochastic gradient descent learns which English words and two-word sequences predict the author's recommendation. The tokenizer expands negative contractions and marks up to three words after a negation until a clause boundary. Feature hashing avoids storing a customer vocabulary. Class weights balance the two labels. The resulting score estimates polarity using recommendation as a proxy. It is uncalibrated.
2. **Ingredients.** The model sees TF-IDF features for normalized INCI names and numeric formula features. The existing [ingredient dictionaries](../src/features/formula_patterns.py) identify twelve functional families. The product model learns shared and category-specific weights for family counts. For example, glycerin contributes a humectant feature and a separate category-specific humectant feature. An unknown ingredient keeps its INCI token. Dictionary membership alone cannot establish effectiveness, concentration, safety or whether an ingredient caused a complaint.
3. **Product verdict.** Logistic regression combines the mean review score predicted from text, the share below 0.5, score variation and log review volume with ingredient features, category, price and size. A positive flag means **Mixed or Overhyped**. A negative flag means **Worth it**. Review polarity and the product flag therefore have different meanings. A product with favorable reviews can still be flagged by the historical comparison rule.

The text classifier learns an overall preference. A review can praise hydration and criticize texture at the same time. The model does not assign independently validated sentiment to each aspect. Negation scope, sarcasm, languages other than English and contradictory clauses remain limitations.

## How to interpret one review

Here positive and negative describe an author's apparent opinion of the product. They do not rate the review's reliability. The model uses the text alone at inference. It classifies a score of at least 0.5 as positive and a lower score as negative. Blank texts are skipped in product summaries. Texts without usable tokens receive no polarity. The product needs at least ten usable texts.

| Illustrative input to `analyze_reviews` | Saved v6 score, rounded | Polarity |
| --- | ---: | --- |
| I love it. | 0.996 | Positive |
| I don’t love it. | 0.049 | Negative |
| It works for me. | 0.626 | Positive |
| It doesn't work for me. | 0.003 | Negative |

The tokenizer turns “don’t love” into a sequence containing `not` and `neg_love`. The classifier learns the weights from customer responses. The examples above check behavior. The historical metrics below use held-out data.

## Historical evaluation

The 1,613 skincare products in the frozen v4 cohort have 897,235 valid deduplicated reviews. Of 896,087 nonblank texts, seven produced no features. For 755,278 usable texts, the author supplied a recommendation (636,116 yes and 119,162 no). The remaining 140,802 usable texts contribute predictions to the product summaries without supplying training labels.

In five product-family folds, text prediction reached **91.51% accuracy**, **86.14% macro F1** and **0.9728 ROC AUC** against the observed recommendation. Always predicting yes would reach 84.22% accuracy. Each review has equal weight here, so widely reviewed products have greater influence.

The product comparison below gives each product one held-out prediction. The same category, price and size inputs remain available in every row.

| Logistic regression experiment | Accuracy | Macro F1 | ROC AUC | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: |
| v6 without sentiment, keeping volume | 76.32% | 74.71% | 0.8418 | 130 | 252 |
| v6 without volume, keeping sentiment | 74.15% | 72.38% | 0.8184 | 148 | 269 |
| v6 without any ingredient features | 71.79% | 69.80% | 0.7867 | 170 | 285 |
| v6 without the added family feature block | 76.07% | 74.10% | 0.8405 | 151 | 235 |
| **Full v6** | **80.35%** | **78.77%** | **0.8873** | **114** | **203** |

The saved classifier correctly flagged 868 products and cleared 428. There were 317 errors. Adding sentiment to the v6 volume and ingredients comparison improved accuracy by 4.03 percentage points.

Among the five full classifiers, linear SVM had the highest accuracy (80.53%). Logistic regression had the highest pooled macro F1 (78.77%) and fewer false positives than SVM (114 versus 128). The small difference in macro F1 is descriptive. See [all v6 metrics](nlp_evaluation.csv).

## Validation and scope

- Each outer test fold's text classifier trains only on products from the four other folds. Each training product also receives text scores from a model excluding both its own fold and the outer test fold. All learned product preprocessing is fitted inside the training split. The final product classifier uses out-of-fold text scores. The final text model uses all labeled texts for inference on new products.
- The text classifier sees only review text at prediction. The product model receives no stars, explicit recommendations, Loves, rank, rating averages, scoring-rule outputs or identifiers as input features. Volume indirectly captures popularity.
- The historical target uses ratings, ingredient scoring and ranked popularity. The fixed reference spans the historical cohort, and ingredient dictionaries overlap with those used for labeling. Reviews and ratings come from the same snapshot. These results measure agreement with the project's rule. Fresh evaluation remains pending.
- A first training run reached the iteration cap. Stronger regularization and a higher iteration limit resolved the convergence warnings. The final run also excluded the seven unusable texts. Results are development estimates on reused historical folds.
- The [training command and prediction API](../README.md#training-and-evaluation) run locally. No review text, usernames or per-review predictions are saved in the model or reports.
