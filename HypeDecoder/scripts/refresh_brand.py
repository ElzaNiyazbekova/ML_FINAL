"""Refresh existing Kaggle products by brand number, using known official URLs or Sephora IDs."""
import argparse
import csv
import hashlib
import json
import re
import sys
import sqlite3
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from product_scope import keep_product
from audit_formulas import norm, tokens
from refresh_rare_beauty import historical_formula, select_formula
from scrape_brands import parse_product
from scrape_sephora import DETAIL_JS

ROOT = Path(__file__).resolve().parents[1]


def brand_key(value):
    return {"rare beauty by selena gomez": "rare beauty"}.get(norm(value), norm(value))


def name_key(name, brand):
    value = norm(name)
    prefix = brand_key(brand) + " "
    return value[len(prefix):] if value.startswith(prefix) else value


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=True, indent=2) + "\n")
    temporary.replace(path)


def save_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            })
    temporary.replace(path)


def save_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=True) + "\n" for row in rows))
    temporary.replace(path)


def cached_official():
    latest = {}
    for folder in ("brands-test", "official-brands"):
        path = ROOT / "data" / folder / "records.json"
        if not path.exists():
            continue
        for key, record in json.loads(path.read_text()).items():
            if key not in latest or record.get("observed_at", "") > latest[key].get("observed_at", ""):
                latest[key] = record
    # Existing manually resolved Rare Beauty product name mappings.
    mapping_path = ROOT / "data/processed/rare-beauty/product-mappings.json"
    mapping = json.loads(mapping_path.read_text()) if mapping_path.exists() else {}
    index = defaultdict(list)
    for record in latest.values():
        index[(brand_key(record["brand"]), name_key(record["name"], record["brand"]))].append(record)
    return latest, mapping, index


def expected_title(product, title):
    return name_key(product["product_name"], product["brand_name"]) == name_key(title, product["brand_name"])


def sephora_formula(html):
    """Keep INCI declaration lines and exclude highlighted-ingredient descriptions."""
    panel = BeautifulSoup(html, "html.parser").select_one("#ingredients")
    if panel is None:
        return None, "variant_or_extraction_needs_review"
    lines = [line.strip() for line in panel.get_text("\n", strip=True).splitlines() if line.strip()]
    if any(re.match(r"^(?:active|inactive) ingredients?\s*:", line, re.I) for line in lines):
        return None, "active_inactive_format_needs_review"
    candidates = [
        line for line in lines
        if line.count(",") >= 5 and not line.startswith(("-", "•"))
        and not re.search(r"helps? |please |subject to change|packaging|free of", line, re.I)
    ]
    unique = list(dict.fromkeys(candidates))
    if len(unique) != 1:
        return None, "variant_or_extraction_needs_review"
    return unique[0], None


def official_formula(product, current):
    return select_formula(product, current)


