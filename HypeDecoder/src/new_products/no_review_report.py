"""Write the Excel workbook and the Markdown report for no_review_products."""
import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.new_products.ingredient_functions import FUNCTIONS, KEY_FUNCTIONS


def table(frame):
    clean = frame.astype(str).map(lambda v: v.replace("|", "/"))
    lines = ["| " + " | ".join(clean.columns) + " |", "|" + " --- |" * len(clean.columns)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in clean.itertuples(index=False)])


def pct(value):
    return f"{100 * value:.0f}%"


def write_workbook(path, summary, ingredients, similar):
    notes = pd.DataFrame({"How to read this file": [
        f"{len(summary)} external products with fewer than 10 collected reviews. None of them gets a verdict.",
        "Products: one row each, with the main ingredients by function and the closest Sephora product.",
        "Ingredients: every ingredient in label order and what it is normally used for.",
        "Similar products: up to three Sephora products in the same category with overlapping ingredients.",
        "The verdict belongs to the Sephora product, never to the new product.",
        "Overlap is shared ingredients divided by all ingredients in both products. Close is 0.30 or more, partial is 0.20 to 0.29.",
        "Ingredient names do not show amounts, so they cannot show how well a product works.",
        "Source: 'project' is the project's own dictionary, 'project+added' is a project entry changed for display, 'added' is new, 'pattern' is guessed from the name.",
    ]})
    sheets = {"Read me": notes, "Products": summary, "Ingredients": ingredients, "Similar products": similar}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame = frame.rename(columns=lambda c: c if " " in c else c.replace("_", " ").capitalize())
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            widest = 110 if name == "Read me" else 50
            for i, column in enumerate(frame.columns, 1):
                longest = max(frame[column].astype(str).str.len().quantile(0.9), len(column))
                sheet.column_dimensions[get_column_letter(i)].width = min(longest + 2, widest)
                cell = sheet.cell(1, i)
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="E8E3F3")
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            if name != "Read me":
                sheet.freeze_panes = "D2" if name != "Ingredients" else "A2"
                sheet.auto_filter.ref = sheet.dimensions


def verdict_test(check):
    """How often the closest Sephora formula has the same verdict, compared with chance."""
    rows = []
    for scope, label in (("any", "Closest formula, any brand"), ("other", "Closest formula, other brand")):
        for cut_label, cut in (("all", 0), ("overlap 0.20+", 0.20), ("overlap 0.30+", 0.30)):
            part = check[check.scope.eq(scope) & check.overlap.ge(cut)]
            rows.append({"Comparison": label, "Overlap": cut_label, "Sephora products": len(part),
                         "Same verdict": pct(part.same.mean()), "Expected by chance": pct(part.chance.mean())})
    return pd.DataFrame(rows)


def function_table(summary, ingredients):
    """Number of products with each main function, and its most common ingredients."""
    rows = ingredients.assign(function=ingredients.functions.str.split("; ")).explode("function")
    sunscreens = summary.product_id[summary.functional_category.eq("sunscreens")]
    rows = rows[rows.function.isin(KEY_FUNCTIONS)
                & (rows.function.ne("uv_filter") | rows.product_id.isin(sunscreens))]
    reach = rows.groupby("function").product_id.nunique().sort_values(ascending=False)
    return pd.DataFrame([{
        "Function": function.replace("_", " "), "Meaning": FUNCTIONS[function], "Products": count,
        "Most common": ", ".join(rows.ingredient[rows.function.eq(function)].value_counts().index[:3]),
    } for function, count in reach.items()])


