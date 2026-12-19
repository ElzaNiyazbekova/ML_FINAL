"""Inspect historical ingredient formats or build C2 features with --build."""
import argparse
import ast
import csv
import html
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

MERGED = Path(__file__).resolve().parents[2] / "data/interim/products_merged.csv"
FEATURES = MERGED.with_name("ingredient_features.csv")


def decode_entries(raw):
    """Decode only serialized data. Work on a copy of the original field."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Some labels use single backslashes between translations (Water\Aqua\Eau).
        # Quote these separators for Python's literal reader. Leave existing
        # escaped backslashes and Unicode escapes (\N and \U) intact.
        literal = re.sub(r"(?<!\\)\\(?=[A-MO-TV-Z])", r"\\\\", raw)
        return ast.literal_eval(literal)


def has_outer_semicolon(text):
    """Reuse the depth rule from scripts/audit_formulas.py without tokenizing."""
    depth = 0
    for char in text:
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == ";" and depth == 0:
            return True
    return False


def inspect_formats(path=MERGED):
    """Count list shapes and overlapping text patterns once per product."""
    patterns = {
        "semicolon": re.compile(r";"),
        "nested parentheses": re.compile(r"\([^()]*\([^()]*\)[^()]*\)"),
        "comma inside parentheses": re.compile(r"\([^()]*,[^()]*\)"),
        "may contain": re.compile(r"\bmay contain\b", re.I),
        "bracketed +/- or +-": re.compile(r"\[\s*\+/?-"),
        "1,2-Hexanediol": re.compile(r"1,2-hexanediol", re.I),
    }
    counts = Counter(blank=0, single=0, multiple=0, unexpected=0)
    ids = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            pid = row["product_id"].strip()
            if not pid or pid in ids:
                raise ValueError(f"Missing or repeated product ID at line {stream.line_num}")
            ids.add(pid)
            raw = row["ingredients"]
            if not raw.strip():
                counts["blank"] += 1
                continue
            try:
                entries = decode_entries(raw)
            except (SyntaxError, ValueError, RecursionError):
                entries = None
            if not (isinstance(entries, list) and entries
                    and all(isinstance(s, str) for s in entries)):
                counts["unexpected"] += 1
                continue
            counts["single" if len(entries) == 1 else "multiple"] += 1
            for label, pattern in patterns.items():
                counts[label] += int(any(pattern.search(s) for s in entries))
            counts["outer semicolon"] += int(any(map(has_outer_semicolon, entries)))
    return {"unique products": len(ids), **counts}


# Exact whole-token aliases for water and fragrance label spellings only.
# Never rewrite substrings (e.g. rose water) or drop unrecognized names.
ALIASES = {
    name: "water" for name in (
        "aqua", "eau", "water/aqua", "aqua/water", "water/eau",
        "water/aqua/eau", "aqua/water/eau", "water/eau/aqua", r"water\aqua\eau",
        "aqua (water)", "water (aqua)", "water (aqua, eau)", "aqua (water, eau)",
        "water (aqua/eau)", "aqua (water/eau)", "water(aqua/eau)",
    )
}
ALIASES.update(dict.fromkeys(
    ("parfum", "fragrance (parfum)", "parfum (fragrance)", "parfum/fragrance"),
    "fragrance",
))

OPTIONAL = re.compile(
    r"\bmay\s+(?:also\s+)?contain\b|\bpeut\s+contenir\b|±|\+\s*/?\s*[-−–]", re.I
)
UNCLEAR_SECTION = re.compile(
    r"<br\s*/?>|[•\n\r]|\bmay\s*contain\w+|\bcontains\b|\bmust comply\b|"
    r"\b(?:active|inactive) ingredients\b|\bpeur contenir\b|\btoc:", re.I
)
PAIRS = {"(": ")", "[": "]"}
# Strip only labeled references at the end of a declaration. Unlabeled
# code-like strings need review because their scope cannot be established.
END_REFERENCE = re.compile(
    r"\s*[,;]?\s*(?:<(?:ILN|CK)\s*\d+>|\[ILN\s*\d+\]|"
    r"\(F\.I\.L\.?\s+[A-Z]\d+/\d+\))$", re.I
)
SPACED_LOCANT = re.compile(r"(^|[,;]\s*)(\d{1,2}),\s+(?=\d{1,2}-[a-z])", re.I)


def normalize_name(name):
    """Fold case and whitespace, preserving punctuation within unknown names."""
    key = " ".join(name.split()).casefold()
    return ALIASES.get(re.sub(r"\s*/\s*", "/", key), key)


def split_outer(text):
    """Split only at depth zero. Keep numeric locants such as 1,2-Hexanediol."""
    text = SPACED_LOCANT.sub(r"\1\2,", text)
    stack = []
    parts = []
    start = 0
    for i, char in enumerate(text):
        if char in PAIRS:
            stack.append(PAIRS[char])
        elif char in ")]":
            if not stack or stack.pop() != char:
                raise ValueError("unmatched or crossed brackets")
        elif char in ",;" and not stack:
            if char == "," and i and text[i - 1].isdigit() and text[i + 1:i + 2].isdigit():
                continue
            parts.append(text[start:i].strip())
            start = i + 1
    if stack:
        raise ValueError("unclosed brackets")
    # A final delimiter adds no ingredient. Internal gaps still require review.
    if text[start:].strip() or not parts:
        parts.append(text[start:].strip())
    return parts


def separate_optional(text):
    """Recognize optional headings, including bilingual and bracketed markers."""
    marker = OPTIONAL.search(text)
    if not marker:
        return text, None
    split_outer(text)  # Validate original pairs before removing marker wrappers.
    main = text[:marker.start()].rstrip()
    tail = text[marker.start():]
    # A wrapper may enclose just the label, or the entire optional section.
    if main.endswith(("(", "[")):
        closing = PAIRS[main[-1]]
        main = main[:-1].rstrip()
        end = marker.end() - marker.start()
        if tail[end:].lstrip().startswith(closing):
            tail = tail[:end] + tail[end:].lstrip()[1:]
        elif tail.endswith(closing):
            tail = tail[:-1]
        else:
            raise ValueError("unclear optional section boundary")
    while tail:
        tail = tail.lstrip(" :/|,;")
        if label := OPTIONAL.match(tail):
            tail = tail[label.end():]
        elif tail.startswith(("(", "[")):
            # A second label like (+/-) or a bracket around the color list.
            close = PAIRS[tail[0]]
            heading, _, rest = tail[1:].partition(close)
            if OPTIONAL.search(heading) and not OPTIONAL.sub("", heading).strip(" :/|"):
                tail = rest
            elif tail.endswith(close):
                tail = tail[1:-1].strip()
            else:
                break
        else:
            break
    if not tail:
        raise ValueError("empty optional section")
    return main.rstrip(" ,;."), tail


def parse_ingredients(raw):
    """Return ordered lists for one declaration, withholding unresolved inputs."""
    result = dict(ingredients_raw=raw, ingredient_tokens=[], optional_colorants=[],
                  ingredient_count=None)

    def exclude(status, reason):
        return dict(result, parse_status=status, parse_reason=reason)

    if raw is None or not raw.strip():
        return exclude("missing", "blank ingredient field")
    try:
        entries = decode_entries(raw)
    except (ValueError, SyntaxError, RecursionError):
        return exclude("malformed", "invalid serialized list")
    if not isinstance(entries, list) or not all(isinstance(s, str) for s in entries):
        return exclude("malformed", "expected a list of strings")
    if not entries or not any(s.strip() for s in entries):
        return exclude("missing", "empty ingredient list")
    if len(entries) > 1:
        return exclude("ambiguous", "multiple entries: variant or fragment boundaries unresolved")

    text = html.unescape(entries[0]).strip().rstrip(".").strip()
    text = END_REFERENCE.sub("", text).rstrip(" .")
    if re.search(r"\b[A-Z]\d{6}/\d+\b", text):
        return exclude("ambiguous", "unlabeled reference-like code")
    if UNCLEAR_SECTION.search(text):
        return exclude("ambiguous", "possible section break or unclear optional heading")
    try:
        main, optional = separate_optional(text)
        if (re.search(r"(?<!\d):|:(?!\d)", main) or OPTIONAL.search(optional or "")
                or re.search(r"<[^>]*>", text)):
            return exclude("ambiguous", "unresolved heading or markup")
        if not main:
            return exclude("ambiguous", "no confirmed base ingredients")
        base = [normalize_name(s) for s in split_outer(main)]
        colors = [normalize_name(s) for s in split_outer(optional)] if optional else []
    except ValueError as exc:
        return exclude("malformed", str(exc))
    if any(not token for token in base + colors):
        return exclude("malformed", "empty entry between separators")
    if any(not any(c.isalpha() for c in token) for token in base + colors):
        return exclude("malformed", "standalone numeric or non-name token")
    return dict(result, ingredient_tokens=base, optional_colorants=colors,
                ingredient_count=len(base), parse_status="ok", parse_reason="")


def build_features(source=MERGED, destination=FEATURES):
    """Write one row per original ID, replacing only a completed feature table."""
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Output must differ from the input")
    counts = Counter()
    ids = set()
    with source.open(encoding="utf-8-sig", newline="") as stream:
        with NamedTemporaryFile("w", encoding="utf-8", newline="", dir=destination.parent,
                                delete=False) as temp:
            try:
                writer = csv.DictWriter(temp, fieldnames=[
                    "product_id", "ingredients_raw", "ingredient_tokens", "optional_colorants",
                    "ingredient_count", "parse_status", "parse_reason",
                ])
                writer.writeheader()
                for row in csv.DictReader(stream):
                    pid = row["product_id"]
                    if not pid.strip() or pid.strip() in ids:
                        raise ValueError("Missing or repeated product ID")
                    ids.add(pid.strip())
                    features = parse_ingredients(row["ingredients"])
                    counts[features["parse_status"]] += 1
                    for key in ("ingredient_tokens", "optional_colorants"):
                        features[key] = json.dumps(features[key], ensure_ascii=False)
                    writer.writerow(dict(product_id=pid, **features))
                if not ids:
                    raise ValueError("Empty product table")
                temp.close()
                Path(temp.name).replace(destination)
            finally:
                Path(temp.name).unlink(missing_ok=True)
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Write ingredient_features.csv")
    stats = build_features() if parser.parse_args().build else inspect_formats()
    for label, count in stats.items():
        print(f"{label}: {count:,}")
