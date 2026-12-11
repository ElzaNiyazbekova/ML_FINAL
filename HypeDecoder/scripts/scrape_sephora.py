"""Collect Sephora catalog HTML and selected-SKU ingredients. Python 3.10+."""
import argparse
import json
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

BASE = "https://www.sephora.com"
CATALOG_JS = """() => {
 const script = document.querySelector('script#linkStore');
 if (!script) return null;
 const page = JSON.parse(script.textContent).page;
 const data = page.nthCategory;
 return data ? {total: data.totalProducts, size: data.pageSize, products: data.products} : null;
}"""
DETAIL_JS = """() => {
 const heading = document.querySelector('h1');
 const button = [...document.querySelectorAll('button')]
   .find(e => e.textContent.trim() === 'Ingredients');
 const panel = document.getElementById(button?.getAttribute('aria-controls') || 'ingredients');
 const text = document.body.innerText;
 const scripts = [...document.querySelectorAll('script[type="application/ld+json"]')];
 const breadcrumbs = scripts.flatMap(s => {
   try { const j = JSON.parse(s.textContent); return j['@graph'] || [j]; }
   catch { return []; }
 }).find(j => j['@type'] === 'BreadcrumbList');
 return {
   title: heading?.innerText || null,
   ingredients_raw: panel?.textContent?.trim() || null,
   skin_type_claim: text.match(/^Skin Type:\\s*([^\\n]+)/m)?.[1] || null,
   size_displayed: text.match(/^Size:\\s*([^\\n]+)/m)?.[1] || null,
   sku_displayed: text.match(/\\bItem\\s+(\\d+)\\b/)?.[1] || null,
   category_path: breadcrumbs?.itemListElement?.map(i => i.name || i.item?.name) || [],
   source_url: location.href
 };
}"""


def now():
    return datetime.now(timezone.utc).isoformat()


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


class Collector:
    def __init__(self, page, output, delay, interactive=False):
        self.page = page
        self.output = output
        self.delay = delay
        self.interactive = interactive
        self.last_request = 0.0

    def visit(self, url, filename):
        time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
        self.last_request = time.monotonic()
        response = self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        title = self.page.title()
        blocked = (
            response is not None and response.status in (403, 429)
        ) or re.search(r"access denied|checking device|verify you are|captcha", title, re.I)
        if blocked:
            self.page.screenshot(path=str(self.output / "access-blocked.png"))
            (self.output / "access-blocked.html").write_text(self.page.content())
            if not self.interactive or (response is not None and response.status == 429):
                raise RuntimeError("Access blocked. Progress saved. Retry later.")
            print("Sephora denied access. No automatic retries will be made.")
            input("Check the open Chrome window. If you can open the requested page normally, "
                  "do so, then press Enter here. Otherwise press Ctrl+C: ")
            if self.page.is_closed():
                raise RuntimeError(
                    "Chrome was closed during manual verification. Progress is saved. "
                    "Keep the scraper Chrome window open until collection finishes."
                )
            if self.page.url != url or re.search(
                r"access denied|checking device|verify you are|captcha",
                self.page.title(), re.I
            ):
                raise RuntimeError("The requested page is still unavailable.")
            body = self.page.locator("body").inner_text()
            if re.search(r"access denied|you don.t have permission to access", body, re.I):
                raise RuntimeError("The requested page is still unavailable.")
        elif response is not None and response.status >= 400:
            raise RuntimeError(f"HTTP {response.status} at {url}")
        self.page.wait_for_selector("body", timeout=10000)
        self.page.screenshot(path=str(self.output / "latest-page.png"))
        # Save the actual HTML before parsing it, including embedded JSON scripts.
        (self.output / "html" / filename).write_text(self.page.content())


