import { useEffect, useState } from "react";
import { ArrowLeftRight, Sparkles } from "lucide-react";
import { decimal, displayName, money, t } from "./i18n";
import type { PredictionDetails } from "./Score";
import "./alternatives.css";

type Item = { name: string; brand: string; price: number; ml?: number | null };
type Choice = Item & {
  id: string; worth: number | null; reviews: number | null; positive: number | null;
  rating: number | null; overlap: number; shared: string[]; count: number;
};
type ResponseData = { choices: Choice[]; rating: number | null };
type Props = {
  id: number; item: Item; details: PredictionDetails;
  skin?: string; budget?: number;
};
const percent = (n: number) => decimal(n * 100, 1) + "%";
const volume = (i: Item) => i.ml ? decimal(i.ml, 1) + " " + t("ml") : "—";
const unit = (i: Item) => i.ml ? money(i.price / i.ml) : "—";
const stars = (n: number | null) => n == null ? "—" : decimal(n, 1) + "/5";

export function Alternatives({ id, item, details, skin, budget }: Props) {
  const [open, setOpen] = useState(false);
  const [limit, setLimit] = useState(true);
  const [data, setData] = useState<ResponseData>();
  const [failed, setFailed] = useState(false);
  const [index, setIndex] = useState(0);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const params = new URLSearchParams();
    if (skin) params.set("skin", skin);
    if (limit && budget != null) params.set("budget", String(budget));
    setData(undefined);
    setFailed(false);
    setIndex(0);
    fetch("/api/history/" + id + "/alternatives?" + params, { signal: controller.signal })
      .then(r => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [id, skin, budget, limit, open, retry]);

  const pick = data?.choices[index];
  const delta = pick ? Math.round((item.price - pick.price) * 100) / 100 : 0;
  return (
    <div className="swaps">
      <button className="swap-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        <ArrowLeftRight size={17} /> {open ? t("Hide comparison") : t("Find alternatives")}
      </button>
      {open && <div className="swap-panel">
        <strong><Sparkles size={16} /> {t("Alternatives by formula")}</strong>
        <p>{t("Same category, ranked by shared ingredients. Similarity does not guarantee the same effect.")}</p>
        {budget != null && <label>
          <input type="checkbox" checked={limit} onChange={e => setLimit(e.target.checked)} />
          {t("Within my budget · {price}", { price: money(budget) })}
        </label>}
        {failed ? <button onClick={() => setRetry(retry + 1)}>{t("Could not load alternatives. Retry")}</button>
          : !data ? <p role="status">{t("Comparing formulas…")}</p>
          : !pick ? <p role="status">{limit && budget != null
            ? t("No matches within budget. Uncheck the limit to see other prices.")
            : t("No suitable alternatives in this category yet.")}</p>
          : <>
            <div className="swap-options">
              {data.choices.map((c, i) => (
                <button key={c.id} aria-pressed={i === index} onClick={() => setIndex(i)}>
                  <span className={c.worth == null ? "swap-limited" : "swap-rated"}>
                    {c.worth == null ? t("Similar formula, few reviews") : t("Worth it")}
                  </span>
                  <b>{c.brand}</b><span>{c.name}</span><strong>{money(c.price)}</strong>
                </button>
              ))}
            </div>
            <div className="swap-summary" aria-live="polite">
              <b>{delta === 0 ? t("Same price") : t(delta > 0 ? "Save {price}" : "{price} more",
                { price: money(Math.abs(delta)) })}</b>
              <span>{t("Ingredient overlap · {n}", { n: percent(pick.overlap) })}</span>
            </div>
            {pick.worth == null && <p role="status">{t("Too few reviews for a verdict. Compare the ingredients and price.")}</p>}
            <table className={pick.worth == null ? "unrated" : undefined}>
              <thead><tr><th></th><th>{t("Your product")}</th><th>{t("Alternative")}</th></tr></thead>
              <tbody>
                <tr><th>{t("Product")}</th><td>{displayName(item.brand)} · {displayName(item.name)}</td><td>{pick.brand} · {pick.name}</td></tr>
                <tr><th>{t("Price")}</th><td>{money(item.price)}</td><td>{money(pick.price)}</td></tr>
                <tr><th>{t("Volume")}</th><td>{volume(item)}</td><td>{volume(pick)}</td></tr>
                <tr><th>{t("Price per ml")}</th><td>{unit(item)}</td><td>{unit(pick)}</td></tr>
                <tr><th>{t("Worth it")}</th><td>{percent(details.classes[0].probability)}</td><td>{pick.worth == null ? t("No verdict") : percent(pick.worth)}</td></tr>
                <tr><th>{t("Review volume")}</th><td>{details.review_count}</td><td>{pick.reviews ?? "< 10"}</td></tr>
                <tr><th>{t("Positive reviews")}</th><td>{details.review_count && details.negative_count != null
                  ? percent(1 - details.negative_count / details.review_count) : "—"}</td><td>{pick.positive == null ? "—" : percent(pick.positive)}</td></tr>
                {skin && <tr><th>★ · {t(skin)}</th><td>{stars(data.rating)}</td><td>{stars(pick.rating)}</td></tr>}
                <tr><th>{t("Ingredients")}</th><td>{details.ingredient_count}</td><td>{pick.count}</td></tr>
              </tbody>
            </table>
            <small>{t("Skin ratings appear from 10 reviews. Prices and availability reflect the dataset.")}</small>
            <details>
              <summary>{t("Shared ingredients · {n}", { n: pick.shared.length })}</summary>
              <p>{pick.shared.join(", ")}</p>
            </details>
          </>}
      </div>}
    </div>
  );
}
