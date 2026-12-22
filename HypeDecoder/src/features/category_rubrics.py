"""Multi-category skincare ingredient rubrics (v2.0) and modular scorer.

Preserves the frozen v1.1 Moisturizers rubric verbatim from
`src.features.tabular_features` and adds 11 evidence-based functional
categories grounded in standard cosmetic ingredient functions (EU CosIng,
COSMILE Europe, and peer-reviewed dermatology references).

Scores measure presence of documented functional ingredient groups (0-100).
They do NOT establish concentrations, clinical efficacy, SPF rating, or
individual suitability. Unmatched tokens are neither rewarded nor penalized.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.features.tabular_features import GROUPS as MOISTURIZER_V1_1_GROUPS
from src.features.tabular_features import review_component

RUBRIC_VERSION_V2 = "v2.0"

# Shared reusable INCI sets (normalized lowercase tokens)
HUMECTANTS = MOISTURIZER_V1_1_GROUPS["humectant"] | {
    "sodium hyaluronate crosspolymer",
    "hydrolyzed hyaluronic acid",
    "betaine",
    "allantoin",
    "honey",
    "dipropylene glycol",
    "ectoin",
    "polyglutamic acid",
    "beta-glucan",
    "aloe barbadensis leaf juice",
}

EMOLLIENTS = MOISTURIZER_V1_1_GROUPS["emollient"] | {
    "butyrospermum parkii (shea) butter",
    "simmondsia chinensis (jojoba) seed oil",
    "ricinus communis (castor) seed oil",
    "persea gratissima (avocado) oil",
    "prunus amygdalus dulcis (sweet almond) oil",
    "vitis vinifera (grape) seed oil",
    "rosa canina seed oil",
    "rosa canina fruit oil",
    "argania spinosa kernel oil",
    "macadamia ternifolia seed oil",
    "camellia japonica seed oil",
    "olea europaea (olive) fruit oil",
    "theobroma cacao (cocoa) seed butter",
    "mangifera indica (mango) seed butter",
    "ethylhexyl palmitate",
    "cetyl ethylhexanoate",
    "octyldodecanol",
    "isopropyl isostearate",
    "dicaprylyl ether",
    "neopentyl glycol diheptanoate",
}

OCCLUSIVES = MOISTURIZER_V1_1_GROUPS["occlusive"] | {
    "lanolin",
    "cera alba",
    "microcrystalline wax",
    "synthetic wax",
    "ozokerite",
    "hydrogenated polyisobutene",
    "polybutene",
    "copernicia cerifera (carnauba) wax",
    "euphorbia cerifera (candelilla) wax",
    "dimethicone/vinyl dimethicone crosspolymer",
}

SOOTHING_BARRIER = {
    "niacinamide",
    "centella asiatica extract",
    "madecassoside",
    "asiaticoside",
    "allantoin",
    "bisabolol",
    "ceramide np",
    "ceramide ap",
    "ceramide eop",
    "ceramide ng",
    "ceramide ns",
    "phytosphingosine",
    "colloidal oatmeal",
    "avena sativa (oat) kernel flour",
    "avena sativa (oat) kernel extract",
    "chamomilla recutita (matricaria) flower extract",
    "calendula officinalis flower extract",
    "dipotassium glycyrrhizate",
    "beta-glucan",
    "ectoin",
}

ANTIOXIDANTS = {
    "tocopherol",
    "tocopheryl acetate",
    "ascorbic acid",
    "sodium ascorbyl phosphate",
    "magnesium ascorbyl phosphate",
    "ascorbyl glucoside",
    "tetrahexyldecyl ascorbate",
    "3-o-ethyl ascorbic acid",
    "ferulic acid",
    "resveratrol",
    "ubiquinone",
    "camellia sinensis leaf extract",
    "punica granatum extract",
    "vitis vinifera (grape) seed extract",
    "rosemary leaf extract",
    "rosmarinus officinalis (rosemary) leaf extract",
    "bakuchiol",
    "glutathione",
    "green tea extract",
    "epigallocatechin gallate",
}

EXFOLIANTS_CHEMICAL = {
    "glycolic acid",
    "lactic acid",
    "salicylic acid",
    "mandelic acid",
    "malic acid",
    "tartaric acid",
    "citric acid",
    "gluconolactone",
    "lactobionic acid",
    "azelaic acid",
    "phytic acid",
    "papain",
    "bromelain",
    "retinol",
    "retinal",
    "retinyl palmitate",
    "hydroxypinacolone retinoate",
    "adapalene",
    "bakuchiol",
    "willow bark extract",
    "salix alba (willow) bark extract",
}

PHYSICAL_EXFOLIANTS = {
    "hydrated silica",
    "silica",
    "cellulose",
    "microcrystalline cellulose",
    "oryza sativa (rice) bran powder",
    "oryza sativa (rice) powder",
    "juglans regia (walnut) shell powder",
    "bambusa arundinacea stem powder",
    "sucrose",
    "sodium bicarbonate",
    "peridot",
    "pumice",
    "jojoba esters",
    "kaolin",
    "bentonite",
}

SURFACTANTS = {
    "sodium cocoyl isethionate",
    "sodium lauroyl sarcosinate",
    "sodium methyl cocoyl taurate",
    "sodium cocoyl glutamate",
    "disodium cocoyl glutamate",
    "cocamidopropyl betaine",
    "coco-betaine",
    "lauryl glucoside",
    "coco-glucoside",
    "decyl glucoside",
    "caprylyl/capryl glucoside",
    "sodium lauryl sulfate",
    "sodium laureth sulfate",
    "ammonium lauryl sulfate",
    "sodium c14-16 olefin sulfonate",
    "peg-6 caprylic/capric glycerides",
    "poloxamer 184",
    "polyglyceryl-4 caprate",
    "polyglyceryl-10 laurate",
    "polysorbate 20",
    "polysorbate 60",
    "sorbitan olivate",
    "sodium cocoyl glycinate",
    "potassium cocoyl glycinate",
}

CLAYS_ABSORBENTS = {
    "kaolin",
    "bentonite",
    "montmorillonite",
    "illite",
    "charcoal powder",
    "silica",
    "zinc oxide",
    "titanium dioxide",
    "calamine",
    "magnesium aluminum silicate",
}

UV_FILTERS = {
    "zinc oxide",
    "titanium dioxide",
    "avobenzone",
    "butyl methoxydibenzoylmethane",
    "homosalate",
    "octisalate",
    "ethylhexyl salicylate",
    "octocrylene",
    "octinoxate",
    "ethylhexyl methoxycinnamate",
    "oxybenzone",
    "benzophenone-3",
    "ensulizole",
    "phenylbenzimidazole sulfonic acid",
    "bis-ethylhexyloxyphenol methoxyphenyl triazine",
    "ethylhexyl triazone",
    "diethylamino hydroxybenzoyl hexyl benzoate",
}

ACNE_ACTIVES = {
    "salicylic acid",
    "benzoyl peroxide",
    "sulfur",
    "azelaic acid",
    "niacinamide",
    "adapalene",
    "zinc pca",
    "melaleuca alternifolia (tea tree) leaf oil",
    "glycolic acid",
    "lactic acid",
    "gluconolactone",
    "retinol",
    "willow bark extract",
    "salix alba (willow) bark extract",
}

EYE_TARGETED_ACTIVES = ANTIOXIDANTS | SOOTHING_BARRIER | {
    "caffeine",
    "adenosine",
    "palmitoyl tripeptide-1",
    "palmitoyl tetrapeptide-7",
    "acetyl hexapeptide-8",
    "palmitoyl tripeptide-38",
    "aesculus hippocastanum (horse chestnut) seed extract",
    "arnica montana flower extract",
    "hesperidin methyl chalcone",
}

# Category-specific functional rubrics (order defines priority so each token scores once)
RUBRICS: dict[str, dict[str, object]] = {
    "moisturizers": {
        "rubric_version": "v1.1",  # Frozen v1.1 unchanged
        "groups": MOISTURIZER_V1_1_GROUPS,
        "description": "Frozen v1.1 Moisturizers rubric: humectant, emollient, occlusive (equal weights, cap 1 each).",
    },
    "face_serums": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "humectant": HUMECTANTS,
            "barrier_soothing": SOOTHING_BARRIER,
            "antioxidant_brightening": ANTIOXIDANTS,
            "exfoliant_retinoid": EXFOLIANTS_CHEMICAL,
        },
        "description": "Serum functional coverage: hydration, barrier/soothing, antioxidants, resurfacing/retinoids.",
    },
    "cleansers": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "surfactant": SURFACTANTS,
            "humectant": HUMECTANTS,
            "emollient": EMOLLIENTS,
            "soothing_barrier": SOOTHING_BARRIER,
        },
        "description": "Cleanser coverage: cleansing surfactants balanced with humectants, emollients, and soothing agents.",
    },
    "eye_treatments": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "humectant": HUMECTANTS,
            "emollient": EMOLLIENTS,
            "eye_targeted_active": EYE_TARGETED_ACTIVES,
            "occlusive": OCCLUSIVES,
        },
        "description": "Eye care coverage: hydration, emollients, targeted soothing/antioxidant/peptide actives, occlusives.",
    },
    "face_masks": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "humectant": HUMECTANTS,
            "emollient": EMOLLIENTS,
            "clay_absorbent_or_exfoliant": CLAYS_ABSORBENTS | EXFOLIANTS_CHEMICAL,
            "soothing_antioxidant": SOOTHING_BARRIER | ANTIOXIDANTS,
        },
        "description": "Face mask coverage: hydration, conditioning lipids, clays/exfoliants, soothing/antioxidant support.",
    },
    "sunscreens": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "uv_filter": UV_FILTERS,
            "humectant": HUMECTANTS,
            "antioxidant": ANTIOXIDANTS,
            "emollient": EMOLLIENTS,
        },
        "description": "Sunscreen ingredient coverage (NOTE: does NOT verify SPF, concentration, or broad-spectrum efficacy).",
    },
    "toners": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "humectant": HUMECTANTS,
            "soothing_barrier": SOOTHING_BARRIER,
            "exfoliant_acid": EXFOLIANTS_CHEMICAL,
            "antioxidant": ANTIOXIDANTS,
        },
        "description": "Toner coverage: humectants, soothing/barrier agents, exfoliating acids, antioxidants.",
    },
    "mists_essences": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "humectant": HUMECTANTS,
            "soothing_barrier": SOOTHING_BARRIER,
            "antioxidant": ANTIOXIDANTS,
            "emollient": EMOLLIENTS,
        },
        "description": "Mist & essence coverage: lightweight humectants, soothing agents, antioxidants, emollients.",
    },
    "face_oils": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "emollient_oil": EMOLLIENTS,
            "antioxidant": ANTIOXIDANTS,
            "occlusive_lipid": OCCLUSIVES,
            "soothing_barrier": SOOTHING_BARRIER,
        },
        "description": "Face oil coverage: emollient fatty-acid oils, antioxidants, occlusive lipids, soothing actives.",
    },
    "exfoliators": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "chemical_exfoliant": EXFOLIANTS_CHEMICAL,
            "physical_exfoliant": PHYSICAL_EXFOLIANTS,
            "humectant": HUMECTANTS,
            "soothing_barrier": SOOTHING_BARRIER,
        },
        "description": "Exfoliator coverage: chemical exfoliants, physical resurfacers, humectants, soothing buffers.",
    },
    "acne_treatments": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "acne_active": ACNE_ACTIVES,
            "soothing_barrier": SOOTHING_BARRIER,
            "humectant": HUMECTANTS,
            "antioxidant": ANTIOXIDANTS,
        },
        "description": "Blemish/acne treatment coverage: keratolytic/blemish actives, soothing barrier, hydration, antioxidants.",
    },
    "lip_treatments": {
        "rubric_version": RUBRIC_VERSION_V2,
        "groups": {
            "occlusive": OCCLUSIVES,
            "emollient": EMOLLIENTS,
            "humectant": HUMECTANTS,
            "antioxidant_soothing": ANTIOXIDANTS | SOOTHING_BARRIER,
        },
        "description": "Lip balm/treatment coverage: occlusive waxes, emollient oils/butters, humectants, antioxidants/soothing.",
    },
}

TERTIARY_TO_FUNCTIONAL = {
    "Moisturizers": "moisturizers",
    "Face Serums": "face_serums",
    "Face Wash & Cleansers": "cleansers",
    "Eye Creams & Treatments": "eye_treatments",
    "Face Masks": "face_masks",
    "Face Sunscreen": "sunscreens",
    "Toners": "toners",
    "Mists & Essences": "mists_essences",
    "Face Oils": "face_oils",
    "Exfoliators": "exfoliators",
    "Blemish & Acne Treatments": "acne_treatments",
}


def assign_functional_category(primary, secondary, tertiary):
    """Map catalog categories to a defensible functional rubric without guessing."""
    if pd.isna(primary) or primary != "Skincare":
        return None, "unsupported_primary_category"
    if pd.notna(tertiary) and tertiary in TERTIARY_TO_FUNCTIONAL:
        return TERTIARY_TO_FUNCTIONAL[tertiary], None
    if pd.isna(tertiary) and secondary == "Lip Balms & Treatments":
        return "lip_treatments", None
    if pd.isna(tertiary):
        return None, "pending_missing_tertiary_category"
    return None, "pending_unsupported_category"


def score_tokens_for_category(tokens_raw, functional_category):
    """Score a parsed ingredient list using the category's functional rubric."""
    rubric = RUBRICS[functional_category]
    groups = rubric["groups"]

    if isinstance(tokens_raw, str):
        try:
            tokens = json.loads(tokens_raw)
        except ValueError:
            return {"ingredient_exclusion": "invalid_tokens"}
    else:
        tokens = tokens_raw

    if not isinstance(tokens, list) or not tokens or any(
        not isinstance(t, str) or not t.strip() for t in tokens
    ):
        return {"ingredient_exclusion": "invalid_tokens"}

    names = {" ".join(t.lower().split()) for t in tokens}
    if names.intersection({"glycerol", "glycerine"}):
        names.difference_update({"glycerol", "glycerine"})
        names.add("glycerin")

    # Assign each matched token to at most ONE group using dict order
    remaining = set(names)
    matched_groups = []
    matched_ingredients = {}
    points = 0
    for grp_name, accepted in groups.items():
        hits = sorted(remaining & accepted)
        if hits:
            remaining -= set(hits)
            matched_groups.append(grp_name)
            matched_ingredients[grp_name] = hits
            points += 1

    total_groups = len(groups)
    ing_score = 100.0 * points / total_groups
    return {
        "rubric_version": rubric["rubric_version"],
        "ingredient_score": ing_score,
        "ingredient_exclusion": "",
        "recognized_count": sum(len(v) for v in matched_ingredients.values()),
        "matched_group_count": points,
        "total_group_count": total_groups,
        "matched_groups": json.dumps(matched_groups),
        "matched_ingredients": json.dumps(matched_ingredients, ensure_ascii=False),
        "unmatched_count": len(remaining),
    }


