import { createPortal } from "react-dom";
import { Bunny } from "./Bunny";
import { t, money, decimal, displayName, locale } from "./i18n";
import type { Account } from "./Profile";
import { Verdict } from "./Verdict";
import { useEffect, useState } from "react";
import { ArrowLeft, Search, Sparkles, Check, Star } from "lucide-react";
import { Product } from "./Product";
import "./analyze.css";

type Imported = {
  suggested?: string;
  name: string; brand: string; price: number; ml?: number;
  ingredients: string; category?: string; token: string; count: number;
};
type Item = {
  importToken?: string;
  id: string;
  name: string;
  brand: string;
  category: string;
  price: number;
  ml: number | null;
  ingredients: string;
  tokens?: string[];
  review_count?: number;
  reviews?: string[];
  ratings: Record<string, [number, number]>;
  source: string;
};
const skins = ["normal", "dry", "oily", "combination"];
const categories =
  "moisturizers face_serums cleansers toners sunscreens face_masks face_oils eye_treatments lip_treatments acne_treatments exfoliators mists_essences".split(
    " ",
  );
const usd = money;
function productCount(total: number) {
  const n = total.toLocaleString(locale, { useGrouping: true });
  const form = new Intl.PluralRules(locale).select(total);
  if (form === "one") return t("{n} product", { n });
  if (form === "few") return t("{n} items", { n });
  return t("{n} products", { n });
}
function usePreference(key: string, initial: string, personal: boolean) {
  const [value, set] = useState(() =>
    personal ? initial : (localStorage.getItem("hype." + key) ?? initial),
  );
  return [
    value,
    (next: string) => {
      set(next);
      if (!personal) localStorage.setItem("hype." + key, next);
    },
  ] as const;
}

