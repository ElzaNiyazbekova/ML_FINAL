import { t, money, decimal, displayName, locale } from "./i18n";
import type { Account } from "./Profile";
import { Verdict } from "./Verdict";
import { useEffect, useState } from "react";
import { ArrowLeft, Search, Sparkles, Check, Star } from "lucide-react";
import { Product } from "./Product";
import "./analyze.css";

function sephoraId(input: string) {
  try {
    const url = new URL(input.trim());
    if (!/^https?:$/.test(url.protocol) || url.username || url.password || url.port ||
        !/^(www\.|m\.)?sephora\.com$/.test(url.hostname)) return;
    return url.pathname.match(/^\/(?:ca\/(?:en|fr)\/)?product\/(?:[^/]+-)?(P\d{1,12})\/?$/i)?.[1].toUpperCase();
  } catch {
    return undefined;
  }
}

type Archive = {
  id: string; name: string; brand: string; price: string; ml: string;
  category: string; ingredients: string; count: number;
};

type Item = {
  archiveId?: string;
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
  if (form === "one") return t("{n} product · Sephora", { n });
  if (form === "few") return t("{n} items · Sephora", { n });
  return t("{n} products · Sephora", { n });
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
  const [mode, setMode] = useState(0);
  const [lookup, setLookup] = useState("");
  const [found, setFound] = useState<Archive[]>();
  const [match, setMatch] = useState<Archive>();
  const [archiveError, setArchiveError] = useState(false);
  const manual = mode === 2;
  useEffect(() => {
    if (!manual || match || lookup.trim().length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const q = sephoraId(lookup) ?? lookup.trim();
        const r = await fetch("/api/review-archive?q=" + encodeURIComponent(q), { signal: controller.signal });
        if (!r.ok) throw Error();
        const items = await r.json();
        if (!controller.signal.aborted) setFound(items);
      } catch {
        if (!controller.signal.aborted) setArchiveError(true);
      }
    }, 300);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [manual, lookup, match]);
  function searchReviews(text: string) {
    setLookup(text);
    setFound(undefined);
    setArchiveError(false);
    setMatch(undefined);
  }
  const byLink = mode === 1;
  const [items, setItems] = useState<Item[]>();
  const [query, setQuery] = useState("");
  const productId = byLink ? sephoraId(query) : undefined;
  const [selected, select] = useState<Item>();
  const [result, setResult] = useState<Item>();
  const [limit, setLimit] = useState(8);
  const [total, setTotal] = useState(0);
  useEffect(() => {
    if (manual || (byLink && !productId)) return;
    const controller = new AbortController();
    if (limit === 8) setItems(undefined);
    const timer = setTimeout(() => {
      fetch(
        "/api/products?" +
          new URLSearchParams({
            ...(productId ? { product_id: productId } : { q: query }),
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
          if (controller.signal.aborted) return;
          if (productId) select(data.items[0]);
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
  }, [query, limit, productId, byLink, manual]);
  const matches = items;
  const current = manual ? undefined : selected;
  function changeMode(next: number) {
    if (next === mode) return;
    if (next === 2) searchReviews(productId ?? query);
    setMode(next);
    select(undefined);
    setItems(undefined);
    setQuery("");
    setLimit(8);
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
                  archiveId: match?.id,
                  name: read("name") || "Custom product",
                  brand: read("brand") || "Unbranded",
                  category: read("category"),
                  price: Number(read("price")),
                  ml: Number(read("ml")) || null,
                  ingredients: read("ingredients"),
                  reviews: match ? undefined : read("reviews").split("\n").map(line => line.trim()).filter(Boolean),
                  source: "Manual entry",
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
            {["Quick search", "By link", "Manual analysis"].map((name, i) => (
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
            <div className="manual" key="manual">
              <div className="quick">
                <label>{t("Find reviews outside the catalog")}
                  <input type="search" value={lookup} maxLength={4096}
                    placeholder={t("Product, brand or Sephora link")}
                    onChange={e => searchReviews(e.target.value)} />
                </label>
                {match ? <small role="status">{t("Archive selected · {n} reviews. Check the formula and category.", { n: match.count })}</small>
                  : lookup.trim().length >= 2 && (
                    <div className="matches">
                      {archiveError ? t("Search data unavailable. Use manual analysis.")
                        : !found ? t("Loading products…")
                        : !found.length ? t("No archived reviews found. Add your own below.")
                        : found.map(row => <button key={row.id} type="button" onClick={() => setMatch(row)}>
                            <span>{row.name}<small>{row.brand} · {row.id}</small></span>
                            <b>{t("Reviews: {n}", { n: row.count })}</b>
                          </button>)}
                    </div>
                  )}
              </div>
              <div className="manual" key={match?.id ?? "custom"}>
              <div className="pair">
                <label>
                  {t("Product name")}{" "}
                  <input name="name" defaultValue={match?.name} readOnly={!!match} placeholder={t("Optional")} />
                </label>
                <label>
                  {t("Brand")}{" "}
                  <input name="brand" defaultValue={match?.brand} readOnly={!!match} placeholder={t("Optional")} />
                </label>
              </div>
              <label>
                {t("Category")}{" "}
                <select name="category" required defaultValue={match?.category ?? ""}>
                  <option value="" disabled>
                    {t("Select category")}{" "}
                  </option>
                  {categories.map((c) => (
                    <option key={c} value={c} disabled={!!match?.category && match.category !== c}>
                      {t(c.replaceAll("_", " "))}
                    </option>
                  ))}
                </select>
              </label>
              <div className="pair">
                <label>
                  {t("Price · USD")}{" "}
                  <input
                    name="price" defaultValue={match?.price}
                    type="number"
                    step=".01"
                    min=".01"
                    required
                  />
                </label>
                <label>
                  {t("Volume · ml")}{" "}
                  <input
                    name="ml" defaultValue={match?.ml}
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
                  name="ingredients" defaultValue={match?.ingredients}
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
              {!match && <label>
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
                {byLink ? t("Sephora product link") : t("Product or brand")}{" "}
                <input
                  type="search"
                  maxLength={byLink ? 4096 : 150}
                  placeholder={byLink ? "https://www.sephora.com/product/…" : t("Try COSRX or The Ordinary")}
                  value={query}
                  onChange={(e) => {
                    setItems(undefined);
                    setQuery(e.target.value);
                    select(undefined);
                    setLimit(8);
                  }}
                />
              </label>
              {byLink && <small>{t("We use saved reviews and prices. Check the product and size before analysis.")}</small>}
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
                  <button type="button" onClick={() => { select(undefined); if (byLink) setQuery(""); }}>
                    {t("Change")}{" "}
                  </button>
                </div>
              ) : byLink ? (
                <small role="status">
                  {!query.trim() ? "" : !productId ? t("Paste a full Sephora product URL with a P number.")
                    : !items ? t("Loading products…")
                    : total < 0 ? t("Search data unavailable. Use manual analysis.")
                    : t("This product is missing from our snapshot. Try another link or enter it manually.")}
                  {productId && total === 0 && items && <button type="button" className="enter" onClick={() => changeMode(2)}>{t("Find reviews outside the catalog")}</button>}
                </small>
              ) : (
                <>
                  <small role="status">
                    {!items
                      ? t("Loading products…")
                      : total < 0
                        ? t("Search data unavailable. Use manual analysis.")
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
                          {item.name}
                          <small>
                            {!item.review_count && <>{t("Too few reviews")} · </>}{item.brand} · {item.source}{" "}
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
                    onClick={() => changeMode(2)}
                  >
                    {t("Can’t find your product? Enter manually →")}{" "}
                  </button>
                </>
              )}
            </div>
          )}
        </section>
        <button className="primary" disabled={!manual && !current?.review_count}>
          <Sparkles size={17} />
          {t("Analyze product")}{" "}
        </button>
      </form>
    </main>
  );
}
