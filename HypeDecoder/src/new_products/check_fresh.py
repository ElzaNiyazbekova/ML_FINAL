"""Automatic checks that need no human labels. No saved model is changed.

    python -m src.new_products.check_fresh

1. Review model on the newly collected reviews, against the reviewers' own star ratings.
2. Product models on the newest Sephora product families, treated as unseen. The reference
   verdict of a new product is recomputed by ranking it against older products only.
"""
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score

from src.features.nlp_features import fit_sentiment, summarize_text
from src.models.predict_nlp import analyze_reviews
from src.models.train_nlp import BASE, MODEL, cross_fit, load_inputs, product_model, score_vector
from src.models.train_nlp import REVIEWS as SEPHORA_REVIEWS
from src.models.train_v4 import ROOT, get_models
from src.new_products.train_fresh import REVIEWS, VARIANTS, stack_draws

REPORT = ROOT / "reports/new_products/fresh_automatic_checks.csv"
CUTOFFS = ["2022-01-01", "2021-07-01", "2022-07-01"]  # the first is the main one, fixed before seeing results
# The fresh report had already flagged these products: praise tagged with 1 to 3 stars.
MISMATCHED = {"1076334333", "1136216673"}


def accuracy_interval(correct, groups, draws=1000):
    """95% bootstrap interval that resamples whole products or families."""
    rng = np.random.default_rng(42)
    members = list(pd.Series(correct).groupby(np.asarray(groups)).indices.values())
    values = [correct[np.concatenate([members[i] for i in rng.integers(0, len(members), len(members))])].mean()
              for _ in range(draws)]
    return np.percentile(values, [2.5, 97.5])


def evaluate(check, subset, y, score, groups):
    y, score = np.asarray(y), np.asarray(score)
    guess = (score >= 0.5).astype(int)
    low, high = accuracy_interval(guess == y, groups)
    return {"check": check, "subset": subset, "n": len(y), "share_class_1": y.mean(),
            "accuracy": accuracy_score(y, guess), "accuracy_low": low, "accuracy_high": high,
            "majority_accuracy": max(y.mean(), 1 - y.mean()),
            "macro_f1": f1_score(y, guess, average="macro"),
            "balanced_accuracy": balanced_accuracy_score(y, guess),
            "roc_auc": roc_auc_score(y, score),
            "recall_1": guess[y == 1].mean(), "recall_0": 1 - guess[y == 0].mean()}


def check_reviews():
    """Class 1 = positive. Three stars are ambiguous, so the main figure leaves them out."""
    reviews = pd.read_csv(REVIEWS, dtype={"product_id": str})
    reviews = reviews[reviews.review_text.fillna("").str.strip().ne("")]
    reviews["score"] = analyze_reviews(reviews.review_text, bundle=joblib.load(MODEL)).positive_score.to_numpy()
    reviews = reviews.dropna(subset=["score"])
    clear = reviews[reviews.rating.ne(3)]
    parts = {"stars 4-5 vs 1-2": clear, "stars 4-5 vs 1-3": reviews,
             "stars 4-5 vs 1-2, without mismatched products": clear[~clear.product_id.isin(MISMATCHED)]}
    return [evaluate("fresh reviews", name, part.rating.ge(4).astype(int), part.score, part.product_id)
            for name, part in parts.items()]


def percentile(values, reference):
    """Percentile of each value in the reference group, counting ties as half."""
    ordered = np.sort(reference)
    return 50 * (np.searchsorted(ordered, values, "left") + np.searchsorted(ordered, values, "right")) / len(ordered)


def hype_gap(products):
    """Popularity percentile minus score percentile, both measured against older products."""
    gap = pd.Series(np.nan, index=products.index)
    for _, group in products.groupby(["functional_category", "price_band"]):
        old = group[~group.new]
        if len(old) >= 10:  # otherwise too few older products to rank against
            gap[group.index] = (percentile(group.loves_count, old.loves_count)
                                - percentile(group.product_score, old.product_score))
    return gap


def check_products(products, reviews, matrix, cutoff):
    """Class 1 = Mixed or Overhyped. A family is new when its first review is on or after the cutoff."""
    first_review = products.groupby("group_id").first_review.transform("min")
    products = products.assign(new=first_review >= cutoff)
    gap = hype_gap(products)
    products["changed"] = products.target_binary.ne((gap > -20).astype(int))
    products["target_binary"] = (gap > -20).astype(int)
    products = products[gap.notna()]
    old, new = products[~products.new], products[products.new]
    print(f"{cutoff}: {len(old)} older and {len(new)} new products, "
          f"verdict changed for {new.changed.mean():.1%} of the new ones")

    is_old = reviews.product_id.isin(old.product_id).to_numpy()
    is_new = reviews.product_id.isin(new.product_id).to_numpy()
    old_ids, new_ids = reviews.product_id[is_old], reviews.product_id[is_new]
    answers = reviews.is_recommended.to_numpy(float)
    known = is_old & np.isfinite(answers)
    # Old products get cross-fitted text scores. New ones get a text model that never saw them.
    old_text, _ = cross_fit(matrix[is_old], reviews.fold.to_numpy()[is_old], answers[is_old])
    new_text = fit_sentiment(matrix[known], answers[known]).predict_proba(matrix[is_new])[:, 1]

    train_full = old.join(summarize_text(old_ids, old_text), on="product_id")
    train_small = stack_draws(old, old_ids, old_text)
    tests = {"all reviews": new.join(summarize_text(new_ids, new_text), on="product_id"),
             "10-17 reviews": stack_draws(new, new_ids, new_text)}
    results = []
    for name, (signals, use_small) in VARIANTS.items():
        train = train_small if use_small else train_full
        pipe = product_model(get_models()["logreg"], signals).fit(train[BASE + signals], train.target_binary)
        for subset, test in tests.items():
            score = score_vector(pipe, test[BASE + signals])
            row = evaluate("newest Sephora products", subset, test.target_binary, score, test.group_id)
            # Five small samples of one product still count as one product.
            results.append({**row, "n": len(new), "model": name, "cutoff": cutoff})
    return results


def main():
    results = check_reviews()
    products, reviews, matrix = load_inputs()
    dates = pd.read_parquet(SEPHORA_REVIEWS, columns=["product_id", "submission_time"])
    products["first_review"] = products.product_id.map(dates.groupby("product_id").submission_time.min())
    for cutoff in CUTOFFS:
        results += check_products(products, reviews, matrix, cutoff)
    report = pd.DataFrame(results).round(4)
    report.to_csv(REPORT, index=False)
    print(report.drop(columns="check").to_string(index=False))


if __name__ == "__main__":
    main()
