"""Similar products by shared ingredients, and the best basket within a budget."""
from decimal import Decimal, InvalidOperation
from numbers import Integral
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS_MERGED = ROOT / "data/interim/products_merged.csv"
SKIN_RATINGS = ROOT / "data/interim/reviews_by_skin_type.csv"

MIN_SKIN_RATINGS = 10
SKIN_TYPES = ("normal", "combination", "oily", "dry")
WORTH_IT, FLAGGED, UNKNOWN = "Worth it", "Mixed or Overhyped", "Unavailable"
NAMES = ["product_id", "brand_name", "product_name", "functional_category"]
SWAP_FIELDS = ["quantity", "similarity", "shared_ingredients", "shared_count", "candidate_verdict",
               "evidence_count", "price_change", "skin_type_rating", "skin_type_count",
               "skin_evidence_note", "skin_type_polarity"]


def verdict_from_gap(hype_gap):
    if hype_gap <= -20:
        return "Worth it"
    if hype_gap >= 20:
        return "Overhyped"
    return "Mixed"


def jaccard_similarity(tokens_a, tokens_b):
    """Return shared / all ingredients and the shared names, or None if a list is empty."""
    a, b = ({t.strip().lower() for t in tokens if t.strip()} for tokens in (tokens_a, tokens_b))
    if not a or not b:
        return None, []
    return len(a & b) / len(a | b), sorted(a & b)


def load_catalog():
    """Return products with the v6 flag and the reference verdict, and ratings by skin type."""
    from src.recommender.evidence import load_evidence  # slow, so only when the data is needed

    products, polarity = load_evidence()
    stock = pd.read_csv(PRODUCTS_MERGED, usecols=["product_id", "out_of_stock"])
    catalog = products.merge(stock, how="left", on="product_id", validate="1:1")
    catalog["out_of_stock"] = catalog.out_of_stock.ne(0)
    catalog["verdict"] = catalog.hype_gap.map(verdict_from_gap)
    catalog["tokens_set"] = catalog.tokens_list.map(set)
    skin = pd.read_csv(SKIN_RATINGS).merge(polarity, on=["product_id", "skin_type"], how="left", validate="1:1")
    return catalog, skin


def _use_v6_verdicts(catalog, v6_flags=None):
    """Replace the reference verdict with the v6 one. v6_flags can override single products."""
    catalog = catalog.copy()
    for pid, flag in (v6_flags or {}).items():
        catalog.loc[catalog.product_id.eq(pid), "v6_flag"] = flag
    catalog["verdict"] = catalog.v6_flag.map({True: FLAGGED, False: WORTH_IT}).fillna(UNKNOWN)
    return catalog


def _skin_info(skin_df, skin_type):
    """What reviewers with this skin type say about each product."""
    if not skin_type:
        return {}
    if skin_type not in SKIN_TYPES:
        raise ValueError("Unsupported skin type")
    result = {}
    for row in skin_df[skin_df.skin_type.eq(skin_type)].itertuples():
        count, rating, polarity = int(row.review_count), None, None
        if row.positive_texts + row.negative_texts >= MIN_SKIN_RATINGS:
            polarity = {"positive": int(row.positive_texts), "negative": int(row.negative_texts)}
        if count >= MIN_SKIN_RATINGS:
            rating = round(row.mean_rating, 2)
            note = f"Supported by {count} '{skin_type}' ratings (mean {rating:.2f}/5)."
            if polarity is None:
                note += " Fewer than ten usable texts or no subgroup NLP available."
        else:
            note = f"Sparse skin-type evidence ({count} ratings for '{skin_type}'). Overall verdict retained."
        result[row.product_id] = {"skin_type_rating": rating, "skin_type_count": count,
                                  "skin_evidence_note": note, "skin_type_polarity": polarity}
    return result


def find_alternatives(product_id, catalog=None, skin_df=None, skin_type=None, top_k=5):
    """Find Worth it products in the same category with the most similar formula.

    Pass both catalog and skin_df, or neither to load the saved data.
    """
    if catalog is None:
        catalog, skin_df = load_catalog()
    catalog = _use_v6_verdicts(catalog)
    match = catalog[catalog.product_id.eq(product_id)]
    if match.empty:
        return {"status": "product_not_found", "product_id": product_id, "alternatives": [],
                "explanation": f"Product '{product_id}' was not found in the skincare catalog."}

    source = match.iloc[0]
    category = source.functional_category
    result = {**source[NAMES], "original_verdict": source.verdict, "alternatives": []}
    if source.verdict == WORTH_IT:
        return {**result, "status": "no_swap_needed", "explanation": "Worth it. No replacement needed."}
    if source.verdict == UNKNOWN:
        return {**result, "status": "insufficient_evidence",
                "explanation": "Insufficient evidence for a product verdict."}

    pool = catalog[
        catalog.functional_category.eq(category)
        & catalog.verdict.eq(WORTH_IT)
        & catalog.group_id.ne(source.group_id)  # not another size or version of the same product
        & ~catalog.out_of_stock
    ]
    skin = _skin_info(skin_df, skin_type)
    no_skin = {
        "skin_type_rating": None, "skin_type_count": 0, "skin_type_polarity": None,
        "skin_evidence_note": f"No matched ratings for {skin_type}. Overall verdict retained."
        if skin_type else "No skin type selected.",
    }
    alternatives = []
    for item in pool.to_dict("records"):
        similarity, shared = jaccard_similarity(source.tokens_set, item["tokens_set"])
        if similarity is None:
            continue
        alternatives.append({
            **{key: item[key] for key in NAMES},
            "candidate_verdict": item["verdict"],
            "similarity": round(similarity, 4),
            "shared_count": len(shared),
            "shared_ingredients": shared,
            "evidence_count": item["review_count"],
            "overall_mean_rating": round(item["mean_rating"], 2),
            "price_usd": item["price_usd"],
            "price_change": round(item["price_usd"] - source.price_usd, 2),
            **skin.get(item["product_id"], no_skin),
        })
    # Most similar first, then the better skin-type rating, then the lower price.
    alternatives.sort(key=lambda a: (-a["similarity"], -(a["skin_type_rating"] or 0), a["price_usd"], a["product_id"]))
    alternatives = alternatives[:top_k]
    if not alternatives:
        return {**result, "status": "no_alternatives",
                "explanation": f"No in-stock 'Worth it' alternatives found in '{category}'."}
    return {**result, "status": "ok", "original_price_usd": source.price_usd, "alternatives": alternatives,
            "explanation": f"Showing {len(alternatives)} in-stock 'Worth it' alternatives in '{category}', "
                           "ranked by shared / all ingredients (Jaccard)."}


