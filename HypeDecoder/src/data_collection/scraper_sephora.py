"""Read-only B5 pilot. Validate a dated local Sephora CSV pair, print counts only."""
import argparse
import csv
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

DATA = Path(__file__).resolve().parents[2] / "data"
PRODUCT = """product_id listing_sku ingredient_sku source_url observed_on
             ingredients_raw tertiary_category price_usd loves_count loves_source_url"""
REVIEW = "product_id sku review_id rating submission_time"


def read_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        names = reader.fieldnames or []
        if len(set(names)) != len(names) or not set(fields.split()) <= set(names):
            raise ValueError(f"{path.name}: missing required or duplicate columns")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path.name}: malformed row near line {reader.line_num}")
            yield {k: v.strip() for k, v in row.items()}


def valid_day(value, cutoff):
    try:
        return date.fromisoformat(value) <= cutoff
    except ValueError:
        return False


def product_page(url, pid):
    page = urlsplit(url)
    return (page.scheme == "https" and page.netloc == "www.sephora.com"
            and page.path.startswith("/product/") and page.path.rstrip("/").endswith(pid))


def audit(products, reviews, historical_ids, categories, day):
    ids = [p["product_id"].upper() for p in products]
    keys = set(zip(ids, (p["listing_sku"] for p in products)))
    if not products or any(not re.fullmatch(r"P[0-9]+", pid) for pid in ids):
        raise ValueError("Expected a nonempty pilot with Sephora product IDs")
    if len(keys) != len(products):
        raise ValueError("Duplicate product and listing SKU pair")

    linked = Counter()
    review_ids = Counter(r["review_id"] for r in reviews)
    for r in reviews:
        key = (r["product_id"].upper(), r["sku"])
        if (key in keys and r["sku"] and r["review_id"] and review_ids[r["review_id"]] == 1
                and r["rating"] in {"1", "2", "3", "4", "5"}
                and valid_day(r["submission_time"], day)):
            linked[key] += 1

    counts = Counter()
    for pid, p in zip(ids, products):
        sku = p["listing_sku"]
        url_skus = parse_qs(urlsplit(p["source_url"]).query).get("skuId")
        raw = p["ingredients_raw"]
        n = linked[pid, sku]
        checks = {
            "dated_product_page": p["observed_on"] == day.isoformat()
                                  and product_page(p["source_url"], pid),
            "sku_match": bool(re.fullmatch(r"[0-9]+", sku)) and sku == p["ingredient_sku"]
                         and url_skus == [sku],
            "ingredient_list": len(raw) > 20 and "," in raw,
            "category": p["tertiary_category"] in categories,
            "usd_price": bool(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", p["price_usd"]))
                         and Decimal(p["price_usd"]) > 0,
            "sourced_loves": bool(re.fullmatch(r"[0-9]+", p["loves_count"]))
                             and product_page(p["loves_source_url"], pid),
            "linked_reviews": n > 0,
        }
        counts.update({k: int(v) for k, v in checks.items()})
        counts["same_sku_list"] += int(checks["sku_match"] and checks["ingredient_list"])
        counts["all_fields"] += int(all(checks.values()))
        counts["all_fields_and_ten_reviews"] += int(all(checks.values()) and n >= 10)
    return dict(product_rows=len(ids), unique_products=len(set(ids)),
                historical_ids=len(set(ids) & historical_ids), review_rows=len(reviews),
                accepted_reviews=sum(linked.values()), **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", type=date.fromisoformat, help="UTC pilot date YYYY-MM-DD")
    day = parser.parse_args().day
    if day > datetime.now(timezone.utc).date():
        parser.error("Pilot date cannot be in the future")
    path = DATA / "raw" / f"pilot_products_{day}.csv"
    review_path = DATA / "raw" / f"pilot_reviews_{day}.csv"
    historical = DATA / "processed" / "product_info.csv"
    try:
        history = list(read_rows(historical, "product_id tertiary_category"))
        ids = {r["product_id"].upper() for r in history}
        categories = {r["tertiary_category"] for r in history} - {""}
        if not ids or "" in ids or len(ids) != len(history):
            raise ValueError("Historical IDs must be present and unique")
        products = list(read_rows(path, PRODUCT))
        reviews = list(read_rows(review_path, REVIEW)) if review_path.exists() else []
        result = audit(products, reviews, ids, categories, day)
    except (ValueError, csv.Error, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps({"pilot_date": str(day), "review_file": review_path.exists(),
                      **result}, indent=2))


if __name__ == "__main__":
    main()