def export(output, products, details):
    merged = []
    for product_id, product in products.items():
        detail = details.get(product_id, {})
        merged.append({**product, **detail})
    for filename, records in [
        ("products.jsonl", merged),
        ("products-with-ingredients.jsonl",
         [r for r in merged if r.get("ingredient_status") == "present"]),
    ]:
        path = output / filename
        temp = path.with_suffix(".tmp")
        temp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
        temp.replace(path)
    counts = {
        "products": len(merged),
        "ingredients_present": sum(r.get("ingredient_status") == "present" for r in merged),
        "details_attempted": len(details),
    }
    save(output / "coverage.json", counts)
    print(counts, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", choices=["skincare", "makeup"], default="skincare")
    parser.add_argument("--stage", choices=["catalog", "details", "both"], default="both")
    parser.add_argument("--output", type=Path, default=Path("data/sephora"))
    parser.add_argument("--profile", type=Path, default=Path(".chrome-scraper-profile"))
    parser.add_argument("--pages", type=int, default=0, help="0 = all catalog pages")
    parser.add_argument("--limit", type=int, default=0, help="0 = all unfinished details")
    parser.add_argument("--delay", type=float, default=5)
    parser.add_argument("--retry-missing", action="store_true")
    parser.add_argument("--interactive", action="store_true",
                        help="Pause for manual browser setup and obstructing dialogs")
    args = parser.parse_args()
    if args.delay < 5 or args.pages < 0 or args.limit < 0:
        parser.error("delay must be >= 5, pages and limit must be >= 0")

    output = args.output.resolve()
    (output / "html").mkdir(parents=True, exist_ok=True)
    products = load(output / "catalog.json", {})
    details = load(output / "details.json", {})
    state = load(output / "progress.json", {})
    category_path = "/shop/skincare" if args.category == "skincare" else "/shop/makeup-cosmetics"
    completed_pages = state.setdefault(args.category, [])

    try:
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                str(args.profile.resolve()), channel="chrome", headless=False, locale="en-US"
            )
            try:
                page = context.new_page()
                collector = Collector(page, output, args.delay, args.interactive)
                if args.interactive:
                    page.goto(BASE, wait_until="domcontentloaded", timeout=60000)
                    input("In Chrome, check Sephora opens and close location or promotion popups. "
                          "Then press Enter in this terminal. If access is denied, press Ctrl+C: ")
                    if page.is_closed():
                        raise RuntimeError(
                            "Chrome was closed. Keep the scraper window open during collection."
                        )
                if args.stage in ("catalog", "both"):
                    number = 1
                    total_pages = 1
                    while number <= total_pages:
                        url = BASE + category_path + "?" + urlencode({"currentPage": number})
                        # First page is revisited to discover the current total.
                        if number != 1 and number in completed_pages:
                            number += 1
                            continue
                        collector.visit(url, f"{args.category}-{number}.html")
                        page.wait_for_selector("script#linkStore", state="attached", timeout=20000)
                        data = page.evaluate(CATALOG_JS)
                        if not data or not data["products"]:
                            raise RuntimeError("Catalog HTML structure changed or product data is empty.")
                        size = int(data.get("size") or 60)
                        total_pages = math.ceil(int(data["total"]) / size)
                        if args.pages:
                            total_pages = min(total_pages, args.pages)
                        for item in data["products"]:
                            sku = item.get("currentSku") or {}
                            product_id = item["productId"]
                            previous = products.get(product_id, {})
                            categories = set(previous.get("catalog_categories", []))
                            categories.add(args.category)
                            products[product_id] = {
                                "product_id": product_id,
                                "brand": item.get("brandName"),
                                "name": item.get("displayName"),
                                "catalog_categories": sorted(categories),
                                "price_displayed": sku.get("salePrice") or sku.get("listPrice"),
                                "currency": "USD", "listing_sku": sku.get("skuId"),
                                "rating": item.get("rating"), "review_count": item.get("reviews"),
                                "url": BASE + item["targetUrl"],
                                "catalog_observed_at": now(),
                            }
                        if number not in completed_pages:
                            completed_pages.append(number)
                        save(output / "catalog.json", products)
                        save(output / "progress.json", state)
                        export(output, products, details)
                        print(f"Catalog page {number}/{total_pages}", flush=True)
                        number += 1

                if args.stage in ("details", "both"):
                    processed = 0
                    for product_id, product in products.items():
                        prior = details.get(product_id)
                        if prior and (prior.get("ingredient_status") == "present" or not args.retry_missing):
                            continue
                        if args.limit and processed >= args.limit:
                            break
                        collector.visit(product["url"], f"{product_id}.html")
                        page.wait_for_selector("h1", timeout=20000)
                        result = page.evaluate(DETAIL_JS)
                        raw = result.get("ingredients_raw") or ""
                        if not (len(raw) > 20 and "," in raw):
                            button = page.get_by_role("button", name="Ingredients", exact=True)
                            if button.count() and button.first.get_attribute("aria-expanded") == "false":
                                try:
                                    button.first.click(timeout=4000)
                                except PlaywrightTimeoutError:
                                    page.screenshot(path=str(output / "popup-blocked.png"))
                                    if not args.interactive:
                                        raise RuntimeError(
                                            "A popup blocks Ingredients. Restart with --interactive."
                                        )
                                    input("Close the popup in Chrome, then press Enter here: ")
                                    if button.first.get_attribute("aria-expanded") == "false":
                                        button.first.click(timeout=4000)
                            result = page.evaluate(DETAIL_JS)
                        (output / "html" / f"{product_id}.html").write_text(page.content())
                        actual_id = re.search(r"P\d+", urlparse(result["source_url"]).path)
                        if not actual_id or actual_id.group() != product_id:
                            raise RuntimeError(f"Product redirect mismatch for {product_id}")
                        if not result["title"]:
                            raise RuntimeError(f"Product page incomplete for {product_id}")
                        actual_sku = result.pop("sku_displayed")
                        if actual_sku and product.get("listing_sku") and actual_sku != product["listing_sku"]:
                            raise RuntimeError(f"SKU mismatch for {product_id}")
                        raw = result.get("ingredients_raw") or ""
                        # A missing section may be a loading problem, so explicitly mark it for review.
                        result.update(
                            ingredient_status="present" if len(raw) > 20 and "," in raw else "needs_review",
                            ingredient_sku=actual_sku,
                            ingredient_observed_at=now(),
                            ingredient_source_url=result.pop("source_url"),
                        )
                        details[product_id] = result
                        save(output / "details.json", details)
                        export(output, products, details)
                        processed += 1
                        print(product_id, result["ingredient_status"], flush=True)
            finally:
                context.close()
    finally:
        export(output, products, details)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Saved progress is available for the next run.")
    except Exception as error:
        message = str(error)
        if "Target page, context or browser has been closed" in message:
            message = (
                "Chrome or its tab was closed. Progress is saved. "
                "Keep the scraper Chrome window open during collection."
            )
        raise SystemExit(f"Stopped: {message}")