def write_report(path, external, summary, ingredients, similar, check, pairs, catalog_size):
    n = len(summary)
    status = external.status.value_counts()
    category = external.groupby("functional_category").no_verdict.agg(["size", "sum"]).reset_index()
    category.columns = ["Category", "Products", "Not enough reviews"]
    category = category.sort_values("Not enough reviews", ascending=False)

    sources = ingredients.source.value_counts(normalize=True)
    levels = summary.match_level.value_counts()
    close, partial, nothing = (levels.get(k, 0) for k in ("close", "partial", "no similar product found"))
    top = similar[similar["rank"].eq(1)]
    verdicts = top.sephora_verdict.value_counts()
    examples = top.nlargest(12, "overlap")
    example_table = pd.DataFrame({
        "New product (no verdict)": examples.brand_name + " " + examples.product_name,
        "Closest Sephora product": examples.sephora_brand + " " + examples.sephora_product,
        "Overlap": examples.overlap.map("{:.2f}".format), "Shared": examples.shared_count,
        "Verdict of the Sephora product": examples.sephora_verdict})
    sunscreens = summary[summary.functional_category.eq("sunscreens")]
    no_filter = sunscreens.key_ingredients.str.startswith("no UV filter").sum()

    path.write_text(f"""# Products without enough reviews

{n} of the 500 external products have fewer than 10 collected reviews. The system gives none of them a verdict. Instead it shows what their ingredients do and which Sephora products have a similar formula.

| Part | Coverage |
| --- | --- |
| Ingredient analysis | {summary.ingredients_explained.gt(0).sum()} of {n} products, {pct(1 - sources.get("unknown", 0))} of ingredient entries explained |
| Similar Sephora product found | {n - nothing} of {n} products ({close} close, {partial} partial) |
| No similar product found | {nothing} of {n} products |
| Own verdict | 0 of {n} products |

## Review coverage

{table(pd.DataFrame({"Status": status.index, "Products": status.values}))}

10 reviews is the minimum the project already uses for a v6 prediction. "Under another listing" means that the same product, sometimes in another size, was collected separately and has at least 10 reviews there. Those {status["Reviews collected under another listing"]} pairs were matched by hand from the brand and name, and are left out of the {n}. Medicube Triple Collagen Toner 4.0 and Cream 4.0 and beplain Chamomile pH-Balanced Lotion resemble reviewed products too, but may be different versions, so they stay in.

{table(category)}

## Ingredient analysis

Every external product has an ingredient list. The table counts products with at least one ingredient of each kind. UV filters are counted only in sunscreens, because elsewhere they are mostly pigments or stabilisers.

{table(function_table(summary, ingredients))}

{pct(sources.get("project", 0))} of ingredient entries were explained by the project's own dictionary, {pct(sources.get("project+added", 0))} by project entries whose function was changed for display, {pct(sources.get("added", 0))} by names added for this analysis, {pct(sources.get("pattern", 0))} by the form of the name (for example "seed oil") and {pct(sources.get("unknown", 0))} were not recognised. The added and changed entries come from general cosmetic-chemistry knowledge and were not checked one by one against a published source. An example of a change is citric acid, shown as a pH adjuster instead of an exfoliant. The project's own dictionary file was not edited.

{no_filter} of the {len(sunscreens)} sunscreens have no UV filter in the shop's ingredient list. A sunscreen needs one, so those lists are probably incomplete, and their analysis and matches are less reliable. Other lists may have gaps that are harder to notice.

An ingredient list shows what is in a product, not how much. It cannot show that a product works.

## Similar Sephora products

Each product was compared with the Sephora products in its category ({catalog_size:,} in total). Overlap is the number of shared ingredients divided by all ingredients in both products. The verdict comes from the project's 70/30 reference rule and **belongs to the Sephora product, not to the new one**.

- **Close (0.30 or more):** {close} products.
- **Partial (0.20 to 0.29):** {partial} products.
- **No similar product found (under 0.20):** {nothing} products.

Two random Sephora products in the same category have a median overlap of {np.median(pairs):.2f}, and {pct((pairs >= 0.20).mean())} of pairs reach 0.20. The cutoffs were chosen by looking at these overlaps, so they are a reasonable convention and not a proven boundary. Even the best match shares less than half of the combined ingredients: the highest overlap is {similar.overlap.max():.2f}.

Verdicts of the closest Sephora products: {", ".join(f"{k} {v}" for k, v in verdicts.items())}. This is not a forecast for the new products.

Twelve highest overlaps:

{table(example_table)}

## Can the similar product's verdict be passed on?

No. This was tested on Sephora products, where the verdicts are known:

{table(verdict_test(check))}

Between different brands, which is the situation for nearly all new products, the closest formula has the same verdict only slightly more often than chance. The result is stronger when products of the same brand are allowed. So a similar formula is useful as a comparison, but it does not tell us whether the new product is worth it.

## Files

Run `python3 -m src.new_products.no_review_products` from the HypeDecoder folder to rebuild everything.

- `data/new_products/no_reviews/no_review_products.xlsx`: all results in one workbook
- `data/new_products/no_reviews/no_review_products.csv`: one row per product
- `data/new_products/no_reviews/no_review_ingredients.csv`: every ingredient and its function
- `data/new_products/no_reviews/no_review_similar.csv`: up to 3 Sephora matches per product
- `data/new_products/no_reviews/no_review_coverage.csv`: review status of all 500 products

No model was trained or run, and the website, API and saved models were not changed.
""", encoding="utf-8")
