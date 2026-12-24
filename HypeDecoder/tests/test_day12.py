"""Offline Day 12 checks with small synthetic catalogs and a brute-force oracle."""

from itertools import product
from random import Random
import unittest

import pandas as pd

from src.recommender.similarity import (
    _best_basket,
    _cost,
    find_alternatives,
    jaccard_similarity,
    optimize_cart,
)


class Day12Checks(unittest.TestCase):
    def setUp(self):
        def row(pid, price, tokens, **extra):
            return dict(
                dict(
                    product_id=pid,
                    group_id=pid,
                    functional_category="toners",
                    brand_name="Test",
                    product_name=pid,
                    out_of_stock=False,
                    price_usd=float(price),
                    verdict="Worth it",
                    v6_flag=False,
                    review_count=55,
                    mean_rating=4.3,
                    tokens_set=set(tokens),
                ),
                **extra,
            )

        self.cat = pd.DataFrame(
            [
                row("original", 50, "abc", v6_flag=True),
                row("other", 35, "abc", verdict="Mixed"),
                row("second", 33, "ab"),
                row("third", 27, "ac"),
                row("cheap", 10, "a"),
                row("sibling", 1, "abc", group_id="original"),
                row("sold", 1, "abc", out_of_stock=True),
                row("flagged", 1, "abc", v6_flag=True),
                row("wrong", 1, "abc", functional_category="face_oils"),
                row("empty", 1, ""),
            ]
        )
        self.skin = pd.DataFrame(
            [
                dict(
                    product_id="second",
                    skin_type="dry",
                    review_count=9,
                    mean_rating=5,
                    positive_texts=9,
                    negative_texts=0,
                ),
                dict(
                    product_id="third",
                    skin_type="dry",
                    review_count=10,
                    mean_rating=4,
                    positive_texts=7,
                    negative_texts=3,
                ),
            ]
        )

    def basket(self, budget, **kwargs):
        return optimize_cart(
            [dict(product_id="original", quantity=2)],
            budget,
            self.cat,
            self.skin,
            **kwargs,
        )

    def test_filter_and_rank(self):
        self.assertEqual(jaccard_similarity(["a", "b", "c"], ["a", "b", "d"])[0], 0.5)
        self.assertIsNone(jaccard_similarity([], ["a"])[0])
        result = find_alternatives("original", self.cat, self.skin, "dry")
        self.assertEqual(result["flag_source"], "v6_flag")
        options = result["alternatives"]
        self.assertEqual(
            [o["product_id"] for o in options], ["other", "third", "second", "cheap"]
        )
        self.assertIsNone(options[2]["skin_type_rating"])
        self.assertIsNone(options[2]["skin_type_polarity"])
        self.assertEqual(
            options[1]["skin_type_polarity"], {"positive": 7, "negative": 3}
        )
        self.assertEqual(options[1]["shared_ingredients"], ["a", "c"])

    def test_budget_search_includes_fourth_choice_even_with_legacy_caps(self):
        r = self.basket(20, max_swaps_per_item=1, max_combinations=1)
        self.assertEqual(r["status"], "matched")
        self.assertEqual(r["swaps"][0]["to_id"], "cheap")
        self.assertEqual(r["revised_total"], 20)
        self.assertEqual(r["remaining_budget_gap"], 0)
        self.assertEqual(r["original_total"], 100)
        self.assertEqual(r["savings"], 80)
        self.assertEqual(r["original_cart"][0]["quantity"], 2)
        self.assertEqual(r["proposed_cart"][0]["quantity"], 2)
        r = self.basket(19.99)
        self.assertEqual(r["shortfall"], 0.01)
        self.assertEqual(r["cheapest_possible_total"], 20)
        self.assertIsNone(r["proposed_cart"])

    def test_flags_for_sources_and_candidates(self):
        self.assertEqual(
            self.basket(100, v6_flags={"original": False})["status"], "no_swap_needed"
        )
        result = self.basket(100, v6_flags={"other": True}, skin_type="dry")
        self.assertEqual(result["swaps"][0]["to_id"], "third")
        self.assertTrue(self.cat.iloc[0].v6_flag)
        self.assertFalse(self.cat.iloc[1].v6_flag)

    def test_duplicates_money_and_validation(self):
        cart = [{"product_id": "original"}] * 2
        self.cat.loc[self.cat.product_id == "cheap", "price_usd"] = 0.1
        r = optimize_cart(cart, 0.30, self.cat, self.skin)
        self.assertEqual(r["remaining_budget_gap"], 0.10)
        self.assertEqual(r["swaps"][0]["quantity"], 2)
        self.assertEqual(cart, [{"product_id": "original"}] * 2)
        for budget in [-1, 2.123, float("nan"), float("inf"), True]:
            with self.assertRaises(ValueError):
                self.basket(budget)
        for qty in [0, -1, 1.9, True]:
            with self.assertRaises(ValueError):
                optimize_cart(
                    [dict(product_id="original", quantity=qty)], 20, self.cat, self.skin
                )

    def test_no_eligible_alternative(self):
        self.cat.loc[1:, "out_of_stock"] = True
        r = self.basket(100)
        self.assertEqual(r["status"], "no_eligible_swap_within_budget")
        self.assertTrue(r["notes"])
        self.assertEqual(r["original_cart"], r["proposed_cart"])

    def test_dynamic_program_matches_exhaustive_search(self):
        rng = Random(42)
        for _ in range(50):
            slots = []
            for i in range(4):
                slots.append(
                    [
                        dict(
                            price_usd=rng.randint(1, 30),
                            quantity=i + 1,
                            replaced_from=i if j else None,
                            similarity=rng.randint(1, 5) / 10 if j else 0,
                            skin_type_rating=rng.randint(1, 5) if j else None,
                        )
                        for j in range(4)
                    ]
                )
            minimum = sum(min(map(_cost, slot)) for slot in slots)
            limit = minimum + rng.randrange(10000)

            def rank(items):
                return (
                    sum(it["replaced_from"] is not None for it in items),
                    sum(round(it["similarity"] * 10000) for it in items),
                    sum(it["skin_type_rating"] or 0 for it in items),
                    -sum(map(_cost, items)),
                )

            oracle = max(
                rank(items)
                for items in product(*slots)
                if sum(map(_cost, items)) <= limit
            )
            self.assertEqual(rank(_best_basket(slots, limit)), oracle)


