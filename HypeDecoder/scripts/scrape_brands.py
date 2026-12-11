"""Scrape public product HTML from four official beauty brands. Python 3.10+."""
import argparse
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

BRANDS = {
    "rhode": ("rhode", "https://www.rhodeskin.com", "/products/peptide-glazing-fluid"),
    "rare": ("Rare Beauty", "https://www.rarebeauty.com", "/products/soft-pinch-liquid-blush"),
    "boj": ("Beauty of Joseon", "https://beautyofjoseon.com", "/products/dynasty-cream"),
    "roundlab": ("Round Lab", "https://roundlab.com/en-ca", "/products/1025-dokdo-toner"),
}
LABEL = re.compile(r"^(?:(?:see|view|show)\s+)?(?:full\s+)?ingredients?(?:\s+list)?\s*:?$", re.I)
BLOCKED = re.compile(r"access denied|checking device|verify you are human|just a moment|captcha", re.I)


def utc():
    return datetime.now(timezone.utc).isoformat()


def canonical(url):
    parts = urlparse(url)
    return urlunparse((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", "", ""))


def key(url):
    # Locale and query differences do not create duplicate product rows.
    return urlparse(url).hostname.removeprefix("www.") + ":" + urlparse(url).path.split("/products/")[-1]


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def schema_nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from schema_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from schema_nodes(child)


def ingredient_sections(soup):
    """Find complete-list sections, retaining shade labels and source text."""
    for element in soup(["script", "style", "noscript", "nav", "footer"]):
        element.decompose()
    matches = []
    for heading in soup.find_all(["h2", "h3", "h4", "h5", "summary", "button", "a", "span", "div"]):
        label = heading.get_text(" ", strip=True)
        if len(label) > 70 or not LABEL.fullmatch(label):
            continue
        if heading.find(["h2", "h3", "h4", "h5", "summary", "button", "a"]):
            continue
        candidates = []
        # Prefer an explicit accordion/modal target.
        target = heading.get("aria-controls") or heading.get("href", "").removeprefix("#")
        panel = soup.find(id=target) if target and not target.startswith(("http", "/")) else None
        if panel:
            candidates.append(panel.get_text("\n", strip=True))
        container = heading
        for _ in range(4):
            if not container or container.name in ("body", "html"):
                break
            text = container.get_text("\n", strip=True)
            if len(text) < 18000:
                candidates.append(text)
            if container.parent is None:
                break
            container = container.parent
        for text in candidates:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            # Actual declarations usually contain many commas. Keep the preceding
            # short label for products with multiple shade-specific formulas.
            for index, line in enumerate(lines):
                if line.count(",") < 5 or not 60 < len(line) < 14000:
                    continue
                if re.search(r"shipping|subscribe|cookie|customer reviews", line, re.I):
                    continue
                scope = lines[index - 1] if index and len(lines[index - 1]) < 100 else None
                if scope and LABEL.fullmatch(scope):
                    scope = None
                matches.append({"scope_label": scope, "text": line})
            if any(item["text"] in text for item in matches):
                break
    unique = {}
    for item in matches:
        unique.setdefault(
            ((item.get("scope_label") or "").casefold(), item["text"].casefold()), item
        )
    return list(unique.values())


def parse_product(html, url, brand):
    soup = BeautifulSoup(html, "html.parser")
    nodes = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            nodes.extend(schema_nodes(json.loads(script.get_text())))
        except (ValueError, TypeError):
            pass
    def has_type(node, name):
        types = node.get("@type", [])
        return name in (types if isinstance(types, list) else [types])
    product = next((node for node in nodes if has_type(node, "Product")), {})
    if not product:
        product = next((node for node in nodes if has_type(node, "ProductGroup")), {})
    heading = soup.find("h1")
    name = heading.get_text(" ", strip=True) if heading else product.get("name")
    if not name:
        raise ValueError("Product name not found. HTML saved for inspection.")
    # Offers stay attached to their own variant instead of borrowing a price
    # from recommendations elsewhere on the page.
    variants = product.get("hasVariant", [])
    if isinstance(variants, dict):
        variants = [variants]
    offers = product.get("offers", [])
    if isinstance(offers, dict):
        offers = [offers]
    sections = ingredient_sections(soup)
    return {
        "product_key": key(url), "brand": brand, "name": name,
        "source_url": url, "observed_at": utc(),
        "product_id": product.get("productID") or product.get("@id"),
        "sku": product.get("sku"), "gtin": product.get("gtin13") or product.get("gtin"),
        "description": product.get("description"), "offers": offers,
        "variants": variants, "aggregate_rating": product.get("aggregateRating"),
        "ingredient_sections": sections,
        "ingredients_raw": "\n\n".join(
            ((section["scope_label"] + "\n") if section["scope_label"] else "") + section["text"]
            for section in sections
        ) or None,
        "ingredient_status": "extracted_needs_verification" if sections else "missing",
        "ingredient_scope": "page_declared_sections",
    }


class BrowserReader:
    def __init__(self, page, output, delay):
        self.page, self.output, self.delay = page, output, delay
        self.last_visit = 0.0

    def visit(self, url, xml=False):
        time.sleep(max(0, self.delay - (time.monotonic() - self.last_visit)))
        self.last_visit = time.monotonic()
        response = self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        if response is None:
            raise RuntimeError("Navigation returned no response")
        if response.status in (403, 429):
            raise PermissionError(f"HTTP {response.status}: {url}")
        if response.status >= 400:
            raise RuntimeError(f"HTTP {response.status}: {url}")
        if xml:
            return response.text(), self.page.url
        if BLOCKED.search(self.page.title()):
            raise PermissionError(f"Access challenge: {url}")
        self.page.wait_for_selector("h1", timeout=15000)
        html = self.page.content()
        digest = hashlib.sha256(url.encode()).hexdigest()[:18]
        (self.output / "html" / f"{digest}.html").write_text(html, encoding="utf-8")
        return html, self.page.url


def product_url(url, base):
    parts = urlparse(url)
    if parts.hostname != urlparse(base).hostname:
        return None
    match = re.search(r"/products/([^/]+)$", parts.path.rstrip("/"))
    if not match:
        return None
    # Use the requested regional storefront, including Round Lab en-ca.
    return base.rstrip("/") + "/products/" + match.group(1)


def discover(reader, base, max_pages):
    queue = [urljoin(base + "/", "/sitemap.xml")]
    seen, urls = set(), set()
    while queue:
        sitemap = queue.pop(0)
        if sitemap in seen:
            continue
        seen.add(sitemap)
        text, _ = reader.visit(sitemap, xml=True)
        root = ET.fromstring(text)
        locations = [node.text.strip() for node in root.iter() if node.tag.endswith("}loc") and node.text]
        if root.tag.endswith("sitemapindex"):
            queue.extend(url for url in locations if "sitemap_products" in url and
                         urlparse(url).hostname == urlparse(base).hostname)
        else:
            urls.update(u for location in locations if (u := product_url(location, base)))
    if urls:
        return sorted(urls)
    # Some stores expose their product catalog through collection pages.
    listing = base + "/collections/all"
    seen_pages = set()
    for _ in range(max_pages):
        if listing in seen_pages:
            break
        seen_pages.add(listing)
        html, _ = reader.visit(listing)
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.select('a[href*="/products/"]'):
            url = product_url(urljoin(base + "/", anchor["href"]), base)
            if url:
                urls.add(url)
        following = soup.select_one('a[rel="next"]')
        if not following:
            break
        listing = urljoin(base + "/", following["href"])
    return sorted(urls)


def export(output, records):
    for filename, filtered in [
        ("products.jsonl", list(records.values())),
        ("products-with-ingredients.jsonl",
         [r for r in records.values() if r.get("ingredients_raw")]),
    ]:
        path = output / filename
        temp = path.with_suffix(".tmp")
        temp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in filtered),
                        encoding="utf-8")
        temp.replace(path)
    write(output / "coverage.json", {
        "products": len(records),
        "with_extracted_ingredients": sum(bool(r.get("ingredients_raw")) for r in records.values()),
        "missing_ingredients": sum(not r.get("ingredients_raw") for r in records.values()),
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brand", choices=[*BRANDS, "all"], default="all")
    parser.add_argument("--urls-file", type=Path,
                        help="JSON list of product URLs; bypass store-wide discovery")
    parser.add_argument("--sample", action="store_true", help="One known product per brand")
    parser.add_argument("--cosmetics-only", action="store_true",
                        help="Skip obvious merchandise, accessories and gift cards")
    parser.add_argument("--limit", type=int, default=0, help="Maximum products attempted per brand, 0=all")
    parser.add_argument("--max-pages", type=int, default=100)
    parser.add_argument("--delay", type=float, default=5,
                        help="Minimum seconds between navigations")
    parser.add_argument("--fast", action="store_true",
                        help="Skip image, video and font downloads")
    parser.add_argument("--output", type=Path, default=Path("data/official-brands"))
    parser.add_argument("--profile", type=Path, default=Path(".chrome-brands-profile"))
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--retry-missing", action="store_true")
    parser.add_argument("--refresh", action="store_true",
                        help="Revisit previously saved products to check current formulas")
    args = parser.parse_args()
    if args.delay < 1 or args.limit < 0 or args.max_pages < 1:
        parser.error("delay must be >=1, limit >=0, max-pages >=1")
    from playwright.sync_api import sync_playwright
    output = args.output.resolve()
    (output / "html").mkdir(parents=True, exist_ok=True)
    records = read(output / "records.json", {})
    queues = read(output / "queues.json", {})
    errors = read(output / "errors.json", [])
    names = list(BRANDS) if args.brand == "all" else [args.brand]
    try:
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                str(args.profile.resolve()), channel="chrome", headless=False, locale="en-US"
            )
            try:
                if args.fast:
                    def filter_resources(route):
                        if route.request.resource_type in {"image", "media", "font"}:
                            route.abort()
                        else:
                            route.continue_()
                    context.route("**/*", filter_resources)
                page = context.new_page()
                reader = BrowserReader(page, output, args.delay)
                for brand_id in names:
                    brand, base, sample_path = BRANDS[brand_id]
                    attempted = 0
                    try:
                        if args.interactive:
                            page.goto(base, wait_until="domcontentloaded", timeout=60000)
                            input(f"{brand}: close ordinary popups in Chrome. Leave Chrome open. "
                                  "Press Enter here to start, Ctrl+C to stop: ")
                        if args.urls_file:
                            requested = json.loads(args.urls_file.read_text())
                            if not isinstance(requested, list) or not all(isinstance(u, str) for u in requested):
                                raise ValueError("urls-file must contain a JSON list of URLs")
                            urls = sorted({product_url(url, base) for url in requested
                                           if product_url(url, base)})
                        elif args.sample:
                            urls = [base + sample_path]
                        else:
                            if brand_id not in queues:
                                queues[brand_id] = discover(reader, base, args.max_pages)
                                write(output / "queues.json", queues)
                            urls = queues[brand_id]
                            if not urls:
                                raise RuntimeError("No product links discovered. Use --sample to test.")
                        if args.cosmetics_only:
                            accessory = re.compile(
                                r"(?:^|[-/])(?:brush|brushes|bag|pouch|tote|hoodie|sweatpants|"
                                r"sweatshirt|shirt|keychain|headband|clip|stickers|decal|"
                                r"gift-cards?|e-gift|roller|weekender|organizer|candle)(?:[-/]|$)",
                                re.I,
                            )
                            count_before = len(urls)
                            urls = [url for url in urls if not accessory.search(url)]
                            print(f"Skipped {count_before - len(urls)} accessory/merchandise URLs.", flush=True)
                        print(f"{brand}: {len(urls)} product URLs", flush=True)
                        for url in urls:
                            previous = records.get(key(url))
                            if previous and not args.refresh and (previous.get("ingredients_raw") or not args.retry_missing):
                                continue
                            if args.limit and attempted >= args.limit:
                                break
                            attempted += 1
                            try:
                                html, actual_url = reader.visit(url)
                                if key(actual_url) != key(url):
                                    raise ValueError(f"Unexpected product redirect to {actual_url}")
                                row = parse_product(html, actual_url, brand)
                                records[key(url)] = row
                                write(output / "records.json", records)
                                export(output, records)
                                print(brand, row["name"], row["ingredient_status"], flush=True)
                            except PermissionError:
                                raise
                            except Exception as error:
                                errors.append({"url": url, "error": str(error), "time": utc()})
                                write(output / "errors.json", errors)
                                print("Failed:", url, error, flush=True)
                    except Exception as error:
                        errors.append({"brand": brand, "error": str(error), "time": utc()})
                        write(output / "errors.json", errors)
                        print(f"Stopped {brand}: {error}", flush=True)
            finally:
                context.close()
    finally:
        export(output, records)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Saved records and queues will be reused.")