export default function Analyze({
  back,
  account,
}: {
  back: () => void;
  account: Account | null;
}) {
  const [skin, setSkin] = usePreference("skin", account?.skin ?? "", !!account);
  const [budget, setBudget] = usePreference(
    "budget",
    String(account?.budget ?? 50),
    !!account,
  );
  const [link, setLink] = useState("");
  const [live, setLive] = useState<Imported>();
  const [progress, setProgress] = useState({ loaded: 0, total: 0 });
  const percent = progress.total ? Math.floor(100 * progress.loaded / progress.total) : 0;
  const caption = progress.total
    ? t("Reviews loaded: {n} of {total}", { n: progress.loaded, total: progress.total })
    : t("Loading product and reviews…");
  const [minimized, setMinimized] = useState(false);
  const [loading, setLoading] = useState(false);
  const [issue, setIssue] = useState("");
  async function loadLink() {
    setProgress({ loaded: 0, total: 0 });
    setMinimized(false);
    setLoading(true);
    setIssue("");
    try {
      const response = await fetch("/api/import/sephora?stream=true", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: link.trim() }),
      });
      if (!response.ok || !response.body) throw Error();
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "";
      let finishAt = 0;
      while (true) {
        const { value, done } = await reader.read();
        if (done) throw Error();
        pending += value;
        const lines = pending.split("\n");
        pending = lines.pop()!;
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.detail) {
            setIssue(event.detail);
            return;
          }
          if (event.result) {
            const delay = finishAt - performance.now();
            if (delay > 0) await new Promise(resolve => setTimeout(resolve, delay));
            setLive(event.result);
            return;
          }
          if (event.loaded === event.total) finishAt = performance.now() + 600;
          setProgress({ loaded: event.loaded, total: event.total });
        }
      }
    } catch {
      setIssue("Could not import product.");
    } finally {
      setLoading(false);
    }
  }
  const [mode, setMode] = useState(0);
  const manual = mode !== 0;
  useEffect(() => {
    if (!manual || !link.trim() || live || issue) return;
    const timer = setTimeout(loadLink, 550);
    return () => clearTimeout(timer);
  }, [manual, link, live, issue]);
  const [items, setItems] = useState<Item[]>();
  const [query, setQuery] = useState("");
  const [selected, select] = useState<Item>();
  const [result, setResult] = useState<Item>();
  const [limit, setLimit] = useState(8);
  const [total, setTotal] = useState(0);
  useEffect(() => {
    if (manual || result) return;
    const controller = new AbortController();
    if (limit === 8) setItems(undefined);
    const timer = setTimeout(() => {
      fetch(
        "/api/products?" +
          new URLSearchParams({
            q: query,
            limit: "8",
            offset: String(limit - 8),
          }),
        { signal: controller.signal },
      )
        .then((r) => {
          if (!r.ok) throw Error();
          return r.json();
        })
        .then((data) => {
          setItems((prev) =>
            limit === 8 ? data.items : [...(prev || []), ...data.items],
          );
          setTotal(data.total);
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setItems([]);
            setTotal(-1);
          }
        });
    }, 180);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, limit, manual, result]);
  const matches = items;
  const current = manual ? undefined : selected;
  function changeMode(next: number) {
    if (loading || mode === next) return;
    setMode(next);
    setLive(undefined);
    setIssue("");
    setLink("");
    setResult(undefined);
  }
  const rating = result?.ratings[skin];
  const difference = Number(budget) - (result?.price ?? 0);
  return (
    <main className="analyze">
      <header>
        <h1>{result ? t("Your analysis") : t("Analyze product")}</h1>
        <button onClick={back}>
          <ArrowLeft size={16} />
          {t("Dashboard")}{" "}
        </button>
      </header>
      {result && (
        <div className="analysis-result">
          <section className="result-title">
            <Product shape="serum" color="#d6a6c4" />
            <div>
              <small>
                {displayName(result.brand)} · {t(result.source)}
              </small>
              <h2>{displayName(result.name)}</h2>
              <p>
                {t(result.category.replaceAll("_", " "))} · {usd(result.price)}{" "}
                {result.ml ? " · " + result.ml + " " + t("ml") : ""}
              </p>
              {!manual && <small>{t("Prices may vary.")}</small>}
            </div>
          </section>
          <section>
            <Verdict item={result} skin={skin} budget={Number(budget)} />
          </section>
          <div className="pair">
            <section>
              <h3>
                {t("Your budget ·")} {usd(Number(budget))}
              </h3>
              <p>
                {difference >= 0
                  ? t("Remaining") + " · " + usd(difference)
                  : t("Over budget") + " · " + usd(-difference)}
              </p>
            </section>
            <section>
              <h3>
                {t("Reviews ·")} {t(skin)}
              </h3>
              {rating ? (
                <p>
                  <Star size={16} /> {decimal(rating[0], 2)} / 5 ·{" "}
                  {t("Reviews: {n}", { n: rating[1] })}
                </p>
              ) : (
                <p>{t("No reviews for this skin type.")}</p>
              )}
            </section>
          </div>
          <details>
            <summary>{t("Ingredients")}</summary>
            {result.ingredients}
          </details>
          <button className="primary" onClick={() => setResult(undefined)}>
            {t("Edit analysis")}{" "}
          </button>
        </div>
      )}
      <form
        hidden={!!result}
        onSubmit={(e) => {
          e.preventDefault();
          const fields = new FormData(e.currentTarget);
          const read = (key: string) => String(fields.get(key) ?? "").trim();
          if (manual && !read("ingredients")) {
            e.currentTarget.querySelector("textarea")?.focus();
            return;
          }
          setResult(
            manual
              ? {
                  id: "manual",
                  importToken: live?.token,
                  name: read("name") || "Custom product",
                  brand: read("brand") || "Unbranded",
                  category: read("category"),
                  price: Number(read("price")),
                  ml: Number(read("ml")) || null,
                  ingredients: read("ingredients"),
                  reviews: live ? undefined : read("reviews").split("\n").map(line => line.trim()).filter(Boolean),
                  source: live ? "Sephora" : "New product",
                  ratings: {},
                }
              : selected,
          );
          window.scrollTo(0, 0);
        }}
      >
        <section className="preferences">
          <fieldset>
            <legend>{t("Skin type")}</legend>
            <div>
              {skins.map((s) => (
                <label key={s}>
                  <input
                    type="radio"
                    name="skin"
                    value={s}
                    checked={s === skin}
                    onChange={() => setSkin(s)}
                    required
                  />
                  {t(s)}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            {t("Budget · USD")}{" "}
            <input
              type="number"
              min="0"
              step=".01"
              value={budget}
              required
              onChange={(e) => setBudget(e.target.value)}
            />
          </label>
          <small>
            {account
              ? t("Edit your defaults in My profile.")
              : t("Preferences are saved in this browser.")}{" "}
            {t("Skin type helps filter reviews and rank alternatives.")}{" "}
          </small>
        </section>
        <section>
          <div className="modes">
            {["Quick search", "Decode a new product"].map((name, i) => (
              <button
                type="button"
                key={name}
                aria-pressed={mode === i}
                onClick={() => changeMode(i)}
              >
                {t(name)}
              </button>
            ))}
          </div>
          {manual ? (
            <div className="manual" key={mode}>
              <label>{t("Sephora US link (optional)")}
                <input type="text" inputMode="url" disabled={loading} maxLength={4096}
                  placeholder="https://www.sephora.com/product/…" value={link}
                  onChange={e => { setLink(e.target.value); setLive(undefined); setIssue(""); }} />
              </label>
              <small>{t("Paste a link to fill in the details and reviews, or complete the fields below.")}</small>
              {loading && (minimized ? (
                <button type="button" className="save-result" onClick={() => setMinimized(false)}>
                  {caption} · {percent}%
                </button>
              ) : createPortal(
                <div className="import-overlay">
                  <div className="import-loader">
                    <button type="button" aria-label={t("Minimize")} onClick={() => setMinimized(true)}>−</button>
                    <div className="bunny-path" role="progressbar" aria-label={caption}
                      aria-valuenow={progress.total ? percent : undefined}>
                      <div className="bunny-fill" style={{ width: percent + "%" }} />
                      <div className="bunny-position" style={{ left: percent + "%" }}>
                        <div className="import-spin" aria-hidden="true"><Bunny hug /></div>
                      </div>
                    </div>
                    <b className="import-percent">{percent}%</b>
                    <strong role="status">{caption}</strong>
                  </div>
                </div>,
                document.body,
              ))}
              {issue && <button type="button" className="save-result" onClick={loadLink}>{t("Load product and reviews")}</button>}
              {issue && <small role="alert">{t(issue)}</small>}
              {live && <small role="status">{t("Reviews analyzed: {n}", { n: live.count })} · {live.category} · {t("Check the ingredient list and choose the category.")}</small>}
              <div className="manual" key={live?.token ?? "custom"}>
              <div className="pair">
                <label>
                  {t("Product name")}{" "}
                  <input name="name" defaultValue={live?.name} readOnly={!!live} placeholder={t("Optional")} />
                </label>
                <label>
                  {t("Brand")}{" "}
                  <input name="brand" defaultValue={live?.brand} readOnly={!!live} placeholder={t("Optional")} />
                </label>
              </div>
              <label>
                {t("Category")}{" "}
                <select name="category" required defaultValue={live?.suggested ?? ""}>
                  <option value="" disabled>
                    {t("Select category")}{" "}
                  </option>
                  {categories.map((c) => (
                    <option key={c} value={c}>
                      {t(c.replaceAll("_", " "))}
                    </option>
                  ))}
                </select>
              </label>
              <div className="pair">
                <label>
                  {t("Price · USD")}{" "}
                  <input
                    name="price" defaultValue={live?.price}
                    type="number"
                    step=".01"
                    min=".01"
                    required
                  />
                </label>
                <label>
                  {t("Volume · ml")}{" "}
                  <input
                    name="ml" defaultValue={live?.ml ?? ""}
                    type="number"
                    step="any"
                    min=".001"
                    placeholder={t("Optional")}
                  />
                </label>
              </div>
              <label>
                {t("Ingredients · INCI")}{" "}
                <textarea
                  name="ingredients" defaultValue={live?.ingredients}
                  required
                  placeholder="Water, Glycerin, Squalane…"
                  rows={4}
                  onChange={(e) =>
                    e.target.setCustomValidity(
                      e.target.value.trim() ? "" : t("Enter ingredients."),
                    )
                  }
                />
              </label>
              {!live && <label>
                {t("English reviews")}
                <small>{t("Paste 10 to 100 reviews, one per line. Review texts are not saved.")}</small>
                <textarea name="reviews" required rows={6} onChange={e => {
                  const lines = e.target.value.split("\n").map(line => line.trim()).filter(Boolean);
                  e.target.setCustomValidity(lines.length >= 10 && lines.length <= 100 && lines.every(line => line.length <= 5000)
                    ? "" : t("Enter 10 to 100 reviews, up to 5,000 characters each."));
                }} />
              </label>}
              </div>
            </div>
          ) : (
            <div className="quick">
              <label>
                <Search size={17} />
                {t("Product or brand")}{" "}
                <input
                  type="search"
                  maxLength={150}
                  placeholder={t("Try COSRX or The Ordinary")}
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    select(undefined);
                    setLimit(8);
                  }}
                />
              </label>
              {current ? (
                <div className="chosen">
                  <Check size={18} />
                  <div>
                    <b>{current.name}</b>
                    <small>
                      {current.brand} · {usd(current.price)}{" "}
                      {current.ml ? " · " + current.ml + " " + t("ml") : ""}
                    </small>
                    <small>{t("Prices may vary.")}</small>
                    <small>{current.review_count ? t("Reviews analyzed: {n}", { n: current.review_count }) : t("A verdict requires at least 10 usable English reviews.")}</small>
                  </div>
                  <button type="button" onClick={() => select(undefined)}>
                    {t("Change")}{" "}
                  </button>
                </div>
              ) : (
                <>
                  <small role="status">
                    {!items
                      ? t("Loading products…")
                      : total < 0
                        ? t("Search unavailable. Try Decode a new product.")
                        : query.trim()
                          ? t("Matches: {n}", { n: total })
                          : productCount(total)}
                  </small>
                  <div className="matches">
                    {matches?.slice(0, limit).map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => select(item)}
                      >
                        <span>
                          {displayName(item.name)}
                          <small>
                            {!item.review_count && <>{t("Too few reviews")} · </>}{displayName(item.brand)} · {t(item.source)}{" "}
                            {item.ml ? " · " + item.ml + " " + t("ml") : ""}
                          </small>
                        </span>
                        <b>
                          {usd(item.price)}
                          {budget && item.price > Number(budget) && (
                            <small>{t("Over budget")}</small>
                          )}
                        </b>
                      </button>
                    ))}
                    {matches?.length === limit && total > limit && (
                      <button type="button" onClick={() => setLimit(limit + 8)}>
                        {t("Show more")}{" "}
                      </button>
                    )}
                  </div>
                  <button
                    className="enter"
                    type="button"
                    onClick={() => changeMode(1)}
                  >
                    {t("Can’t find it? Decode a new product →")}{" "}
                  </button>
                </>
              )}
            </div>
          )}
        </section>
        <button className="primary" disabled={loading || (manual && !!link.trim() && !live && !issue) || (!manual && !current?.review_count)}>
          <Sparkles size={17} />
          {t("Analyze product")}{" "}
        </button>
      </form>
    </main>
  );
}