def eligible_for_comparison(product):
    return not re.search(r"\b(?:brush|tweezer|curler|puff)\b|blotting paper",
                         product["product_name"], re.I)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--brand-number", type=int)
    choice.add_argument("--range", nargs=2, type=int, metavar=("FIRST", "LAST"))
    parser.add_argument("--fetch", action="store_true", help="Open target product pages in Chrome")
    parser.add_argument("--delay", type=float, default=5)
    parser.add_argument("--max-age-days", type=float, default=1,
                        help="Reuse recent successful page captures, 0=always revisit")
    parser.add_argument("--limit", type=int, default=0, help="Max new page requests per brand, 0=all")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--profile", type=Path, default=ROOT / ".chrome-brand-refresh-profile")
    parser.add_argument("--targets", type=Path, default=ROOT / "data/processed/brand-refresh/targets.json")
    args = parser.parse_args()
    if args.delay < 1 or args.limit < 0 or args.max_age_days < 0:
        parser.error("delay >=1, limit >=0 and max-age-days >=0 are required")
    dataset = ROOT / "data/processed/products.jsonl"
    with dataset.open(encoding="utf-8") as stream:
        all_products = [r for line in stream if (r := json.loads(line)) and keep_product(r)]
    allowed_ids = {r["product_id"] for r in all_products}
    brands = (ROOT / "scripts/brand_refresh/brand-numbering.txt").read_text().splitlines()
    first, last = args.range if args.range else (args.brand_number, args.brand_number)
    if not 1 <= first <= last <= len(brands):
        parser.error(f"Brand numbers must be in 1..{len(brands)}")
    selected = set(brands[first-1:last])
    output = ROOT / "data/processed/brand-refresh"
    output.mkdir(parents=True, exist_ok=True)
    overrides = json.loads(args.targets.read_text()) if args.targets.exists() else {}
    latest, rare_mappings, index = cached_official()
    plan = []
    for number, brand in enumerate(brands, 1):
        if brand not in selected:
            continue
        for product in all_products:
            if product["brand_name"] != brand:
                continue
            pid = product["product_id"]
            current = None
            candidates = index.get((brand_key(brand), name_key(product["product_name"], brand)), [])
            if pid in rare_mappings and brand_key(brand) == "rare beauty":
                current = latest.get(rare_mappings[pid])
            elif len(candidates) == 1:
                current = candidates[0]
            explicit = overrides.get(pid)
            if explicit and isinstance(explicit, str):
                explicit = {"url": explicit}
            url = (explicit or {}).get("url") or (
                current["source_url"] if current else "https://www.sephora.com/product/" + pid)
            plan.append({
                "brand_number": number, "product": product, "url": url,
                "cached_official": current,
                "mapping_verified": bool(current or (explicit or {}).get("same_product_verified")),
            })
    save_jsonl(output / "target-plan.jsonl", [
        {k: v for k, v in item.items() if k != "cached_official"} for item in plan
    ])
    captures_path = output / "captures.json"
    captures = json.loads(captures_path.read_text()) if captures_path.exists() else {}
    blocked_hosts = set()
    requested = Counter()
    last_navigation = 0.0
    browser = None
    pw = None
    page = None
    if args.fetch and plan:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        try:
            browser = pw.chromium.launch_persistent_context(
                str(args.profile.resolve()), channel="chrome", headless=False, locale="en-US")
            def resources(route):
                if route.request.resource_type in {"image", "media", "font"}:
                    route.abort()
                else:
                    route.continue_()
            browser.route("**/*", resources)
            page = browser.new_page()
            if args.interactive:
                input("Chrome is open. Keep it open. Press Enter to begin: ")
        except BaseException:
            pw.stop()
            raise
    results = []
    if not plan:
        print("No products in the active skincare/makeup scope for this brand.", flush=True)
    try:
        for item in plan:
            product = item["product"]
            pid = product["product_id"]
            source = item["url"]
            host = urlparse(source).hostname
            row = {
                **product, "brand_number": item["brand_number"],
                "ingredients_historical_cell": product.get("ingredients_historical_cell", product["ingredients"]),
                "ingredients_active_raw": historical_formula(product["ingredients"]),
                "formula_status": "unverified",
                "ingredient_source": "kaggle_historical",
                "use_historical_reviews_for_current_formula": None,
            }
            if not eligible_for_comparison(product):
                row["formula_status"] = "not_applicable_cosmetic_formula"
                results.append(row)
                continue
            cached = captures.get(pid)
            fresh_enough = False
            if cached and cached.get("url") == source:
                age = (datetime.now(timezone.utc) -
                       datetime.fromisoformat(cached["observed_at"].replace("Z", "+00:00"))).total_seconds() / 86400
                fresh_enough = 0 <= age < args.max_age_days and not cached.get("error")
            if args.fetch and not fresh_enough:
                if host in blocked_hosts:
                    row["formula_status"] = "source_blocked"
                    results.append(row)
                    continue
                if args.limit and requested[product["brand_name"]] >= args.limit:
                    row["formula_status"] = "request_limit_reached"
                    results.append(row)
                    continue
                row.pop("last_attempt_status", None)
                row.pop("last_attempt_at", None)
                requested[product["brand_name"]] += 1
                time.sleep(max(0, args.delay - (time.monotonic() - last_navigation)))
                last_navigation = time.monotonic()
                print(item["brand_number"], product["brand_name"], pid, product["product_name"], flush=True)
                try:
                    response = page.goto(source, wait_until="domcontentloaded", timeout=45000)
                    if response is None:
                        raise ValueError("No response")
                    if response.status in (403, 429) or re.search(
                        r"access denied|checking device|captcha|just a moment", page.title(), re.I
                    ):
                        blocked_hosts.add(host)
                        raise PermissionError("Source blocked; further requests to this host stopped.")
                    if response.status >= 400:
                        raise ValueError(f"HTTP {response.status}")
                    page.wait_for_selector("h1", timeout=15000)
                    html = page.content()
                    snapshots = output / "html"
                    snapshots.mkdir(exist_ok=True)
                    (snapshots / f"{pid}.html").write_text(html)
                    if host == "www.sephora.com":
                        actual_pid = re.search(r"P\d+", urlparse(page.url).path)
                        if not actual_pid or actual_pid.group() != pid:
                            raise ValueError(f"Different Sephora product after redirect: {page.url}")
                        detail = page.evaluate(DETAIL_JS)
                        if not detail.get("ingredients_raw"):
                            button = page.get_by_role("button", name="Ingredients", exact=True)
                            if button.count() and button.first.get_attribute("aria-expanded") == "false":
                                button.first.click(timeout=4000)
                            detail = page.evaluate(DETAIL_JS)
                        shade = page.locator("body").inner_text()
                        shade = re.search(r"^Color:\s*([^\n]+)", shade, re.M)
                        formula_text, block_reason = sephora_formula(page.content())
                        (snapshots / f"{pid}.html").write_text(page.content())
                        current = {
                            "comparison_block_reason": block_reason,
                            "name": product["product_name"],
                            "ingredient_sections": [{"scope_label": shade.group(1).split(" - ")[0] if shade else None,
                                                     "text": formula_text or ""}],
                            "source_url": page.url, "observed_at": stamp(),
                        }
                    else:
                        expected = urlparse(source)
                        actual = urlparse(page.url)
                        if (expected.hostname, expected.path.rstrip("/")) != (
                            actual.hostname, actual.path.rstrip("/")
                        ):
                            raise ValueError("Official page redirected to a different product/path")
                        current = parse_product(html, page.url, product["brand_name"])
                        ingredient_modal = BeautifulSoup(html, "html.parser").select_one("#IngredientsModal")
                        if ingredient_modal:
                            modal_text = ingredient_modal.get_text(" ", strip=True)
                            if re.search(r"active ingredients?\s*:", modal_text, re.I) and re.search(
                                r"inactive ingredients?\s*:", modal_text, re.I
                            ):
                                current["comparison_block_reason"] = "active_inactive_format_needs_review"
                            elif host == "www.katesomerville.com":
                                # This brand's full-list modal can wrap a single INCI
                                # declaration over several physical HTML text lines.
                                full_text = re.sub(
                                    r"^Full Ingredients? List\s*", "",
                                    re.sub(r"\s+", " ", modal_text).strip(), flags=re.I
                                )
                                if full_text.count(",") >= 5:
                                    current["ingredient_sections"] = [
                                        {"scope_label": None, "text": full_text}
                                    ]
                        if not item["mapping_verified"] and not expected_title(product, current["name"]):
                            raise ValueError("Product title mismatch. Add a verified product mapping first.")
                    cached = {"url": source, "observed_at": stamp(), "record": current}
                except Exception as error:
                    cached = {"url": source, "observed_at": stamp(), "error": str(error), "final_url": page.url}
                captures[pid] = cached
                save_json(captures_path, captures)
            if cached and cached.get("url") == source:
                if cached.get("error"):
                    error = cached["error"]
                    if "product after redirect" in error or "redirected to a different product/path" in error:
                        status = "product_page_redirected"
                    elif host in blocked_hosts or "Source blocked" in error:
                        status = "source_blocked"
                    else:
                        status = "fetch_error"
                    row.update(formula_status=status, fetch_error=error,
                               attempted_source_url=source,
                               redirected_to=cached.get("final_url"))
                    results.append(row)
                    continue
                current = cached["record"]
            else:
                current = item["cached_official"]
            if not current:
                results.append(row)
                continue
            if host == "www.sephora.com":
                snapshot = output / "html" / f"{pid}.html"
                if snapshot.exists():
                    formula_text, block_reason = sephora_formula(snapshot.read_text())
                    current = dict(current)
                    current["comparison_block_reason"] = block_reason
                    current["ingredient_sections"] = [
                        {**section, "text": formula_text or ""}
                        for section in current.get("ingredient_sections", [])
                    ]
            row.update(ingredient_source_url=current["source_url"], ingredient_checked_at=current["observed_at"])
            if current.get("comparison_block_reason"):
                row["formula_status"] = current["comparison_block_reason"]
                row["review_formula_note"] = "Declaration formatting needs review before formula comparison."
                results.append(row)
                continue
            formula = official_formula(product, current)
            if not formula:
                row["formula_status"] = "variant_or_extraction_needs_review"
            else:
                old = historical_formula(product.get("ingredients_historical_cell", product["ingredients"]))
                row["ingredients_current_raw"] = formula
                if not old:
                    row.update(formula_status="historical_formula_unavailable",
                               ingredients_active_raw=formula, ingredients=json.dumps([formula]),
                               ingredient_source="official_page")
                elif tokens(old) == tokens(formula):
                    row.update(formula_status="same_declared_list",
                               use_historical_reviews_for_current_formula=True)
                else:
                    row.update(formula_status="declared_list_differs",
                               ingredients=json.dumps([formula], ensure_ascii=True),
                               ingredients_active_raw=formula, ingredient_source="current_page",
                               use_historical_reviews_for_current_formula=False,
                               review_formula_note="Exclude historical reviews from current-formula analysis "
                               "pending version/date verification; differences do not prove reformulation.")
            results.append(row)
            # Checkpoint the processed cohort without overwriting original Kaggle records.
            if args.fetch:
                save_jsonl(output / "latest-run.partial.jsonl", results)
    finally:
        if browser:
            browser.close()
        if pw:
            pw.stop()
        if results:
            for number in sorted({r["brand_number"] for r in results}):
                subset = [r for r in results if r["brand_number"] == number]
                previous_path = output / f"brand-{number:03d}/products-updated.jsonl"
                previous_rows = {}
                if previous_path.exists():
                    previous_rows = {
                        r["product_id"]: r for r in
                        (json.loads(line) for line in previous_path.open())
                    }
                for row in subset:
                    baseline = next(p for p in all_products if p["product_id"] == row["product_id"])
                    previous = baseline
                    if row["formula_status"] in {
                        "unverified", "fetch_error", "source_blocked", "product_page_redirected",
                        "request_limit_reached", "variant_or_extraction_needs_review",
                        "active_inactive_format_needs_review",
                    } and previous:
                        row["last_attempt_at"] = stamp()
                        row["last_attempt_status"] = row["formula_status"]
                        # Retain the last observed formula on a failed refresh,
                        # while exposing that the latest verification did not succeed.
                        for field in [
                            "ingredients", "ingredients_active_raw", "ingredients_current_raw",
                            "ingredient_source", "ingredient_source_url", "ingredient_checked_at",
                            "use_historical_reviews_for_current_formula", "review_formula_note",
                        ]:
                            if field in previous:
                                row[field] = previous[field]
                        row["previous_formula_status"] = previous.get("formula_status")
                        row["formula_status"] = previous.get("formula_status", row["formula_status"])
                        for field in ["ingredients_historical_cell"]:
                            if field in previous:
                                row[field] = previous[field]
                saved_subset = {r["product_id"]: r for r in previous_rows.values()}
                saved_subset.update({r["product_id"]: r for r in subset})
                subset = list(saved_subset.values())
                save_jsonl(previous_path, subset)
                save_json(output / f"brand-{number:03d}/summary.json", {
                    "brand_number": number, "brand": brands[number-1], "products": len(subset),
                    "statuses": dict(Counter(r["formula_status"] for r in subset)),
                })
            # Combine all saved brand outputs, including earlier runs.
            combined = {}
            for path in sorted(output.glob("brand-*/products-updated.jsonl")):
                for line in path.open():
                    record = json.loads(line)
                    if record["product_id"] in allowed_ids:
                        combined[record["product_id"]] = record
            changed_rows = {r["product_id"]: r for r in results}
            merged = [changed_rows.get(r["product_id"], r) for r in all_products]
            save_jsonl(output / "products-all-brands.jsonl", merged)
            save_jsonl(ROOT / "data/processed/products.jsonl", merged)
            save_csv(ROOT / "data/processed/products.csv", merged)
            database = ROOT / "data/processed/hypedecoder.sqlite"
            if not database.exists():
                database = ROOT / "data/interim/kaggle/reviews.sqlite"
            if database.exists():
                with sqlite3.connect(database) as db:
                    for record in changed_rows.values():
                        current_ingredients = record.get("ingredients_active_raw")
                        if current_ingredients is None:
                            current_ingredients = historical_formula(record["ingredients"])
                        db.execute(
                            "UPDATE products SET ingredients_raw=?, metadata_json=? WHERE product_id=?",
                            (current_ingredients, json.dumps(record, ensure_ascii=True), record["product_id"]),
                        )
                    db.execute("""CREATE TABLE IF NOT EXISTS brand_formula_status(
                        product_id TEXT PRIMARY KEY, formula_status TEXT,
                        use_historical_reviews_for_current_formula INTEGER,
                        ingredient_checked_at TEXT, ingredient_source_url TEXT)""")
                    db.executemany("INSERT OR REPLACE INTO brand_formula_status VALUES(?,?,?,?,?)", [
                        (r["product_id"], r["formula_status"],
                         r.get("use_historical_reviews_for_current_formula"),
                         r.get("ingredient_checked_at"), r.get("ingredient_source_url"))
                        for r in changed_rows.values()
                    ])
                    db.executescript("""
                        DROP VIEW IF EXISTS reviews_with_current_formula_status;
                        CREATE VIEW reviews_with_current_formula_status AS
                        SELECT r.*, f.formula_status,
                               f.use_historical_reviews_for_current_formula,
                               f.ingredient_checked_at, f.ingredient_source_url
                        FROM reviews r LEFT JOIN brand_formula_status f USING(product_id);
                    """)
            save_json(output / "summary.json", {
                "brands_processed": len({r["brand_name"] for r in combined.values()}),
                "products_processed": len(combined),
                "statuses": dict(Counter(r["formula_status"] for r in combined.values())),
                "scope": "Declared ingredient lists only. Unverified is not unchanged. "
                         "Concentrations and reformulation dates are not known.",
            })
            run_summary = {
                "brands_in_this_run": sorted({r["brand_name"] for r in results}),
                "products_in_this_run": len(results),
                "page_requests_this_run": sum(requested.values()),
                "statuses_this_run": dict(Counter(r["formula_status"] for r in results)),
                "latest_attempts": dict(Counter(
                    r.get("last_attempt_status", r["formula_status"]) for r in results
                )),
                "note": "Other brands in the cumulative summary may only have historical, unverified data.",
            }
            save_json(output / "latest-run-summary.json", run_summary)
            print("CURRENT RUN:", json.dumps(run_summary, ensure_ascii=False, indent=2), flush=True)
            print("CUMULATIVE SUMMARY:", (output / "summary.json").read_text(), flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped. Captures and completed records saved.")
