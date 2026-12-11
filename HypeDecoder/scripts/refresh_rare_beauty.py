"""Refresh Rare Beauty ingredient lists and flag historical-review applicability."""
import argparse
import ast
import csv
import difflib
import hashlib
import html
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from product_scope import keep_product
from audit_formulas import norm, tokens
from scrape_brands import parse_product

ROOT = Path(__file__).resolve().parents[1]
BRAND = "Rare Beauty by Selena Gomez"


def clean_name(name):
    return norm(re.sub(r"^rare beauty\s+", "", name, flags=re.I))


def save_jsonl(path, rows):
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(json.dumps(r, ensure_ascii=True) + "\n" for r in rows))
    temporary.replace(path)


def load_official(data):
    """Choose latest capture and reparse saved HTML with shade-preserving extraction."""
    records = {}
    for folder in ("brands-test", "official-brands"):
        path = data / folder / "records.json"
        if not path.exists():
            continue
        for key, source in json.loads(path.read_text()).items():
            if norm(source.get("brand", "")) != "rare beauty":
                continue
            previous = records.get(key)
            if previous and previous["observed_at"] >= source["observed_at"]:
                continue
            record = dict(source)
            url = source["source_url"]
            canonical_url = url.split("?", 1)[0]
            for candidate_url in dict.fromkeys([url, canonical_url]):
                digest = hashlib.sha256(candidate_url.encode()).hexdigest()[:18]
                snapshot = path.parent / "html" / (digest + ".html")
                if snapshot.exists():
                    parsed = parse_product(snapshot.read_text(), url, "Rare Beauty")
                    if clean_name(parsed["name"]) == clean_name(source["name"]):
                        record["ingredient_sections"] = parsed["ingredient_sections"]
                        record["ingredient_snapshot"] = str(snapshot)
                    break
            records[key] = record
    return records


def historical_formula(value):
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        parsed = [value]
    if not isinstance(parsed, list) or len(parsed) != 1:
        return None
    return html.unescape(str(parsed[0])).strip() or None


def select_formula(product, current):
    sections = current.get("ingredient_sections", [])
    def shade_label(label):
        text = re.sub(r"\([^)]*\)", "", label or "")
        text = re.sub(r"^SHADE\s*:\s*", "", text, flags=re.I)
        # Explicit typo present in the manufacturer's powder ingredient label.
        text = re.sub(r"\bMEIDUM\b", "MEDIUM", text, flags=re.I)
        return norm(text)
    if product["variation_type"].casefold() == "color":
        shade = norm(product["variation_value"])
        candidates = [
            section["text"] for section in sections
            if shade and (
                shade in [shade_label(label) for label in re.split(
                    r"[,;/]", section.get("scope_label") or "")]
                or shade_label(section.get("scope_label")) == "all shades"
            )
        ]
    else:
        candidates = [section["text"] for section in sections]
    unique = list(dict.fromkeys(candidates))
    if len(unique) != 1:
        return None
    formula = re.sub(r"^Full (?:ingredients|list)\s*:\s*", "", unique[0], flags=re.I).strip()
    if len(tokens(formula)) < 5 or re.search(r"shipping|customer reviews|subscribe", formula, re.I):
        return None
    return formula