def _cents(value):
    """Dollars to whole cents, so sums are exact."""
    try:
        cents = Decimal(str(value)) * 100
    except InvalidOperation as error:
        raise ValueError("Expected a USD amount") from error
    if not cents.is_finite() or cents < 0 or cents != int(cents):
        raise ValueError("USD amounts must be nonnegative with at most two decimal places")
    return int(cents)


def _cost(item):
    return _cents(item["price_usd"]) * item["quantity"]


def _best_basket(options, limit):
    """Choose one option per product: most swaps, then most similar, then best skin ratings.

    Dynamic programming: after each product, keep the best basket for every total price.
    """
    baskets = {0: ((0, 0, 0), [])}  # total in cents: (score, items)
    for choices in options:
        candidates = {}
        for item in choices:
            price = _cost(item)
            gain = (
                int(item["replaced_from"] is not None),
                round(item.get("similarity", 0) * 10000),
                round((item.get("skin_type_rating") or 0) * 100),
            )
            for cost, (score, basket) in baskets.items():
                total = cost + price
                new_score = tuple(a + b for a, b in zip(score, gain))
                if total <= limit and (total not in candidates or new_score > candidates[total][0]):
                    candidates[total] = new_score, basket + [item]
        # Drop a basket when a cheaper one is at least as good.
        baskets, best = {}, None
        for total in sorted(candidates):
            if best is None or candidates[total][0] > best:
                baskets[total] = candidates[total]
                best = candidates[total][0]
    return baskets[max(baskets)][1]  # the most expensive one left has the best score


def optimize_cart(cart_items, budget, catalog=None, skin_df=None, skin_type=None, v6_flags=None):
    """Replace flagged products with similar Worth it ones so that the basket fits the budget."""
    limit = _cents(budget)
    quantities = {}
    for item in cart_items:
        quantity = item.get("quantity", 1)
        if isinstance(quantity, bool) or not isinstance(quantity, Integral) or quantity < 1:
            raise ValueError(f"Quantity must be a positive integer for {item['product_id']}")
        quantities[item["product_id"]] = quantities.get(item["product_id"], 0) + quantity
    if not quantities:
        raise ValueError("Expected at least one product")
    if catalog is None:
        catalog, skin_df = load_catalog()
    catalog = _use_v6_verdicts(catalog, v6_flags)

    original, options, notes = [], [], []
    for pid, quantity in quantities.items():
        match = catalog[catalog.product_id.eq(pid)]
        if match.empty:
            raise ValueError(f"Expected one catalog entry for {pid}")
        kept = {**match.iloc[0][NAMES + ["verdict", "price_usd"]], "quantity": quantity, "replaced_from": None}
        found = find_alternatives(pid, catalog, skin_df, skin_type, top_k=None)
        if not found["alternatives"]:
            notes.append(found["explanation"])
        swaps = [{**a, "verdict": a["candidate_verdict"], "quantity": quantity, "replaced_from": pid}
                 for a in found["alternatives"]]
        original.append(kept)
        options.append([kept] + swaps)

    original_cost = sum(map(_cost, original))
    cheapest = sum(min(map(_cost, choices)) for choices in options)
    result = {
        "budget": limit / 100,
        "original_cart": original,
        "original_total": original_cost / 100,
        "cheapest_possible_total": cheapest / 100,
        "notes": notes,
    }
    if cheapest > limit:
        shortfall = (cheapest - limit) / 100
        return {
            **result, "status": "no_match_budget", "proposed_cart": None, "revised_total": None,
            "savings": 0.0, "swaps": [], "remaining_budget_gap": -shortfall, "shortfall": shortfall,
            "explanation": f"Lowest basket total is ${cheapest / 100:.2f}, ${shortfall:.2f} over budget. "
                           "Original cart preserved.",
        }

    chosen = _best_basket(options, limit)
    total = sum(map(_cost, chosen))
    swaps = [
        {**{key: item[key] for key in SWAP_FIELDS},
         "from_id": item["replaced_from"], "to_id": item["product_id"], "to_name": item["product_name"]}
        for item in chosen if item["replaced_from"]
    ]
    if swaps:
        status = "matched"
    elif all(item["verdict"] == WORTH_IT for item in original):
        status = "no_swap_needed"
    else:
        status = "no_eligible_swap_within_budget"
    return {
        **result, "status": status, "proposed_cart": chosen, "swaps": swaps,
        "revised_total": total / 100,
        "savings": (original_cost - total) / 100,
        "remaining_budget_gap": (limit - total) / 100,
        "explanation": f"Proposed total ${total / 100:.2f} with ${(limit - total) / 100:.2f} remaining. "
                       "Original cart preserved until accepted.",
    }
