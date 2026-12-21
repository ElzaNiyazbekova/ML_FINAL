"""Day 7 C8. Compare candidates and replay the historical baseline."""
from bisect import bisect_left
import json
from pathlib import Path

from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
import pandas as pd

from .hype_gap import BANDS, gap, percentile, rank_products
from .weak_labels import CLASSES, read_catalog

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
INTERIM = DATA / "interim"
REFERENCE = INTERIM / "rank_reference.json"
FIGURE = ROOT / "reports/figures/label_sensitivity.png"
METRICS = {"loves_count": "popularity_percentile", "product_score": "score_percentile"}
LABELS = ["All moisturizers", "Under $30", "$30 to under $60", "$60 and above"]


def classify(value, threshold):
    return CLASSES[0] if value <= -threshold else CLASSES[2] if value >= threshold else CLASSES[1]


def points(group, metric, rank):
    # Each point stores a distinct value, average percentile and its frequency.
    return [[float(x), float(g[rank].iloc[0]), len(g)]
            for x, g in group.groupby(metric, sort=True)]


def reference(base):
    groups = {}
    for band, g in base.groupby("price_band", observed=True):
        groups[band] = {"size": len(g), **{
            key: points(g, key, rank) for key, rank in METRICS.items()}}
    return {
        "status": "pending",
        "category": "Moisturizers", "rubric": "v1.1",
        "price_usd": {"boundaries": [30, 60], "bands": BANDS,
                      "rule": "positive prices; equality enters upper band"},
        "minimum_valid_reviews": 10, "minimum_group_size": 20,
        "eligibility": "both scores, valid price and loves; both metrics must vary",
        "weights": [0.70, 0.30], "weight_order": ["ingredient_score", "review_score"],
        "review_score": "25 * (mean_rating - 1)",
        "threshold": 20, "gap": "popularity percentile minus score percentile, unrounded",
        "classes": list(CLASSES), "threshold_rule": "inclusive outer classes",
        "rank": "ascending from 1; average ties; 100*(rank-1)/(size-1)",
        "point_order": ["value", "percentile", "frequency"],
        "lookup": "fixed groups; exact point keeps tied percentile; linear between adjacent points; strictly below min maps to 0, above max to 100; missing evidence or group stays unscored",
        "groups": groups,
    }


def lookup(table, value):
    i = bisect_left(table, value, key=lambda p: p[0])
    if i == len(table):
        return 100.0
    x, y, _ = table[i]
    if x == value:
        return y
    if i == 0:
        return 0.0
    left, low, _ = table[i - 1]
    return low + (y - low) * ((value - left) / (x - left))


def verify(ref, base, historical, labeled):
    ids = set(base.index)
    assert ids == {p for p, r in historical.items() if r["rank_status"] == "ranked"}
    assert ids == {p for p, r in labeled.items() if r["verdict"]}
    for group in ref["groups"].values():
        for metric in METRICS:
            table = group[metric]
            assert sum(p[2] for p in table) == group["size"]
            assert lookup(table, table[0][0] - 1) == 0
            assert lookup(table, table[-1][0] + 1) == 100
            a, b = table[:2]
            assert abs(lookup(table, (a[0]+b[0])/2) - (a[1]+b[1])/2) < 1e-9
    mismatch = dict.fromkeys(["product_score", *METRICS.values(), "hype_gap", "verdict"], 0)
    for pid, r in base.iterrows():
        lo, hi = ref["price_usd"]["boundaries"]
        band = ref["price_usd"]["bands"][int(r.price_usd >= lo) + int(r.price_usd >= hi)]
        group = ref["groups"][band]
        assert group["size"] == r.group_size and band == historical[pid]["price_band"]
        wi, wr = ref["weights"]
        score = wi * r.ingredient_score + wr * r.review_score
        pop = lookup(group["loves_count"], r.loves_count)
        quality = lookup(group["product_score"], score)
        delta = gap(pop, quality)
        for key, value in zip(mismatch, [score, pop, quality, delta]):
            mismatch[key] += int(value != float(historical[pid][key]))
        mismatch["verdict"] += int(classify(delta, ref["threshold"]) != labeled[pid]["verdict"])
    print("Replay", len(ids), mismatch)
    assert not any(mismatch.values())


def compare(base, labeled, verbose=True):
    original = pd.Series([labeled[p]["verdict"] for p in base.index], index=base.index)
    near = (base.hype_gap.abs() - 20).abs() <= 1
    sides = [near & base.hype_gap.lt(0), near & base.hype_gap.gt(0)]
    if verbose:
        print("Near -20, +20", [int(side.sum()) for side in sides])
    results = []
    for w in (60, 70, 80):
        score = (w / 100) * base.ingredient_score + ((100 - w) / 100) * base.review_score
        ranks = score.groupby(base.price_band, observed=True).transform(percentile)
        moved = ranks.ne(base.score_percentile)
        if verbose:
            print("Ingredient weight", w, "rank changes", int(moved.sum()),
              {b: int(moved[base.price_band.eq(b)].sum()) for b in BANDS})
        delta = gap(base.popularity_percentile, ranks)
        for t in (15, 20, 25):
            labels = delta.map(lambda x: classify(x, t))
            changed = labels != original
            if (w, t) == (70, 20):
                assert not changed.any()
            row = []
            for band in [None, *BANDS]:
                mask = labels.notna() if band is None else base.price_band.eq(band)
                counts = labels[mask].value_counts().reindex(CLASSES, fill_value=0)
                row.append([*map(int, counts), int(changed[mask].sum()), 100*changed[mask].mean()])
            n = int(changed[near].sum())
            if verbose:
                print(w, t, " | ".join("%d/%d/%d %d %.2f%%" % tuple(v) for v in row), "near", n, [int(changed[m].sum()) for m in sides])
            results.append((w, t, row, n))
    return results