def build_scored_v2() -> pd.DataFrame:
    root = Path(__file__).resolve().parents[2]
    merged = pd.read_csv(root / "data/interim/products_merged.csv", dtype={"product_id": str})
    ingr = pd.read_csv(root / "data/interim/ingredient_features.csv", dtype={"product_id": str})

    df = merged.merge(
        ingr[["product_id", "ingredient_tokens", "ingredient_count", "parse_status", "parse_reason"]],
        on="product_id",
        how="left",
        validate="one_to_one",
    )
    assert len(df) == 4092 and df["product_id"].is_unique

    records = []
    for row in df.itertuples(index=False):
        func_cat, cat_reason = assign_functional_category(
            row.primary_category, row.secondary_category, row.tertiary_category
        )
        base = {
            "product_id": row.product_id,
            "primary_category": row.primary_category,
            "secondary_category": row.secondary_category,
            "tertiary_category": row.tertiary_category,
            "functional_category": func_cat or "",
            "price_usd": row.price_usd,
            "size": row.size,
            "loves_count": row.loves_count,
            "brand_name": row.brand_name,
            "product_name": row.product_name,
            "review_count": row.review_count,
            "mean_rating": row.mean_rating,
            "ingredient_tokens": row.ingredient_tokens,
            "ingredient_count": row.ingredient_count,
            "parse_status": row.parse_status,
            "rubric_version": "",
            "ingredient_score": float("nan"),
            "ingredient_exclusion": "",
            "review_score": float("nan"),
            "review_exclusion": "",
            "product_score": float("nan"),
            "recognized_count": pd.NA,
            "matched_group_count": pd.NA,
            "total_group_count": pd.NA,
            "matched_groups": "[]",
            "matched_ingredients": "{}",
            "unmatched_count": pd.NA,
            "eligibility_status": "insufficient_data",
            "exclusion_reason": "",
        }

        if cat_reason:
            base["ingredient_exclusion"] = cat_reason
            base["review_exclusion"] = cat_reason
            base["exclusion_reason"] = cat_reason
            records.append(base)
            continue

        if pd.isna(row.parse_status):
            base["ingredient_exclusion"] = "missing_parse_status"
        elif row.parse_status != "ok":
            base["ingredient_exclusion"] = f"parse_{row.parse_status}"
        else:
            res = score_tokens_for_category(row.ingredient_tokens, func_cat)
            base.update(res)

        rev_score, rev_excl = review_component(row.review_count, row.mean_rating)
        base["review_score"] = rev_score if rev_score is not None else float("nan")
        base["review_exclusion"] = rev_excl or ""

        if pd.notna(base["ingredient_score"]) and pd.notna(base["review_score"]):
            base["product_score"] = 0.70 * base["ingredient_score"] + 0.30 * base["review_score"]
            base["eligibility_status"] = "eligible_for_ranking"
        else:
            reasons = [r for r in (base["ingredient_exclusion"], base["review_exclusion"]) if r]
            base["exclusion_reason"] = " + ".join(dict.fromkeys(reasons))

        records.append(base)

    out = pd.DataFrame(records)
    out_path = root / "data/interim/products_scored_v2.csv"
    out.to_csv(out_path, index=False)
    print(f"Saved: {out_path} ({len(out)} rows)")
    print("\nEligible for ranking by functional_category:")
    elig = out[out["eligibility_status"] == "eligible_for_ranking"]
    print(elig.groupby(["functional_category", "rubric_version"]).size().sort_values(ascending=False).to_string())
    print(f"\nTotal eligible for ranking: {len(elig)}")
    return out


if __name__ == "__main__":
    build_scored_v2()
