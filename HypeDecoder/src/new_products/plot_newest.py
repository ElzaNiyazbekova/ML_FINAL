"""Report figure and table for the newest Sephora products, from saved metrics only.

    python -m src.new_products.plot_newest
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "reports/new_products/fresh_automatic_checks.csv"
FIGURE = ROOT / "reports/figures/newest_sephora_products.png"
TABLE = ROOT / "reports/figures/newest_sephora_products.md"
CUTOFF = "2022-01-01"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
METRICS = [("accuracy", "Accuracy"), ("macro_f1", "Macro F1"), ("recall_1", "Mixed or Overhyped\ncaught (recall)")]
BASELINE = "Always guess “Worth it”"
MODELS = {"v6": "v6", "no_count": "Without review count",
          "no_count_small_samples": "Without review count, trained on 10–17 reviews"}
COLORS = {BASELINE: "#b0b0b0", "v6": "#257de0", "no_count": "#f47230"}
PANELS = [("all reviews", "All reviews available"), ("10-17 reviews", "Only 10–17 reviews per product")]


def load():
    data = pd.read_csv(SOURCE)
    data = data[data.cutoff.eq(CUTOFF)].set_index(["subset", "model"])
    worth = 1 - data.share_class_1.iloc[0]
    # Guessing one class: its F1 is 2p/(1+p), the other class scores 0, and nothing is flagged.
    baseline = {"accuracy": worth, "macro_f1": worth / (1 + worth), "recall_1": 0.0}
    return data, baseline, int(data.n.iloc[0])


def draw(data, baseline, n):
    plt.rcParams.update({"font.family": ["Arial", "DejaVu Sans"], "font.size": 10, "text.color": INK})
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.7), sharey=True)
    width = 0.25
    for ax, (subset, title) in zip(axes, PANELS):
        for k, name in enumerate(COLORS):
            row = baseline if name == BASELINE else data.loc[(subset, name)]
            for i, (metric, _) in enumerate(METRICS):
                x, y = i + (k - 1) * (width + 0.02), 100 * row[metric]
                ax.bar(x, y, width, color=COLORS[name], label=(name if name == BASELINE else MODELS[name]) if i == 0 else None)
                top = y
                if metric == "accuracy" and name != BASELINE:
                    low, high = 100 * row["accuracy_low"], 100 * row["accuracy_high"]
                    ax.errorbar(x, y, [[y - low], [high - y]], color=INK, lw=1, capsize=3)
                    top = high
                ax.text(x, top + 1.5, f"{y:.1f}", ha="center", fontsize=9)
        ax.set_title(title, loc="left", fontsize=11, color=INK)
        ax.set_xticks(range(len(METRICS)), [label for _, label in METRICS])
        ax.set_ylim(0, 100)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.tick_params(length=0, colors=MUTED)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#c2c2c2")
    axes[0].set_ylabel("Score, %", color=MUTED)
    fig.suptitle(f"Results on the {n} newest Sephora products", x=0.065, y=0.98, ha="left", fontsize=13, fontweight="bold")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.057, 0.93), ncol=3, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE, dpi=300, facecolor="white")


def write_table(data, baseline, n):
    pct = lambda v: f"{100 * v:.1f}%"
    lines = ["| Reviews per product | Model | Accuracy (95% interval) | Macro F1 | Mixed or Overhyped caught |",
             "| --- | --- | ---: | ---: | ---: |",
             f"| Any | {BASELINE} | {pct(baseline['accuracy'])} | {pct(baseline['macro_f1'])} | {pct(0)} |"]
    for subset, label in [("all reviews", "All"), ("10-17 reviews", "10–17")]:
        for name, title in MODELS.items():
            r = data.loc[(subset, name)]
            lines.append(f"| {label} | {title} | {pct(r.accuracy)} ({pct(r.accuracy_low)} to {pct(r.accuracy_high)}) "
                         f"| {pct(r.macro_f1)} | {pct(r.recall_1)} |")
    v6, simple = data.loc[("all reviews", "v6")], data.loc[("10-17 reviews", "no_count")]
    few = data.loc[("10-17 reviews", "v6")]
    TABLE.write_text(f"""# Results on the newest Sephora products

![Accuracy, macro F1 and recall on the newest Sephora products]({FIGURE.name})

**Figure caption.** Performance on {n} Sephora products whose family first received a review in 2022 or later. With all reviews, v6 reaches {pct(v6.accuracy)} accuracy against {pct(baseline['accuracy'])} for always guessing Worth it. With 10–17 reviews it catches only {pct(few.recall_1)} of flagged products, while the model without review count catches {pct(simple.recall_1)}. "Flagged" means Mixed or Overhyped. Error bars on accuracy show 95% bootstrap intervals over product families.

**Why this is a fair test.** The models trained only on older products. No product family appears on both sides, and the text model never saw the new products' reviews. Reference verdicts rank each new product against older products only.

**What it does not show.** The scores measure agreement with the project's 70/30 rule, not whether a product is truly overhyped. First review date stands in for launch date. Loves and review counts come from the final snapshot, and older products' reviews written after the cutoff stay in training. This test also helped choose the model without review count, so its {pct(simple.accuracy)} is slightly optimistic. The 77 products from other shops have no reference verdicts and are shown as a demonstration only.

## Full results

{chr(10).join(lines)}

Source: `reports/new_products/fresh_automatic_checks.csv`. Rebuild with `python3 -m src.new_products.plot_newest`.
""")


if __name__ == "__main__":
    metrics = load()
    draw(*metrics)
    write_table(*metrics)