class LocalNLPCheck(unittest.TestCase):
    def test_catalog_matches_direct_inference(self):
        from src.models.train_nlp import MODEL, ROOT
        from src.recommender.similarity import flag_with_v6, load_catalog

        reviews = ROOT / "data/interim/reviews_clean.parquet"
        formulas = ROOT / "data/interim/ingredient_features.csv"
        labels = ROOT / "data/labeled/products_labeled_v4.csv"
        if not all(p.exists() for p in (MODEL, reviews, formulas, labels)):
            self.skipTest("Requires the private historical data and trained v6 model")
        catalog, skin = load_catalog()
        sample = catalog.sort_values("review_count").drop_duplicates(
            "functional_category"
        )
        sample = sample.merge(
            pd.read_csv(formulas, usecols=["product_id", "ingredients_raw"]),
            on="product_id",
            validate="1:1",
        )
        self.assertEqual(len(sample), catalog.functional_category.nunique())
        texts = pd.read_parquet(
            reviews,
            columns=["product_id", "review_text", "skin_type"],
            filters=[
                ("product_id", "in", sample.product_id.tolist()),
                ("flag_invalid_rating", "=", False),
            ],
        )
        for row in sample.itertuples():
            with self.subTest(category=row.functional_category):
                part = texts[texts.product_id.eq(row.product_id)]
                direct = flag_with_v6(
                    row.product_id,
                    row.price_usd,
                    row.functional_category,
                    row.ingredients_raw,
                    part,
                    row.size,
                )
                self.assertEqual(direct["hype_flag"], row.v6_flag)
                self.assertEqual(direct["positive_texts"], row.positive_texts)
                self.assertEqual(direct["negative_texts"], row.negative_texts)
        self.assertTrue(
            (
                skin[["positive_texts", "negative_texts"]].sum(axis=1)
                <= skin.review_count
            ).all()
        )