def update_database(database, rows):
    if not database.exists():
        return 0
    with sqlite3.connect(database) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS rare_formula_status(
            product_id TEXT PRIMARY KEY, status TEXT NOT NULL,
            use_reviews_for_current_formula INTEGER,
            ingredient_source_url TEXT, checked_at TEXT)""")
        db.executemany("""INSERT OR REPLACE INTO rare_formula_status VALUES(?,?,?,?,?)""", [
            (row["product_id"], row["formula_status"],
             row["use_historical_reviews_for_current_formula"],
             row.get("ingredient_source_url"), row.get("ingredient_checked_at"))
            for row in rows
        ])
        db.executescript("""
            DROP VIEW IF EXISTS rare_reviews_with_formula_status;
            CREATE VIEW rare_reviews_with_formula_status AS
            SELECT r.*, f.status AS formula_status,
                   f.use_reviews_for_current_formula,
                   f.ingredient_source_url, f.checked_at AS ingredient_checked_at
            FROM reviews r JOIN rare_formula_status f USING(product_id);
        """)
        return db.execute("SELECT count(*) FROM rare_reviews_with_formula_status").fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Refresh Rare Beauty pages in Chrome first")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--delay", type=float, default=5)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--products", type=Path, default=ROOT.parent / "product_info.csv")
    parser.add_argument("--mappings", type=Path,
                        help="Optional JSON mapping Sephora product IDs to verified official product keys")
    args = parser.parse_args()
    with args.products.open(encoding="utf-8-sig", newline="") as stream:
        all_products = [r for r in csv.DictReader(stream) if keep_product(r)]
    products = [p for p in all_products if p["brand_name"] == BRAND]
    official = load_official(args.data)
    index = defaultdict(list)
    for key, current in official.items():
        index[clean_name(current["name"])].append(key)
    mappings_path = args.mappings or args.data / "processed/rare-beauty/product-mappings.json"
    mappings = json.loads(mappings_path.read_text()) if mappings_path.exists() else {}
    output = args.data / "processed/rare-beauty"
    output.mkdir(parents=True, exist_ok=True)
    target_urls = []
    target_rows = []
    for product in products:
        keys = index.get(clean_name(product["product_name"]), [])
        if product["product_id"] in mappings:
            keys = [mappings[product["product_id"]]]
        if len(keys) == 1 and keys[0] in official:
            url = official[keys[0]]["source_url"].split("?", 1)[0]
            target_urls.append(url)
            target_rows.append({
                "product_id": product["product_id"], "kaggle_name": product["product_name"],
                "official_key": keys[0], "url": url,
            })
    urls_file = output / "target-urls.json"
    urls_file.write_text(json.dumps(sorted(set(target_urls)), indent=2))
    save_jsonl(output / "target-products.jsonl", target_rows)
    print(f"Kaggle Rare Beauty: {len(products)} products; "
          f"mapped targets: {len(target_rows)}. Store-wide discovery disabled.", flush=True)
    if args.fetch and target_urls:
        subprocess.run([
            sys.executable, str(ROOT / "scripts/scrape_brands.py"),
            "--brand", "rare", "--urls-file", str(urls_file), "--refresh", "--fast",
            "--delay", str(args.delay), "--limit", str(args.limit),
            "--output", str(args.data / "official-brands"),
            "--profile", str(ROOT / ".chrome-brands-profile"),
        ], check=True)
        official = load_official(args.data)
        index = defaultdict(list)
        for key, current in official.items():
            index[clean_name(current["name"])].append(key)
    elif args.fetch:
        print("No verified target mappings. Check matching-candidates.jsonl.", flush=True)
    rows, updates, candidates = [], [], []
    run_at = datetime.now(timezone.utc).isoformat()
    for product in products:
        original = historical_formula(product["ingredients"])
        row = {
            **product, "ingredients_historical_cell": product["ingredients"],
            "ingredients_active_raw": original,
            "ingredient_source": "kaggle_historical",
            "formula_status": "unverified",
            "use_historical_reviews_for_current_formula": None,
            "reviews_formula_note": "Current formula has not been verified.",
        }
        if re.search(r"\bbrush\b|blotting paper|powder puff|touch-up kit", product["product_name"], re.I):
            row.update(
                formula_status="not_applicable_cosmetic_formula",
                reviews_formula_note="Tool, paper, puff or accessory kit; no cosmetic formula comparison.",
            )
            rows.append(row)
            continue
        keys = index.get(clean_name(product["product_name"]), [])
        if product["product_id"] in mappings:
            mapped = mappings[product["product_id"]]
            if mapped not in official:
                raise ValueError(f"Official key not found for {product['product_id']}: {mapped}")
            keys = [mapped]
        if len(keys) != 1:
            suggestions = difflib.get_close_matches(
                clean_name(product["product_name"]), list(index), n=3, cutoff=0.5)
            candidates.append({
                "product_id": product["product_id"], "name": product["product_name"],
                "suggested_official_keys": [key for name in suggestions for key in index[name]],
                "reason": "Verify the product/version before adding a mapping.",
            })
            rows.append(row)
            continue
        current = official[keys[0]]
        fresh_formula = select_formula(product, current)
        row.update(official_product_key=keys[0], ingredient_source_url=current["source_url"],
                   ingredient_checked_at=current["observed_at"])
        if not fresh_formula:
            row["formula_status"] = "variant_or_extraction_needs_review"
            rows.append(row)
            continue
        row["ingredients_current_raw"] = fresh_formula
        if not original:
            row["formula_status"] = "historical_formula_unavailable"
        elif tokens(original) == tokens(fresh_formula):
            row.update(
                formula_status="same_declared_list",
                use_historical_reviews_for_current_formula=True,
                reviews_formula_note="Declared ingredient sequence matches. Concentrations were not verified.",
            )
        else:
            row.update(
                formula_status="declared_list_differs",
                ingredients_active_raw=fresh_formula,
                ingredients=json.dumps([fresh_formula], ensure_ascii=True),
                ingredient_source="official",
                use_historical_reviews_for_current_formula=False,
                reviews_formula_note=(
                    "Exclude historical reviews from current-formula training until formula version "
                    "and change date are checked. They remain valid as historical reviews."
                ),
            )
            updates.append({
                "product_id": product["product_id"], "name": product["product_name"],
                "variant": product["variation_value"],
                "old": original, "new": fresh_formula,
                "source_url": current["source_url"], "observed_at": current["observed_at"],
                "status": "declared_list_differs",
                "reformulation_confirmed": False,
            })
        rows.append(row)
    assert len(rows) == len({row["product_id"] for row in rows}) == len(products)
    save_jsonl(output / "products-updated.jsonl", rows)
    save_jsonl(output / "ingredient-updates.jsonl", updates)
    save_jsonl(output / "matching-candidates.jsonl", candidates)
    # Unique dated history is kept across repeated runs.
    history_file = output / "ingredient-history.json"
    history = json.loads(history_file.read_text()) if history_file.exists() else []
    history_keys = {(r["product_id"], r["observed_at"], r["new"]) for r in history}
    history.extend(r for r in updates if (r["product_id"], r["observed_at"], r["new"]) not in history_keys)
    temporary = history_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(history, ensure_ascii=True, indent=2))
    temporary.replace(history_file)
    review_file = output / "manual-resolution-notes.json"
    notes = json.loads(review_file.read_text()) if review_file.exists() else {}
    for row in rows:
        if row["product_id"] in notes:
            row["resolution_note"] = notes[row["product_id"]]
    save_jsonl(output / "products-updated.jsonl", rows)
    save_jsonl(output / "remaining-review.jsonl", [
        row for row in rows if row["formula_status"] in
        {"unverified", "variant_or_extraction_needs_review", "historical_formula_unavailable"}
    ])
    count = update_database(args.data / "interim/kaggle/reviews.sqlite", rows)
    summary = {
        "run_at": run_at, "kaggle_total_brands": len({p["brand_id"] for p in all_products}),
        "rare_products": len(products), "official_rare_captures": len(official),
        "targeted_product_pages": len(set(target_urls)),
        "statuses": dict(Counter(r["formula_status"] for r in rows)),
        "ingredient_updates": len(updates), "reviews_with_formula_status": count,
        "note": "Differences in declarations require verification. Unknown status is not unchanged. "
                "No reformulation date or concentration change can be inferred from two ingredient lists.",
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
