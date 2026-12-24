import type { Account } from "./Profile";
import { Verdict } from "./Verdict";
import { useEffect, useState } from "react";
import { ArrowLeft, Search, Sparkles, Check, Star } from "lucide-react";
import { Product } from "./Product";
import "./analyze.css";

type Item = {
  id: string;
  name: string;
  brand: string;
  category: string;
  price: number;
  ml: number | null;
  ingredients: string;
  tokens?: string[];
  ratings: Record<string, [number, number]>;
  source: string;
  historical?: string;
};
const skins = ["normal", "dry", "oily", "combination"];
const categories =
  "moisturizers face_serums cleansers toners sunscreens face_masks face_oils eye_treatments lip_treatments acne_treatments exfoliators mists_essences".split(
    " ",
  );
const usd = (value: number) => "$" + value.toFixed(2);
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
  const [manual, setManual] = useState(false);
  const [items, setItems] = useState<Item[]>();
  const [query, setQuery] = useState("");
  const [selected, select] = useState<Item>();
  const [result, setResult] = useState<Item>();
  const [limit, setLimit] = useState(8);
  const [total, setTotal] = useState(0);
  useEffect(() => {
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
  }, [query, limit]);
  const matches = items;
  const current = manual ? undefined : selected;
  function changeMode(next: boolean) {
    setManual(next);
    setResult(undefined);
  }
  const rating = result?.ratings[skin];
  const difference = Number(budget) - (result?.price ?? 0);
  return (
    <main className="analyze">
      <header>
        <h1>{result ? "Your analysis" : "Analyze product"}</h1>
        <button onClick={back}>
          <ArrowLeft size={16} />
          Dashboard
        </button>
      </header>
      {result && (
        <div className="analysis-result">
          <section className="result-title">
            <Product shape="serum" color="#d6a6c4" />
            <div>
              <small>
                {result.brand} · {result.source}
              </small>
              <h2>{result.name}</h2>
              <p>
                {result.category.replaceAll("_", " ")} · {usd(result.price)}{" "}
                {result.ml ? " · " + result.ml + " ml" : ""}
              </p>
            </div>
          </section>
          <section>
            <Verdict item={result} />
            {result.historical && (
              <p>
                Historical Sephora dataset label · <b>{result.historical}</b>
              </p>
            )}
          </section>
          <div className="pair">
            <section>
              <h3>Your budget · {usd(Number(budget))}</h3>
              <p>
                {difference >= 0
                  ? usd(difference) + " remaining"
                  : usd(-difference) + " over budget"}
              </p>
            </section>
            <section>
              <h3>Reviews · {skin} skin</h3>
              {rating ? (
                <p>
                  <Star size={16} /> {rating[0].toFixed(2)} / 5 · {rating[1]}{" "}
                  reviews
                </p>
              ) : (
                <p>No reviews for this skin type.</p>
              )}
            </section>
          </div>
          <details>
            <summary>Ingredients</summary>
            {result.ingredients}
          </details>
          <button className="primary" onClick={() => setResult(undefined)}>
            Edit analysis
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
                  name: read("name") || "Custom product",
                  brand: read("brand") || "Unbranded",
                  category: read("category"),
                  price: Number(read("price")),
                  ml: Number(read("ml")) || null,
                  ingredients: read("ingredients"),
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
            <legend>Skin type</legend>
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
                  {s}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            Budget · USD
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
              ? "Edit your defaults in My profile."
              : "Preferences are saved in this browser."}{" "}
            Skin type filters reviews only.
          </small>
        </section>
        <section>
          <div className="modes">
            {["Quick search", "Manual analysis"].map((name, i) => (
              <button
                type="button"
                key={name}
                aria-pressed={manual === !!i}
                onClick={() => changeMode(!!i)}
              >
                {name}
              </button>
            ))}
          </div>
          {manual ? (
            <div className="manual" key="manual">
              <div className="pair">
                <label>
                  Product name
                  <input name="name" placeholder="Optional" />
                </label>
                <label>
                  Brand
                  <input name="brand" placeholder="Optional" />
                </label>
              </div>
              <label>
                Category
                <select name="category" required defaultValue="">
                  <option value="" disabled>
                    Select category
                  </option>
                  {categories.map((c) => (
                    <option key={c} value={c}>
                      {c.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
              <div className="pair">
                <label>
                  Price · USD
                  <input
                    name="price"
                    type="number"
                    step=".01"
                    min=".01"
                    required
                  />
                </label>
                <label>
                  Volume · ml
                  <input
                    name="ml"
                    type="number"
                    step="any"
                    min=".001"
                    placeholder="Optional"
                  />
                </label>
              </div>
              <label>
                Ingredients · INCI
                <textarea
                  name="ingredients"
                  required
                  placeholder="Water, Glycerin, Squalane…"
                  rows={4}
                  onChange={(e) =>
                    e.target.setCustomValidity(
                      e.target.value.trim() ? "" : "Enter ingredients.",
                    )
                  }
                />
              </label>
            </div>
          ) : (
            <div className="quick">
              <label>
                <Search size={17} /> Product or brand
                <input
                  type="search"
                  maxLength={150}
                  placeholder="Try COSRX or The Ordinary"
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
                      {current.ml ? " · " + current.ml + " ml" : ""}
                    </small>
                  </div>
                  <button type="button" onClick={() => select(undefined)}>
                    Change
                  </button>
                </div>
              ) : (
                <>
                  <small role="status">
                    {!items
                      ? "Loading products…"
                      : total < 0
                        ? "Search data unavailable. Use manual analysis."
                        : query.trim()
                          ? total + " matches"
                          : total +
                            " products · Sephora and K-beauty · snapshot prices"}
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
                            {item.brand} · {item.source}{" "}
                            {item.ml ? " · " + item.ml + " ml" : ""}
                          </small>
                        </span>
                        <b>
                          {usd(item.price)}
                          {budget && item.price > Number(budget) && (
                            <small>Over budget</small>
                          )}
                        </b>
                      </button>
                    ))}
                    {matches?.length === limit && total > limit && (
                      <button type="button" onClick={() => setLimit(limit + 8)}>
                        Show more
                      </button>
                    )}
                  </div>
                  <button
                    className="enter"
                    type="button"
                    onClick={() => changeMode(true)}
                  >
                    Can’t find your product? Enter manually →
                  </button>
                </>
              )}
            </div>
          )}
        </section>
        <button className="primary" disabled={!manual && !current}>
          <Sparkles size={17} />
          Analyze product
        </button>
      </form>
    </main>
  );
}
