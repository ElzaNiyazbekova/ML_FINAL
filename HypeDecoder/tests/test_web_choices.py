import unittest
from src.recommender.web import recommend


class WebChoices(unittest.TestCase):
    def test_constraints_and_order(self):
        def item(key, **kw):
            return dict(dict(id=key, group=key, name=key, brand="Brand", category="eye_treatments",
                             available=True, tokens=["water", "oil"], price=15, ml=20,
                             worth=.75, positive=.6, reviews=20), **kw)
        src = item("original", tokens=["water", "glycerin"])
        items = [src, item("variant", group="original"), item("sold", available=False),
                 item("other", category="toners"), item("flagged", worth=.49),
                 item("eye patches"), item("duplicate", tokens=src["tokens"]),
                 item("expensive", price=60), item("sparse", ratings={"dry": [5, 9]}),
                 item("rated", ratings={"dry": [4, 10]}, price=20)]
        result = recommend(src, items, 50, "dry")
        self.assertEqual([r["id"] for r in result], ["rated", "sparse"])
        self.assertAlmostEqual(result[0]["overlap"], 1/3)
        self.assertIsNone(result[1]["rating"])

        extra = item("unrated", tokens=["water", "glycerin", "oil"],
                     worth=None, positive=None, reviews=None)
        weak = dict(extra, id="weak", tokens=["water", "salt"])
        result = recommend(src, [extra, weak, item("a"), item("b"), item("c"), item("d")], 50, "dry")
        self.assertEqual([r["id"] for r in result], ["a", "b", "c", "unrated"])
        self.assertIsNone(result[-1]["worth"])
        self.assertEqual(recommend(src, [weak], 50, "dry"), [])
        self.assertEqual(recommend(src, [extra], 50, "dry")[0]["id"], "unrated")
