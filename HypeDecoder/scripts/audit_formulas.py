"""Compare same-product, same-shade declared ingredients without changing source records."""
import ast
import csv
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def norm(text):
    text = unicodedata.normalize("NFKD", html.unescape(text or "")).casefold()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def brand(text):
    return {"rare beauty by selena gomez": "rare beauty"}.get(norm(text), norm(text))


def tokens(text):
    text = html.unescape(text)
    text = re.split(r"\[\s*(?:\+/?-|may contain)|\bmay contain\s*[:/]|\[\s*peut contenir", text, flags=re.I)[0]
    text = re.sub(r"<[^>]*>", "", text)
    # Commas inside botanical names or CI lists do not delimit ingredients.
    parts, current, depth = [], [], 0
    for char in text:
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [norm(p) for p in parts if norm(p)]


def main():
    with (ROOT.parent / "product_info.csv").open(encoding="utf-8-sig", newline="") as f:
        products = list(csv.DictReader(f))
    fresh = {}
    for name in ["brands-test", "official-brands"]:
        path = ROOT / "data" / name / "records.json"
        for key, row in json.loads(path.read_text()).items():
            if key not in fresh or row["observed_at"] > fresh[key]["observed_at"]:
                fresh[key] = row
    checks_file = ROOT / "data/interim/formula-audit/official-section-checks.json"
    if checks_file.exists():
        for check in json.loads(checks_file.read_text()):
            if check["product_key"] in fresh:
                record = dict(fresh[check["product_key"]])
                record["ingredient_sections"] = [
                    *record.get("ingredient_sections", []),
                    {"scope_label": check["scope_label"], "text": check["text"]},
                ]
                record["source_url"] = check["source_url"]
                record["observed_at"] = check["checked_on"]
                fresh[check["product_key"]] = record
    index = defaultdict(list)
    for row in fresh.values():
        index[(brand(row["brand"]), norm(row["name"]))].append(row)
    db = sqlite3.connect(ROOT / "data/interim/kaggle/reviews.sqlite")
    review_counts = dict(db.execute("SELECT product_id,count(*) FROM reviews GROUP BY product_id"))
    db.close()
    audit = []
    for p in products:
        result = {
            "product_id": p["product_id"], "brand": p["brand_name"], "name": p["product_name"],
            "kaggle_variant": p["variation_value"], "linked_reviews": review_counts.get(p["product_id"], 0),
            "status": "no_current_match", "action": "keep_historical_record",
        }
        matches = index.get((brand(p["brand_name"]), norm(p["product_name"])), [])
        if len(matches) != 1:
            if matches:
                result["status"] = "ambiguous_product_match"
            audit.append(result)
            continue
        current = matches[0]
        result.update(official_url=current["source_url"], observed_at=current["observed_at"])
        sections = current.get("ingredient_sections", [])
        shade = norm(p["variation_value"])
        scoped = [s for s in sections if shade and norm(s.get("scope_label")) == shade]
        if shade:
            candidates = scoped
        else:
            candidates = sections if len(sections) == 1 else []
        texts = list(dict.fromkeys(s["text"] for s in candidates))
        if len(texts) != 1:
            result["status"] = "variant_or_formula_scope_unverified"
        elif not p["ingredients"]:
            result["status"] = "missing_historical_ingredients"
        else:
            try:
                original = ast.literal_eval(p["ingredients"])
            except (ValueError, SyntaxError):
                original = [p["ingredients"]]
            if not isinstance(original, list) or len(original) != 1:
                result["status"] = "historical_formula_scope_unverified"
            else:
                old, new = tokens(original[0]), tokens(texts[0])
                result.update(historical_ingredients=original[0], current_ingredients=texts[0])
                if len(old) < 5 or len(new) < 5:
                    result["status"] = "extraction_needs_review"
                elif old == new:
                    result["status"] = "same_declared_ingredient_sequence"
                elif set(old) == set(new):
                    result["status"] = "same_names_different_order"
                    result["action"] = "review_comparison"
                else:
                    result["status"] = "possible_formula_difference"
                    result["action"] = "review_comparison"
                    result["only_in_historical"] = sorted(set(old) - set(new))
                    result["only_in_current"] = sorted(set(new) - set(old))
        audit.append(result)
    output = ROOT / "data/interim/formula-audit"
    output.mkdir(parents=True, exist_ok=True)
    for name, data in [
        ("all-products.jsonl", audit),
        ("needs-review.jsonl", [r for r in audit if r["status"] not in
                               {"no_current_match", "same_declared_ingredient_sequence"}]),
    ]:
        (output / name).write_text("".join(json.dumps(r, ensure_ascii=True) + "\n" for r in data))
    summary = {
        "products": len(audit),
        "current_official_captures": len(fresh),
        "status_counts": dict(Counter(r["status"] for r in audit)),
        "source_records_modified": 0,
        "note": "Only exact normalized brand/name matches and explicit same-shade lists are compared. "
                "No-current-match does not establish an unchanged formula. Text differences do not prove reformulation.",
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in audit:
        if r["status"] == "possible_formula_difference":
            print(r["product_id"], r["name"], r["kaggle_variant"],
                  r["only_in_historical"], r["only_in_current"])


if __name__ == "__main__":
    main()
