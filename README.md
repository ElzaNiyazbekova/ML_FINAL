![HypeDecoder — Decode the hype. Discover the worth.](HypeDecoder/docs/cover.svg)

<p align="center">
  <a href="https://drive.google.com/file/d/1n1P4SgpBBk8ajVZkH50ze5cuf6cCoH60/view?usp=sharing"><b>🎀 Download the dataset</b></a> ·
  <a href="HypeDecoder/README.md">Run the app</a> ·
  <a href="HypeDecoder/reports/nlp_verdict.md">Read the results</a>
</p>

## Is that viral moisturizer worth it? 🫧

You’ve seen it everywhere. The jar is cute, the reviews are glowing, and your cart is already full. **HypeDecoder** helps you decide what deserves a spot on your shelf.

- **Read between the lines.** See how often reviewers sound positive or negative about a product.
- **Peek at the formula.** Explore ingredient roles alongside the reviews, price and size.
- **Find a shelf twin.** Compare alternatives within your budget and save favorites for later.

## 🎀 Try it locally

1. Clone this repository and open the [HypeDecoder folder](HypeDecoder/).
2. [Download the data ZIP from Google Drive](https://drive.google.com/file/d/1n1P4SgpBBk8ajVZkH50ze5cuf6cCoH60/view?usp=sharing) and extract it so you have `HypeDecoder/data/labeled/products_labeled_v3.csv`. Avoid a nested `data/data/` folder.
3. On first setup, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`. Keep your existing password if you already have a database.
4. Run `docker compose up --build` from `HypeDecoder/` with Docker Compose v2.

Open [your dashboard](http://localhost:5186) or explore the [API](http://localhost:8012/docs). See the [setup guide](HypeDecoder/README.md) for data paths, training and tests.

## 🪞 Behind the verdict

A text classifier estimates whether each reviewer would recommend the product. Logistic regression combines those estimates with review volume, ingredient features, category, price and size.

| What we predicted | Historical sample | Accuracy | Macro F1 |
| --- | ---: | ---: | ---: |
| Reviewer recommendation | 755,278 reviews | 91.51% | 86.14% |
| Product verdict | 1,613 products across 12 categories | 80.35% | 78.77% |

We held out whole product families across five folds. **Worth it** and **Mixed or Overhyped** reflect a project rule based on ingredient scores, ratings and relative popularity. A verdict cannot tell you how your skin will react.

[Compare the models](HypeDecoder/reports/nlp_evaluation.csv) · [Explore the charts](HypeDecoder/reports/figures/) · [See what happened on new products](HypeDecoder/reports/new_products/fresh_product_evaluation.md)

---

<p align="center">♡ &nbsp; Niyazbekova Elza &amp; Nursultan Dastan &nbsp; ♡<br>KBTU · Machine Learning System Design · Instructor Adilet Erkin</p>
