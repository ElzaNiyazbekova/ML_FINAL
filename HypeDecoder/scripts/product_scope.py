"""The user's active scope: skincare and makeup, without categorized tools or sets."""
import re

EXCLUDED_SECONDARY = {
    "Tools", "Brushes & Applicators", "Beauty Tools", "Accessories",
    "High Tech Tools", "Hair Tools", "Beauty Accessories",
}
EXCLUDED_TERTIARY = {
    "False Eyelashes", "Tweezers & Eyebrow Tools", "Sharpeners", "Eyelash Curlers",
    "Blotting Papers", "Makeup Bags & Travel Cases", "Manicure & Pedicure Tools",
}


def keep_product(product):
    return (
        product["primary_category"] in {"Skincare", "Makeup"}
        and product["secondary_category"] not in EXCLUDED_SECONDARY
        and product["tertiary_category"] not in EXCLUDED_TERTIARY
        and not re.search(r"\b(?:sets?|kits?)\b",
                          product["secondary_category"] + " " + product["tertiary_category"], re.I)
    )
