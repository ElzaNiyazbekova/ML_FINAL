"""Keep the selected cosmetic products and their reviews; preserve CSV columns."""
import argparse
import csv
import json
import os
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from product_scope import keep_product

ROOT = Path(__file__).resolve().parents[1]


def filter_dataset(root, apply=False):
    processed = root / "data/processed"
    source = processed / "product_info.csv"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        products = list(reader)
    selected = [row for row in products if keep_product(row)]
    ids = {row["product_id"] for row in selected}
    categories = Counter(row["primary_category"] for row in selected)
    expected = {"Skincare": 2140, "Makeup": 1952}
    if categories != expected or len(ids) != 4092:
        raise ValueError(f"Expected 4092 unique products in {expected}; found {dict(categories)}, {len(ids)} IDs")
    review_files = sorted(processed.glob("reviews_*.csv"))
    if not review_files:
        raise ValueError("No reviews_*.csv files found")
    report = {"products_before": len(products), "products_after": len(selected),
              "categories": dict(categories), "reviews": {}, "applied": apply}
    reviewed_ids = set()
    staged = []

    def stage_csv(path, fieldnames, rows):
        fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=processed)
        staged.append((Path(name), path))
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    try:
        if apply:
            stage_csv(source, fields, selected)
        for path in review_files:
            counts = Counter()
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                if "product_id" not in reader.fieldnames:
                    raise ValueError(f"Missing product_id: {path}")

                def kept_reviews():
                    for row in reader:
                        counts["before"] += 1
                        if row["product_id"] in ids:
                            counts["after"] += 1
                            reviewed_ids.add(row["product_id"])
                            yield row

                if apply:
                    stage_csv(path, reader.fieldnames, kept_reviews())
                else:
                    for _ in kept_reviews():
                        pass
            report["reviews"][path.name] = {"before": counts["before"], "after": counts["after"],
                                             "removed": counts["before"] - counts["after"]}
            print(path.name, report["reviews"][path.name], flush=True)
        report["reviews_before"] = sum(v["before"] for v in report["reviews"].values())
        report["reviews_after"] = sum(v["after"] for v in report["reviews"].values())
        report["products_with_reviews"] = len(reviewed_ids)
        report["products_without_reviews"] = len(ids - reviewed_ids)
        report["note"] = "Filtered by product_id only. Review text, columns and duplicate rows are preserved. Ingredients and prices are not refreshed."
        if apply:
            # Keep rich refresh metadata if a working JSONL already exists.
            jsonl = processed / "products.jsonl"
            existing = {}
            if jsonl.exists():
                existing = {row["product_id"]: row for line in jsonl.open(encoding="utf-8")
                            if (row := json.loads(line))}
            fd, name = tempfile.mkstemp(prefix=".products.", suffix=".tmp", dir=processed)
            staged.append((Path(name), jsonl))
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                for row in selected:
                    stream.write(json.dumps(existing.get(row["product_id"], row), ensure_ascii=False) + "\n")
            # Originals live outside the working dataset, in the existing raw folder.
            backup_dir = root / "data/raw"
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backups = []
            for temporary, destination in staged:
                if destination.exists():
                    backup = backup_dir / f"before-filter-{stamp}-{destination.name}"
                    shutil.copy2(destination, backup)
                    backups.append(str(backup.relative_to(root)))
            report["backups"] = backups
            for temporary, destination in staged:
                temporary.replace(destination)
            (processed / "dataset-filter-summary.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return report
    finally:
        for temporary, _ in staged:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Replace working files after backing up originals")
    args = parser.parse_args()
    print(json.dumps(filter_dataset(ROOT, args.apply), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