def coverage(products):
    for reviews, minimum in [(5, 20), (10, 20), (20, 20), (10, 10), (10, 30), (10, 50)]:
        d = products.loc[products.ingredient_score.notna() & products.review_count.ge(reviews)
                         & products.mean_rating.between(1, 5)].copy()
        d["review_score"] = 25 * (d.mean_rating - 1)
        # C6 enforces 20; count independently so smaller minimums are testable.
        d["score"] = .70*d.ingredient_score + .30*d.review_score
        d["band"] = pd.cut(d.price_usd, [0, 30, 60, float("inf")], labels=BANDS, right=False)
        assert d.price_usd.gt(0).all() and d.loves_count.ge(0).all()
        counts = [0] * 3
        for (_, band), g in d.groupby(["tertiary_category", "band"], observed=True):
            if len(g) >= minimum and min(g.score.nunique(), g.loves_count.nunique()) > 1:
                counts[BANDS.index(band)] += len(g)
        print("Coverage", reviews, minimum, counts, sum(counts))


def plot(results, sizes, destination=FIGURE, version="v1.1"):
    """Use a common scale across bands and label each cell with its measured share."""
    ink = "#342C49"
    palette = LinearSegmentedColormap.from_list(
        "mint_lavender", ["#D2F1D9", "#EDEAF9", "#CBB8F3", "#AA8DDE"]
    )
    fig = Figure(figsize=(11, 7.4), facecolor="white")
    axes = fig.subplots(2, 2)
    fig.subplots_adjust(left=.095, right=.97, top=.78, bottom=.14, wspace=.24, hspace=.55)
    fig.text(.03, .924, "How often do moisturizer verdicts change?", color=ink,
             fontsize=21, weight="bold")
    fig.text(.03, .874, f"Rubric {version}   ·   Share of verdicts that differ from the 70/30, ±20 baseline",
             fontsize=12, color="#504663")
    fig.text(.03, .835, "Rows show ingredient and review weights. Columns show Hype Gap thresholds in percentile points.",
             fontsize=10, color="#504663")
    maximum = max(1, max(cell[4] for _, _, row, _ in results for cell in row))
    for j, ax in enumerate(axes.flat):
        values = [row[j][4] for _, _, row, _ in results]
        ax.imshow([values[k:k+3] for k in (0, 3, 6)], aspect="auto",
                  cmap=palette, vmin=0, vmax=maximum, interpolation="nearest")
        ax.set_title(f"{LABELS[j]}    (n = {sizes[j]})", parse_math=False, color=ink,
                     loc="left", fontsize=13, weight="bold", pad=9)
        ax.set_xticks(range(3), ["±15", "±20", "±25"])
        ax.set_yticks(range(3), ["60/40", "70/30", "80/20"])
        ax.tick_params(length=0, pad=7, labelsize=11, colors=ink)
        for boundary in (.5, 1.5):
            ax.axhline(boundary, color="white", lw=3)
            ax.axvline(boundary, color="white", lw=3)
        for k, value in enumerate(values):
            ax.text(k % 3, k // 3, f"{value:.1f}%", ha="center", va="center",
                    color=ink, fontsize=13, weight="semibold")
        ax.spines[:].set_visible(False)
    fig.text(.03, .035, "Green marks no change. Deeper lavender marks more changes. Each product needs 10 reviews and a group of at least 20.",
             color="#504663", fontsize=10)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=160)


def replay(verbose=True):
    """Check the supplied reference without ever rewriting the frozen file."""
    products = pd.read_csv(INTERIM / "products_scored.csv", dtype={"product_id": "string"},
                           float_precision="round_trip")
    historical = read_catalog(INTERIM / "products_ranked.csv")
    labeled = read_catalog(DATA / "labeled/products_labeled.csv")
    if not products.rubric_version.fillna("").eq("v1.1").all() or any(
        row["rubric_version"] != "v1.1" for row in labeled.values()
    ):
        raise ValueError("C8 expects v1.1 component scores and labels")
    ranked, _ = rank_products(products)
    base = ranked.loc[ranked.rank_status.eq("ranked")].set_index("product_id")
    ref = json.loads(REFERENCE.read_text(encoding="utf8"))
    if ref.get("status") != "frozen" or ref.get("version") != "v1.1":
        raise ValueError("Expected the frozen v1.1 rank reference")
    for key, expected in reference(base).items():
        if key != "status" and ref[key] != expected:
            raise ValueError(f"Frozen reference differs from current data or rules in {key}")
    verify(ref, base, historical, labeled)
    results = compare(base, labeled, verbose)
    coverage(products)
    plot(results, [len(base), *(ref["groups"][b]["size"] for b in BANDS)])
    return base, labeled, results


def main():
    base, labeled, _ = replay()
    # Choose an example near +30 with all three ingredient groups represented.
    candidates = base[base.ingredient_score.eq(100)]
    example = labeled[(candidates.hype_gap - 30).abs().idxmin()]
    print("Example evidence", [example[g + "_matches"] for g in
                               ("humectant", "emollient", "occlusive")])
    print("Peer ranks", [1 + float(example[k]) * (int(example["group_size"]) - 1) / 100
                         for k in METRICS.values()])
    print("Historical example", {k: example[k] for k in (
        "brand_name", "product_name", "price_usd", "review_count", "mean_rating",
        "humectant_points", "emollient_points", "occlusive_points", "ingredient_score",
        "review_score", "product_score", "loves_count", "group_size", "popularity_percentile",
        "score_percentile", "hype_gap", "verdict")})


if __name__ == "__main__":
    main()
