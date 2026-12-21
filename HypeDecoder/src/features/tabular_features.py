"""C5 component scores for Moisturizers, docs/ingredient_scoring.md v1.1."""
import json

import pandas as pd


GROUPS = {
    "humectant": {
        "bacillus/ folic acid ferment filtrate extract",
        "butylene glycol",
        "camellia sinensis leaf extract",
        "glycerin",
        "histidine",
        "hyaluronic acid",
        "isomalt",
        "lactic acid",
        "panthenol",
        "pca",
        "propanediol",
        "sclerocarya birrea seed oil",
        "sodium hyaluronate",
        "sodium lactate",
        "sodium pca",
        "sorbitol",
        "trehalose",
        "urea",
    },
    "emollient": {
        "behenyl alcohol",
        "caprylyl glycol",
        "castor oil",
        "cetearyl alcohol",
        "cetearyl olivate",
        "coco-caprylate/caprate",
        "coconut alkanes",
        "dicaprylyl carbonate",
        "dimethicone",
        "glyceryl caprylate",
        "glyceryl stearate",
        "helianthus annuus (sunflower) seed oil",
        "isohexadecane",
        "isopropyl myristate",
        "isopropyl palmitate",
        "jojoba oil",
        "linoleic acid",
        "linolenic acid",
        "propylene glycol",
        "squalane",
    },
    "occlusive": {
        "beeswax",
        "caprylic/capric triglyceride",
        "cetyl alcohol",
        "cholesterol",
        "lecithin",
        "mineral oil",
        "paraffin",
        "petrolatum",
        "stearic acid",
        "stearyl alcohol",
    },
}
KNOWN = set.union(*GROUPS.values())


def ingredient_evidence(tokens):
    """Accept decoded names or the parser's JSON list. Ignore optional colorants."""
    if isinstance(tokens, str):
        try:
            tokens = json.loads(tokens)
        except ValueError:
            return {"ingredient_exclusion": "invalid_tokens"}
    if not isinstance(tokens, list) or not tokens or any(
        not isinstance(t, str) or not t.strip() for t in tokens
    ):
        return {"ingredient_exclusion": "invalid_tokens"}

    names = {" ".join(t.lower().split()) for t in tokens}
    if names.intersection({"glycerol", "glycerine"}):
        names.difference_update({"glycerol", "glycerine"})
        names.add("glycerin")
    evidence = {
        "recognized_count": len(names & KNOWN),
        "unmatched_names": json.dumps(sorted(names - KNOWN), ensure_ascii=False),
    }
    points = 0
    for group, accepted in GROUPS.items():
        hits = sorted(names & accepted)
        evidence[group + "_matches"] = json.dumps(hits)
        evidence[group + "_points"] = int(bool(hits))
        points += int(bool(hits))
    evidence["ingredient_score"] = 100 * points / 3
    return evidence


def review_component(count, mean):
    """Use valid review aggregates from preparation, never catalog ratings."""
    if pd.isna(count) or count < 0 or count % 1:
        return None, "invalid_review_count"
    if count < 10:
        return None, "fewer_than_10_valid_reviews"
    if pd.isna(mean) or not 1 <= mean <= 5:
        return None, "missing_or_invalid_mean"
    return 25 * (mean - 1), None


def score_products(products, features):
    for frame in (products, features):
        if frame.product_id.isna().any() or not frame.product_id.is_unique:
            raise ValueError("Expected one nonmissing product_id per row")
    joined = products.merge(features, on="product_id", how="left", validate="one_to_one")
    records = []
    for row in joined.itertuples(index=False):
        if pd.isna(row.tertiary_category) or row.tertiary_category != "Moisturizers":
            records.append(dict(ingredient_exclusion="unsupported_category",
                                review_exclusion="unsupported_category"))
            continue
        if pd.isna(row.parse_status):
            record = {"ingredient_exclusion": "missing_parse_status"}
        elif row.parse_status != "ok":
            record = {"ingredient_exclusion": "parse_" + str(row.parse_status)}
        else:
            record = ingredient_evidence(row.ingredient_tokens)
        record["review_score"], record["review_exclusion"] = review_component(
            row.review_count, row.mean_rating
        )
        records.append(record)

    columns = ["rubric_version", "ingredient_score", "ingredient_exclusion",
               "recognized_count", "unmatched_names", "review_score", "review_exclusion"]
    for group in GROUPS:
        columns.extend([group + "_matches", group + "_points"])
    scores = pd.DataFrame(records, columns=columns)
    scores["rubric_version"] = "v1.1"
    for column in ["recognized_count", *(g + "_points" for g in GROUPS)]:
        scores[column] = scores[column].astype("Int64")
    return joined.join(scores)
