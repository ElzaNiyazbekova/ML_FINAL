"""Blind labelling sheets for the fresh products, and the comparison once people fill them in.

    python -m archive.human_labelling.label_fresh --make      # write two sheets, never overwrites
    python -m archive.human_labelling.label_fresh --compare   # agreement between people and with the models
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score

from src.new_products.train_fresh import PRODUCTS, REVIEWS, SCORES
from src.models.train_v4 import ROOT

FOLDER = Path(__file__).resolve().parent
FILES = [FOLDER / "reviewer_1.xlsx", FOLDER / "reviewer_2.xlsx"]
CHOICES = ["Worth it", "Mixed", "Overhyped", "Can't tell"]
COLUMNS = [("ID", 14), ("Brand", 16), ("Product", 38), ("Category", 16), ("Price, USD", 10),
           ("Size", 12), ("Reviews listed by the shop", 14), ("Ingredients", 60),
           ("Read the reviews", 16), ("YOUR VERDICT", 16), ("How sure? 1-3", 12), ("Why? (optional)", 40)]
GUIDE = [
    "How to label",
    "Fill in the yellow columns on the Products tab. The other columns are for reading only.",
    "For each product, read its reviews and ingredients. Then look at how many reviews the shop lists, which shows how popular it is.",
    "Question: is the product as good as its popularity suggests?",
    "Worth it: it looks better than its popularity suggests.",
    "Mixed: its quality and popularity roughly match.",
    "Overhyped: it is more popular than its quality deserves.",
    "Can't tell: the information is missing, contradictory or not readable to you.",
    "How sure: 1 = guess, 2 = fairly sure, 3 = sure.",
    "Work alone. Do not discuss products with the other reviewer until both sheets are finished.",
    "Do not open the model's results or the fresh product report before you finish.",
    "Some star ratings may not match their text. If they conflict, trust the text and say so in the last column.",
]


def put(cell, value):
    if isinstance(value, str):
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32000]
        cell.data_type = "s"  # review text starting with "=" must stay text
    elif value is not None and not pd.isna(value):
        cell.value = value
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def header(sheet, columns):
    for i, (name, width) in enumerate(columns, 1):
        cell = sheet.cell(1, i, name)
        cell.font, cell.alignment = Font(bold=True), Alignment(wrap_text=True, vertical="top")
        sheet.column_dimensions[cell.column_letter].width = width


def make():
    if any(f.exists() for f in FILES):
        raise SystemExit("Labelling sheets already exist. Move them first so no labels are lost.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    ids = pd.read_csv(SCORES, dtype={"product_id": str}).product_id
    products = pd.read_csv(PRODUCTS, dtype={"product_id": str}).set_index("product_id").loc[ids]
    reviews = pd.read_csv(REVIEWS, dtype={"product_id": str}).dropna(subset=["review_text"])
    yellow = PatternFill("solid", fgColor="FFF2CC")
    for seed, path in enumerate(FILES, 1):
        book = Workbook()
        guide = book.active
        guide.title = "Read first"
        guide.column_dimensions["A"].width = 110
        for i, line in enumerate(GUIDE, 1):
            put(guide.cell(i, 1), line)
        guide["A1"].font = Font(bold=True, size=14)
        sheet, texts = book.create_sheet("Products"), book.create_sheet("Reviews")
        header(sheet, COLUMNS)
        header(texts, [("ID", 14), ("Product", 38), ("Stars", 8), ("Date", 12), ("Review", 110)])
        line = 2
        # Each reviewer sees a different order, so tiredness affects different products.
        for i, item in enumerate(products.sample(frac=1, random_state=seed).itertuples(), 2):
            for j, value in enumerate([item.Index, item.brand_name, item.product_name,
                                       item.functional_category.replace("_", " "), item.price_usd,
                                       item.size, item.review_count, item.ingredients.strip("[]'\"")], 1):
                put(sheet.cell(i, j), value)
            link = sheet.cell(i, 9, "Open reviews")
            link.hyperlink = Hyperlink(ref=link.coordinate, location=f"Reviews!A{line}")
            link.font = Font(color="0563C1", underline="single")
            for j in (10, 11, 12):
                put(sheet.cell(i, j), None)
                sheet.cell(i, j).fill = yellow
            sheet.row_dimensions[i].height = 90
            for r in reviews[reviews.product_id.eq(item.Index)].itertuples():
                for j, value in enumerate([item.Index, item.product_name, r.rating,
                                           r.submission_time, r.review_text], 1):
                    put(texts.cell(line, j), value)
                line += 1
        last = len(products) + 1
        for column, options in (("J", CHOICES), ("K", ["1", "2", "3"])):
            rule = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
            rule.showErrorMessage = True
            sheet.add_data_validation(rule)
            rule.add(f"{column}2:{column}{last}")
        sheet.freeze_panes, texts.freeze_panes = "D2", "A2"
        book.active = 0
        book.save(path)
        print(path, len(products), "products", line - 2, "reviews")


def read(path):
    rows = load_workbook(path, read_only=True)["Products"].iter_rows(min_row=2, max_col=10, values_only=True)
    labels = pd.Series({str(r[0]): r[9] for r in rows if r[0]})
    unknown = set(labels.dropna()) - set(CHOICES)
    if unknown:
        raise SystemExit(f"{path.name}: unexpected verdicts {sorted(map(str, unknown))}")
    if labels.isna().any():
        raise SystemExit(f"{path.name}: {labels.isna().sum()} of {len(labels)} products still have no verdict.")
    return labels


def compare():
    people = pd.concat([read(f) for f in FILES], axis=1, keys=["one", "two"])
    model = pd.read_csv(SCORES, dtype={"product_id": str}).set_index("product_id")
    if set(people.index) != set(model.index):
        raise SystemExit("The sheets and the scored products differ.")
    both = people[people.ne("Can't tell").all(axis=1)]
    print(f"Both gave a verdict: {len(both)} of {len(people)}")
    if both.empty:
        return
    print(f"People agree, three classes: {both.one.eq(both.two).mean():.1%}, "
          f"kappa {cohen_kappa_score(both.one, both.two):.2f}")
    # The models merge Mixed and Overhyped, so people are merged the same way.
    flags = both.ne("Worth it").astype(int)
    print(f"People agree, two classes: {flags.one.eq(flags.two).mean():.1%}, "
          f"kappa {cohen_kappa_score(flags.one, flags.two):.2f}")
    truth = flags.one[flags.one.eq(flags.two)]
    if truth.empty:
        return
    print(f"Reference = {len(truth)} products where both agree, {truth.mean():.1%} flagged. "
          f"Always guessing the commoner class scores {max(truth.mean(), 1 - truth.mean()):.1%}")
    guesses = {"no-count model": model.pred_code, "v6": model.v6_estimate.ne("Worth it").astype(int)}
    rng = np.random.default_rng(42)
    for name, guess in guesses.items():
        g, t = guess.loc[truth.index].to_numpy(), truth.to_numpy()
        boot = [np.mean((g == t)[rng.integers(0, len(t), len(t))]) for _ in range(5000)]
        low, high = np.percentile(boot, [2.5, 97.5])
        print(f"{name}: accuracy {accuracy_score(t, g):.1%} (95% interval {low:.1%} to {high:.1%}), "
              f"macro F1 {f1_score(t, g, average='macro', zero_division=0):.1%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--make", action="store_true")
    action.add_argument("--compare", action="store_true")
    make() if parser.parse_args().make else compare()
