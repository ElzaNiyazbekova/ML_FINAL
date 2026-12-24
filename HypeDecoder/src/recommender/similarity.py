"""Day 12 (E3 & E4): ingredient-overlap alternatives and full-cart budget checks."""

from decimal import Decimal, InvalidOperation
from numbers import Integral
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS_MERGED = ROOT / "data/interim/products_merged.csv"
SKIN_RATINGS = ROOT / "data/interim/reviews_by_skin_type.csv"

MIN_SKIN_RATINGS = 10
QUALIFYING_VERDICTS = ("Worth it",)
FLAGGED_VERDICTS = ("Mixed", "Overhyped", "Mixed or Overhyped")


def verdict_from_gap(hype_gap: float) -> str:
    if hype_gap <= -20:
        return "Worth it"
    if hype_gap >= 20:
        return "Overhyped"
    return "Mixed"


def parse_tokens(raw) -> set[str]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return set()
    if isinstance(raw, (list, tuple, set)):
        return {str(t).strip().lower() for t in raw if str(t).strip()}
    text = str(raw).strip()
    if not text:
        return set()
    try:
        items = json.loads(text)
        if isinstance(items, list):
            return {str(t).strip().lower() for t in items if str(t).strip()}
    except json.JSONDecodeError:
        pass
    return {p.strip().lower() for p in text.replace("||", ",").split(",") if p.strip()}


def jaccard_similarity(tokens_a, tokens_b) -> tuple[float | None, list[str]]:
    """Return (|A n B| / |A u B|, sorted shared ingredients). Avoid empty sets."""
    set_a = parse_tokens(tokens_a)
    set_b = parse_tokens(tokens_b)
    if not set_a or not set_b:
        return None, []
    shared = sorted(set_a & set_b)
    union_count = len(set_a | set_b)
    return len(shared) / union_count, shared


