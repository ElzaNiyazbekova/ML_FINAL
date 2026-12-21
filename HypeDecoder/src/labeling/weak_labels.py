"""C7 weak labels measure relative popularity versus score, not absolute quality."""
import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path

CLASSES = ("Worth it", "Mixed", "Overhyped")
BANDS = ("under_30", "30_to_under_60", "60_plus")


def verdict(gap):
    if gap <= -20:
        return "Worth it"
    if gap >= 20:
        return "Overhyped"
    return "Mixed"


def label(row):
    reasons = [row["ingredient_exclusion"], row["review_exclusion"]]
    if not row["review_score"] and not reasons[1]:
        reasons[1] = "missing_review_score"
    if not row["ingredient_score"] and not reasons[0]:
        reasons[0] = "missing_ingredient_score"
    if row["rank_status"] != "ranked" and not any(reasons):
        reasons.append(row["rank_status"] or "missing_rank")
    if not row["hype_gap"] and not any(reasons):
        reasons.append("missing_gap")
    if any(reasons):
        return "", "insufficient_data", " + ".join(dict.fromkeys(filter(None, reasons)))
    return verdict(Decimal(row["hype_gap"])), "eligible", ""


def read_catalog(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    index = {r["product_id"]: r for r in rows}
    if "" in index or len(index) != len(rows):
        raise ValueError(f"Missing or duplicate product ID in {path.name}")
    return index


def build(scored, ranked):
    if scored.keys() != ranked.keys():
        raise ValueError("C5 and C6 product IDs differ")
    for pid, row in scored.items():
        rank = ranked[pid]
        for key in row.keys() & rank.keys():
            if row[key] != rank[key]:
                if key in ("product_id", "tertiary_category") or not row[key] or not rank[key]:
                    raise ValueError(f"Inconsistent {key}")
                if abs(Decimal(row[key]) - Decimal(rank[key])) > Decimal("1e-10"):
                    raise ValueError(f"Inconsistent {key}")
        merged = rank | row
        merged["verdict"], merged["label_status"], merged["exclusion_reason"] = label(merged)
        yield merged


def report(rows):
    eligible = [r for r in rows if r["verdict"]]
    excluded = Counter(r["exclusion_reason"] for r in rows if not r["verdict"])
    for band in ("overall", *BANDS):
        counts = Counter(r["verdict"] for r in eligible
                         if band == "overall" or r["price_band"] == band)
        print(band, {c: counts[c] for c in CLASSES})
        if any(not counts[c] for c in CLASSES):
            print("Empty class; keep thresholds unchanged and review before proceeding.")
    print("Excluded", dict(excluded))
    print("Total", len(eligible), "+", sum(excluded.values()), "=", len(rows))
    for threshold in (-20, 20):
        print("Nearest", threshold)
        def distance(r):
            return abs(Decimal(r["hype_gap"]) - threshold), r["product_id"]
        for r in sorted(eligible, key=distance)[:5]:
            print(r["product_id"], r["brand_name"], r["product_name"], r["price_band"],
                  r["group_size"], r["hype_gap"], r["verdict"])


def save_labels():
    data = Path(__file__).resolve().parents[2] / "data"
    scored = read_catalog(data / "interim/products_scored.csv")
    ranked = read_catalog(data / "interim/products_ranked.csv")
    rows = list(build(scored, ranked))
    output = data / "labeled/products_labeled.csv"
    output.parent.mkdir(exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    report(save_labels())
