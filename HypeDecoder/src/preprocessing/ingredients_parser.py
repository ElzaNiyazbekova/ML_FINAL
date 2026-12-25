"""Split a shop's ingredient text into a clean list of names.

    python -m src.preprocessing.ingredients_parser   # rebuild ingredient_features.csv
"""
import ast
import html
import json
import re
from pathlib import Path

import pandas as pd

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
    """Parse every product and save one row per product."""
    products = pd.read_csv(source, dtype=str, keep_default_na=False)
    features = pd.DataFrame([parse_ingredients(raw) for raw in products.ingredients])
    features.insert(0, "product_id", products.product_id)
    for column in ("ingredient_tokens", "optional_colorants"):
        features[column] = features[column].map(lambda names: json.dumps(names, ensure_ascii=False))
    features["ingredient_count"] = features.ingredient_count.astype("Int64")
    features.to_csv(destination, index=False)
    return features.parse_status.value_counts().to_dict()


if __name__ == "__main__":
    print(build_features())
