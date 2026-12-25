"""Train v6 without review count and score the new products with it.

v6 uses the number of reviews as a sign of popularity. New products were collected with only
10 to 18 reviews each, so that number means something else for them.

    python -m src.new_products.train_fresh --simple          # train the final model on all reviews
    python -m src.new_products.train_fresh --simple --score  # score the new products with it

Without --simple: compare the variants on historical folds and save the best one for short
review histories. It is the earlier variant. On the newest Sephora products the simple one
did better (src.new_products.check_fresh). The v6 files are never written.
"""
import argparse

import joblib
import numpy as np
import pandas as pd

from src.features.nlp_features import POLARITY, VOLUME, fit_sentiment, summarize_text
from src.models.predict_nlp import _validated_tokens, add_product, analyze_reviews
from src.models.train_nlp import BASE, cross_fit, load_inputs, metrics, product_model, save_model, score_vector
from src.models.train_v4 import ROOT, get_models

DATA = ROOT / "data/new_products"
PRODUCTS = DATA / "collected/fresh_products_2026-12-24.csv"
REVIEWS = DATA / "collected/fresh_reviews_2026-12-24.csv"
V6_SCORES = DATA / "scores/fresh_products_scored.csv"
SCORES = DATA / "scores/fresh_products_scored_no_count.csv"
SIMPLE_SCORES = DATA / "scores/fresh_products_scored_no_count_simple.csv"
MODEL = ROOT / "models/v6_no_count/nlp_verdict.joblib"
SIMPLE_MODEL = ROOT / "models/v6_no_count_simple/nlp_verdict.joblib"
REPORT = ROOT / "reports/new_products/fresh_model_evaluation.csv"
DRAWS = 5

# name: (review columns, train on 10 to 17 reviews per product)
VARIANTS = {
    "v6": (POLARITY + VOLUME, False),
    "no_count": (POLARITY, False),
    "no_count_small_samples": (POLARITY, True),
}


def small_sample(ids, scores, seed):
    """Keep 10 to 17 random reviews per product, as in the new collection."""
    frame = pd.DataFrame({"id": np.asarray(ids), "score": scores}).sample(frac=1, random_state=seed)
    names = np.sort(frame.id.unique())
    limit = pd.Series(np.random.default_rng(seed).integers(10, 18, len(names)), index=names)
    kept = frame[frame.groupby("id").cumcount() < frame.id.map(limit)]
    stats = summarize_text(kept.id, kept.score.to_numpy())
    stats["log_review_count"] = np.log1p(kept.id.value_counts())
    return stats


def stack_draws(products, ids, scores):
    """Repeat the products with five different small samples of their reviews."""
    products = products.drop(columns="log_review_count")
    return pd.concat([products.join(small_sample(ids, scores, seed), on="product_id")
                      for seed in range(DRAWS)], ignore_index=True)


def compare_variants(products, reviews, nested):
    """Test each variant on all reviews and on small samples, five folds each."""
    y, folds = products.target_binary.to_numpy(), products.fold.to_numpy()
    logreg = get_models()["logreg"]
    all_scores = {name: np.empty(len(y)) for name in VARIANTS}
    small_scores = {name: np.empty((DRAWS, len(y))) for name in VARIANTS}
    for fold, text_scores in nested.items():
        full = products.join(summarize_text(reviews.product_id, text_scores), on="product_id")
        small = stack_draws(products, reviews.product_id, text_scores)
        for name, (signals, use_small) in VARIANTS.items():
            columns = BASE + signals
            train = small if use_small else full
            train = train[train.fold.ne(fold)]
            pipe = product_model(logreg, signals).fit(train[columns], train.target_binary)
            test = folds == fold
            all_scores[name][test] = score_vector(pipe, full.loc[test, columns])
            small_test = small.loc[small.fold.eq(fold), columns]
            small_scores[name][:, test] = score_vector(pipe, small_test).reshape(DRAWS, -1)

    rows = []
    for name in VARIANTS:
        for tested_on, draws in [("all_reviews", [all_scores[name]]), ("10_to_17_reviews", small_scores[name])]:
            results = pd.DataFrame([metrics(name, y, scores, folds) for scores in draws])
            rows.append({"model": name, "tested_on": tested_on, "draws": len(draws),
                         **results.drop(columns="model").mean().round(4)})
    return pd.DataFrame(rows)