def load_catalog() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply v6 to the historical cohort and keep the reference rule separate."""
    from src.recommender.evidence import load_evidence

    products, polarity = load_evidence()
    stock = pd.read_csv(PRODUCTS_MERGED, usecols=["product_id", "out_of_stock"])
    cat = products.merge(stock, how="left", on="product_id", validate="1:1")
    cat["out_of_stock"] = ~cat.out_of_stock.eq(0)
    cat["verdict"] = cat.hype_gap.map(verdict_from_gap)
    cat["tokens_set"] = cat.tokens_list.map(parse_tokens)
    skin = pd.read_csv(SKIN_RATINGS)
    skin["skin_type"] = skin.skin_type.str.strip().str.lower()
    skin = skin.merge(
        polarity, on=["product_id", "skin_type"], how="left", validate="1:1"
    )
    return cat, skin


def _inputs(catalog, skin_df):
    if catalog is None:
        catalog, local_skin = load_catalog()
        if skin_df is None:
            skin_df = local_skin
    if skin_df is None:
        skin_df = pd.DataFrame(
            columns=["product_id", "skin_type", "review_count", "mean_rating"]
        )
    return catalog, skin_df


def _skin_info(skin_df, skin_type, min_ratings):
    if not isinstance(min_ratings, Integral) or min_ratings < MIN_SKIN_RATINGS:
        raise ValueError("Require at least ten ratings for a skin-type tie-break")
    if not skin_type or skin_type.strip().lower() in {"all", "all skin types"}:
        return {}
    key = skin_type.strip().lower()
    if key not in {"normal", "combination", "oily", "dry"}:
        raise ValueError("Unsupported skin type")
    subset = skin_df.loc[skin_df.skin_type == key]
    result = {}
    for row in subset.itertuples():
        count = int(row.review_count)
        rating = None
        if count >= min_ratings and pd.notna(row.mean_rating):
            rating = round(float(row.mean_rating), 2)
            note = f"Supported by {count} '{key}' ratings (mean {rating:.2f}/5)."
        else:
            note = f"Sparse skin-type evidence ({count} ratings for '{key}'). Overall verdict retained."
        pos = getattr(row, "positive_texts", None)
        neg = getattr(row, "negative_texts", None)
        polarity = None
        if pd.notna(pos) and pd.notna(neg) and pos + neg >= 10:
            polarity = {"positive": int(pos), "negative": int(neg)}
        elif count >= min_ratings:
            note += " Fewer than ten usable texts or no subgroup NLP available."
        result[row.product_id] = (rating, count, note, polarity)
    return result


def _with_flags(catalog, flags):
    """Caller-supplied flags must apply equally to sources and candidates."""
    # Preserve the three-class reference in the caller's catalog. The binary
    # classifier cannot distinguish Mixed from Overhyped.
    if not flags and "v6_flag" not in catalog:
        return catalog
    result = catalog.copy()
    if "v6_flag" in result:
        result["verdict"] = result.v6_flag.map(
            {True: "Mixed or Overhyped", False: "Worth it"}
        ).fillna("Unavailable")
    for pid, flag in (flags or {}).items():
        if not pd.api.types.is_bool(flag):
            raise ValueError("A v6 flag must be a boolean")
        match = result.product_id.eq(pid)
        result.loc[match, "verdict"] = "Mixed or Overhyped" if flag else "Worth it"
        if "v6_flag" in result:
            result.loc[match, "v6_flag"] = flag
    return result


def flag_with_v6(
    product_id: str,
    price_usd: float,
    functional_category: str,
    ingredients: str,
    reviews: pd.DataFrame,
    size: str | None = None,
) -> dict:
    """Optional live v6 NLP call (requires scikit-learn/joblib and >=10 usable reviews)."""
    from src.models.predict_nlp import predict_nlp

    return predict_nlp(
        product_id=product_id,
        price_usd=price_usd,
        functional_category=functional_category,
        ingredients=ingredients,
        reviews=reviews,
        size=size,
    )


def find_alternatives(
    product_id: str,
    catalog: pd.DataFrame | None = None,
    skin_df: pd.DataFrame | None = None,
    skin_type: str | None = None,
    top_k: int | None = 5,
    min_skin_ratings: int = MIN_SKIN_RATINGS,
    v6_flag: bool | None = None,
) -> dict:
    """Find same-category Worth it alternatives excluding original family/variants and OOS."""
    catalog, skin_df = _inputs(catalog, skin_df)

    if top_k is not None and (not isinstance(top_k, Integral) or top_k < 1):
        raise ValueError("top_k must be a positive integer")
    catalog = _with_flags(
        catalog, {product_id: v6_flag} if v6_flag is not None else None
    )
    match = catalog.loc[catalog["product_id"] == product_id]
    if match.empty:
        return {
            "status": "product_not_found",
            "product_id": product_id,
            "alternatives": [],
            "explanation": f"Product '{product_id}' was not found in the skincare catalog.",
        }

    src = match.iloc[0]
    src_verdict = str(src["verdict"])
    src_cat = str(src["functional_category"])
    src_group = src["group_id"]
    src_price = float(src["price_usd"])
    src_tokens = src["tokens_set"]

    flag_source = (
        "v6_flag"
        if v6_flag is not None or pd.notna(src.get("v6_flag"))
        else "provided_catalog"
    )
    if src_verdict not in FLAGGED_VERDICTS:
        supported = src_verdict in QUALIFYING_VERDICTS
        return {
            "status": "no_swap_needed" if supported else "insufficient_evidence",
            "product_id": product_id,
            "brand_name": src["brand_name"],
            "product_name": src["product_name"],
            "functional_category": src_cat,
            "original_verdict": src_verdict,
            "flag_source": flag_source,
            "qualifying_verdicts": list(QUALIFYING_VERDICTS),
            "alternatives": [],
            "explanation": "Worth it. No replacement needed."
            if supported
            else "Insufficient evidence for a product verdict.",
        }

    if pd.isna(src_group) or not str(src_group).strip():
        return {
            "status": "insufficient_evidence",
            "product_id": product_id,
            "alternatives": [],
            "explanation": "Cannot exclude variants without the source family ID.",
        }

    if not src_tokens:
        return {
            "status": "empty_ingredients",
            "product_id": product_id,
            "original_verdict": src_verdict,
            "qualifying_verdicts": list(QUALIFYING_VERDICTS),
            "alternatives": [],
            "explanation": "Source product has no parsed ingredients; similarity cannot be scored.",
        }

    pool = catalog.loc[
        (catalog["functional_category"] == src_cat)
        & (catalog["verdict"].isin(QUALIFYING_VERDICTS))
        & (catalog["product_id"] != product_id)
        & (catalog["group_id"] != src_group)
        & catalog.out_of_stock.eq(False)
        & catalog.group_id.notna()
        & catalog.group_id.astype(str).str.strip().ne("")
        & catalog.price_usd.gt(0)
        & catalog.price_usd.lt(float("inf"))
    ]

    skin = _skin_info(
        skin_df.loc[skin_df.product_id.isin(pool.product_id)],
        skin_type,
        min_skin_ratings,
    )
    default_note = (
        "No skin type selected."
        if not skin_type or skin_type.strip().lower() in {"all", "all skin types"}
        else f"No matched ratings for {skin_type}. Overall verdict retained."
    )
    candidates = []
    for _, cand in pool.iterrows():
        sim, shared = jaccard_similarity(src_tokens, cand["tokens_set"])
        if sim is None:
            continue
        skin_rating, skin_count, skin_note, polarity = skin.get(
            cand["product_id"], (None, 0, default_note, None)
        )
        cand_price = float(cand["price_usd"])
        candidates.append(
            {
                "product_id": cand["product_id"],
                "brand_name": cand["brand_name"],
                "product_name": cand["product_name"],
                "functional_category": src_cat,
                "candidate_verdict": str(cand["verdict"]),
                "similarity": round(sim, 4),
                "similarity_label": "ingredient overlap (Jaccard)",
                "shared_count": len(shared),
                "shared_ingredients": shared,
                "evidence_count": int(cand["review_count"]),
                "overall_mean_rating": round(float(cand["mean_rating"]), 2),
                "price_usd": round(cand_price, 2),
                "price_change": round(cand_price - src_price, 2),
                "skin_type_rating": round(skin_rating, 2)
                if skin_rating is not None
                else None,
                "skin_type_count": skin_count,
                "skin_evidence_note": skin_note,
                "skin_type_polarity": polarity,
            }
        )

    # Sort primarily by ingredient overlap (Jaccard), then well-supported skin-type rating
    # as tie-breaker, then cheaper price.
    candidates.sort(
        key=lambda c: (
            -c["similarity"],
            -(c["skin_type_rating"] if c["skin_type_rating"] is not None else -1.0),
            c["price_usd"],
            c["product_id"],
        )
    )
    selected = candidates[:top_k]

    if not selected:
        return {
            "status": "no_alternatives",
            "product_id": product_id,
            "brand_name": src["brand_name"],
            "product_name": src["product_name"],
            "functional_category": src_cat,
            "original_verdict": src_verdict,
            "qualifying_verdicts": list(QUALIFYING_VERDICTS),
            "alternatives": [],
            "explanation": (
                f"No in-stock 'Worth it' alternatives found in '{src_cat}' outside family '{src_group}'."
            ),
        }

    return {
        "status": "ok",
        "product_id": product_id,
        "brand_name": src["brand_name"],
        "product_name": src["product_name"],
        "functional_category": src_cat,
        "original_verdict": src_verdict,
        "flag_source": flag_source,
        "original_price_usd": round(src_price, 2),
        "qualifying_verdicts": list(QUALIFYING_VERDICTS),
        "excluded_rules": [
            "same product_id",
            "same product family / variants (group_id)",
            "out_of_stock products",
            "empty ingredient lists",
        ],
        "alternatives": selected,
        "explanation": (
            f"Showing {len(selected)} in-stock 'Worth it' alternatives in '{src_cat}' "
            f"(flagged via {flag_source} with verdict '{src_verdict}'). "
            "Similarity is Jaccard ingredient overlap (shared / union)."
        ),
    }


def _cents(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Expected a USD amount") from error
    if not amount.is_finite() or amount < 0 or amount * 100 != int(amount * 100):
        raise ValueError(
            "USD amounts must be nonnegative with at most two decimal places"
        )
    return int(amount * 100)


def _cost(item):
    return _cents(item["price_usd"]) * item["quantity"]


def _best_basket(options, limit):
    """Retain the best partial basket per cent total, then discard dominated states."""
    # A cheaper basket with an equal or better score can take every subsequent
    # option available to the more expensive one. All score terms are additive.
    frontier = {0: ((0, 0, 0), [])}
    for choices in options:
        next_states = {}
        for item in choices:
            price = _cost(item)
            swap = int(item["replaced_from"] is not None)
            overlap = round(item.get("similarity", 0) * 10000)
            skin = round((item.get("skin_type_rating") or 0) * 100)
            for cost, ((swaps, similarity, ratings), basket) in frontier.items():
                total = cost + price
                if total > limit:
                    continue
                score = swaps + swap, similarity + overlap, ratings + skin
                if total not in next_states or score > next_states[total][0]:
                    next_states[total] = score, basket + [item]
        frontier = {}
        best = None
        for cost in sorted(next_states):
            score, basket = next_states[cost]
            if best is None or score > best:
                frontier[cost] = score, basket
                best = score
    # Scores strictly increase in price order, so the last state is optimal.
    return frontier[max(frontier)][1]


def optimize_cart(
    cart_items: list[dict],
    budget: float,
    catalog: pd.DataFrame | None = None,
    skin_df: pd.DataFrame | None = None,
    skin_type: str | None = None,
    max_swaps_per_item: int = 3,
    min_skin_ratings: int = MIN_SKIN_RATINGS,
    max_combinations: int = 1000,
    v6_flags: dict[str, bool] | None = None,
) -> dict:
    """Choose the best whole basket. Legacy search caps no longer truncate eligibility."""
    limit = _cents(budget)
    quantities = {}
    for entry in cart_items:
        pid = str(entry["product_id"])
        qty = entry.get("quantity", 1)
        if isinstance(qty, bool) or not isinstance(qty, Integral) or qty < 1:
            raise ValueError(f"Quantity must be a positive integer for {pid}")
        quantities[pid] = quantities.get(pid, 0) + int(qty)
    if not quantities:
        raise ValueError("Expected at least one product")
    catalog, skin_df = _inputs(catalog, skin_df)
    catalog = _with_flags(catalog, v6_flags)
    original, options, notes = [], [], []
    for pid, qty in quantities.items():
        match = catalog.loc[catalog.product_id.eq(pid)]
        if len(match) != 1:
            raise ValueError(f"Expected one catalog entry for {pid}")
        src = match.iloc[0]
        base = {
            key: src[key]
            for key in (
                "product_id",
                "brand_name",
                "product_name",
                "functional_category",
                "verdict",
            )
        }
        base.update(
            price_usd=_cents(src.price_usd) / 100, quantity=qty, replaced_from=None
        )
        original.append(base)
        choices = [base]
        result = find_alternatives(
            pid,
            catalog,
            skin_df,
            skin_type,
            top_k=None,
            min_skin_ratings=min_skin_ratings,
        )
        if not result["alternatives"]:
            notes.append(result["explanation"])
        for alt in result["alternatives"]:
            choices.append(
                {
                    **alt,
                    "quantity": qty,
                    "replaced_from": pid,
                    "verdict": alt["candidate_verdict"],
                }
            )
        options.append(choices)

    original_cost = sum(map(_cost, original))
    # Decisions are independent across product lines. The cheapest possible
    # full basket is the sum of the cheapest option for each whole line.
    minimum = sum(min(map(_cost, choices)) for choices in options)
    result = {
        "strategy": "Exact dynamic programming over all eligible options in USD cents",
        "budget": limit / 100,
        "original_cart": original,
        "original_total": original_cost / 100,
        "cheapest_possible_total": minimum / 100,
        "notes": notes,
    }
    if minimum > limit:
        shortage = minimum - limit
        return {
            **result,
            "status": "no_match_budget",
            "proposed_cart": None,
            "revised_total": None,
            "savings": 0.0,
            "swaps": [],
            "remaining_budget_gap": -shortage / 100,
            "shortfall": shortage / 100,
            "explanation": f"Lowest basket total is ${minimum / 100:.2f}, "
            f"${shortage / 100:.2f} over budget. Original cart preserved.",
        }

    chosen = _best_basket(options, limit)
    total = sum(map(_cost, chosen))
    swaps = []
    for item in chosen:
        if item["replaced_from"] is None:
            continue
        evidence = {
            key: item[key]
            for key in (
                "quantity",
                "similarity",
                "similarity_label",
                "shared_ingredients",
                "shared_count",
                "candidate_verdict",
                "evidence_count",
                "price_change",
                "skin_type_rating",
                "skin_type_count",
                "skin_evidence_note",
                "skin_type_polarity",
            )
        }
        swaps.append(
            {
                **evidence,
                "from_id": item["replaced_from"],
                "to_id": item["product_id"],
                "to_name": item["product_name"],
            }
        )
    if swaps:
        status = "matched"
    elif any(it["verdict"] not in QUALIFYING_VERDICTS for it in original):
        status = "no_eligible_swap_within_budget"
    else:
        status = "no_swap_needed"
    return {
        **result,
        "status": status,
        "proposed_cart": chosen,
        "swaps": swaps,
        "revised_total": total / 100,
        "savings": (original_cost - total) / 100,
        "remaining_budget_gap": (limit - total) / 100,
        "explanation": f"Proposed total ${total / 100:.2f} with ${(limit - total) / 100:.2f} remaining. "
        "Original cart preserved until accepted.",
    }
