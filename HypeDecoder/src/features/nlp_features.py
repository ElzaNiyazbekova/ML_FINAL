"""Learn review polarity from text and summarize ingredient functions."""
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import SGDClassifier

from src.features.formula_patterns import FAMILIES

POLARITY = ["mean_positive_score", "negative_share", "score_spread"]
VOLUME = ["log_review_count"]
_WORDS = re.compile(r"[a-z]+|[.!?,;:]")
_CONTRACTION = re.compile(r"n['’]t\b")


def context_tokens(text):
    """Retain word order and mark a short negated span up to a clause boundary."""
    tokens = []
    remaining = 0
    for word in _WORDS.findall(_CONTRACTION.sub(" not", text.lower())):
        if not word.isalpha() or word in {"but", "however", "yet"}:
            remaining = 0
            continue
        if word in {"no", "never", "not", "without"}:
            remaining = 3
            tokens.append(word)
        elif remaining:
            tokens.append("neg_" + word)
            remaining -= 1
        else:
            tokens.append(word)
    return tokens


def vectorize(texts):
    # Hashing is stateless. No review vocabulary or raw text goes in the artifact.
    return HashingVectorizer(
        tokenizer=context_tokens, token_pattern=None, lowercase=False,
        ngram_range=(1, 2), n_features=2**19, dtype=np.float32,
    ).transform(texts)


def fit_sentiment(matrix, labels):
    """Recommendation is a weak polarity label. Missing responses are excluded."""
    return SGDClassifier(loss="log_loss", alpha=1e-5, max_iter=60, tol=1e-3,
                         class_weight="balanced", random_state=42).fit(matrix, labels)


def summarize_text(product_ids, scores):
    frame = pd.DataFrame({"product_id": np.asarray(product_ids), "score": scores,
                          "negative": np.asarray(scores) < 0.5})
    return frame.groupby("product_id").agg(
        mean_positive_score=("score", "mean"), negative_share=("negative", "mean"),
        score_spread=("score", "std"),
    )


def ingredient_roles(tokens):
    """Return dictionary matches for explanation. Membership can overlap."""
    names = set(tokens)
    return {role: sorted(names & entries) for role, entries in FAMILIES.items()
            if names & entries}