def train(simple):
    products, reviews, matrix = load_inputs()
    answers = reviews.is_recommended.to_numpy(float)
    known = np.isfinite(answers)
    text_scores, nested = cross_fit(matrix, reviews.fold.to_numpy(), answers)

    path, version, chosen = SIMPLE_MODEL, "v6_no_count_simple", "no_count"
    if not simple:
        report = compare_variants(products, reviews, nested)
        report.to_csv(REPORT, index=False)
        print(report[["model", "tested_on", "accuracy", "oof_macro_f1", "roc_auc", "recall_1", "specificity_0"]]
              .to_string(index=False))
        candidates = report[report.tested_on.eq("10_to_17_reviews") & report.model.ne("v6")]
        path, version = MODEL, "v6_no_count"
        chosen = candidates.loc[candidates.oof_macro_f1.idxmax(), "model"]
        print("Chosen on historical folds:", chosen)

    signals, use_small = VARIANTS[chosen]
    if use_small:
        data = stack_draws(products, reviews.product_id, text_scores)
    else:
        data = products.join(summarize_text(reviews.product_id, text_scores), on="product_id")
    save_model(path, version, chosen, data, signals, fit_sentiment(matrix[known], answers[known]))


def score(model, output):
    """Score the new products that v6 could also score."""
    bundle = joblib.load(model)
    ids = {"product_id": str}
    reviews = pd.read_csv(REVIEWS, dtype=ids).dropna(subset=["review_text"])
    v6 = pd.read_csv(V6_SCORES, dtype=ids).query("v6_eligible")
    ingredients = pd.read_csv(PRODUCTS, dtype=ids, usecols=["product_id", "ingredients"])
    rows = []
    for item in v6.merge(ingredients, on="product_id").to_dict("records"):
        texts = reviews.review_text[reviews.product_id.eq(item["product_id"])]
        scores = analyze_reviews(texts, bundle=bundle).positive_score.dropna().to_numpy()
        # Row 0 uses the real reviews. The other 200 resample them, to see if the verdict is stable.
        rng = np.random.default_rng(42)
        samples = [scores] + [rng.choice(scores, len(scores)) for _ in range(200)]
        stats = pd.concat([summarize_text([i] * len(s), s) for i, s in enumerate(samples)])
        tokens = _validated_tokens(item["price_usd"], item["ingredients"])
        table = add_product(stats, item["price_usd"], item["functional_category"], item["size"], tokens)
        p = score_vector(bundle["pipeline"], table[bundle["feature_schema"]])
        code = int(p[0] >= 0.5)
        rows.append({
            **{key: item[key] for key in ("product_id", "brand_name", "product_name", "functional_category")},
            "usable_texts": len(scores), "prob_mixed_or_overhyped": p[0], "pred_code": code,
            "estimate": bundle["label_names"][code],
            "same_verdict_share": ((p[1:] >= 0.5) == code).mean(),
            "v6_prob": item["v6_prob_mixed_or_overhyped"], "v6_estimate": item["v6_estimate"],
        })
    result = pd.DataFrame(rows)
    result.to_csv(output, index=False)
    print(pd.crosstab(result.v6_estimate, result.estimate))
    print(pd.crosstab(result.functional_category, result.estimate))
    print("Same verdict in at least 90% of resamples:", (result.same_verdict_share >= 0.9).sum(), "of", len(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--score", action="store_true")
    parser.add_argument("--simple", action="store_true")
    args = parser.parse_args()
    if not args.score:
        train(args.simple)
    elif args.simple:
        score(SIMPLE_MODEL, SIMPLE_SCORES)
    else:
        score(MODEL, SCORES)
