import { Alternatives } from "./Alternatives";
import { t } from "./i18n";
import { Bunny, celebrate } from "./Bunny";
import "./decoding.css";
import { Heart, Sparkles, Star } from "lucide-react";
import { Score, type PredictionDetails } from "./Score";
import { useState, useEffect } from "react";

type Input = {
  id: string;
  reviews?: string[];
  importToken?: string;
  name: string;
  brand: string;
  ingredients: string;
  tokens?: string[];
  category: string;
  price: number;
  ml: number | null;
};

export function Verdict({ item, skin, budget }: { item: Input; skin: string; budget: number }) {
  const [message, setMessage] = useState("");
  const [phase, setPhase] = useState(0);
  const [result, setResult] = useState<{
    id: number;
    catalog_status?: "added" | "updated";
    version: string;
    verdict: string;
    details: PredictionDetails;
  }>();
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    if (!result) return;
    setPending(true);
    try {
      const r = await fetch("/api/wishlist/" + result.id, {
        method: saved ? "DELETE" : "PUT",
      });
      if (!r.ok) throw Error();
      if (!saved) celebrate();
      setSaved(!saved);
      setError("");
    } catch {
      setError("Could not update wishlist. Try again.");
    } finally {
      setPending(false);
    }
  }
  useEffect(() => {
    const controller = new AbortController();
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const timers = reduced
      ? []
      : [1000, 2000, 3000, 3600].map((ms, i) =>
          window.setTimeout(() => setPhase(i + 1), ms),
        );
    if (reduced) setPhase(4);
    fetch("/api/predict", {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        product_id: item.id === "manual" ? undefined : item.id,
        reviews: item.reviews,
        import_token: item.importToken,
        name: item.name,
        brand: item.brand,
        ingredients: item.ingredients,
        tokens: item.tokens,
        functional_category: item.category,
        price_usd: item.price,
        size_ml: item.ml,
      }),
    })
      .then(async (response) => {
        const data = await response.json();
        if (controller.signal.aborted) return;
        if (!response.ok) {
          setMessage(
            typeof data.detail === "string"
              ? data.detail
              : "Please check the product details.",
          );
          return;
        }
        setResult(data);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setMessage("Prediction service unavailable.");
      });
    return () => {
      controller.abort();
      timers.forEach((timer) => clearTimeout(timer));
    };
  }, [item]);
  if (message) return <p role="alert">{t(message)}</p>;
  if (!result || phase < 4) {
    const ready = phase >= 3 && !!result;
    const label = ready
      ? "Your beauty verdict is ready!"
      : ([
          "Reading your ingredients…",
          "Exploring the formula…",
          "Decoding the hype…",
        ][phase] ?? "Waiting for your verdict…");
    return (
      <div
        className={
          "decoding " + (ready ? "ready" : phase >= 3 ? "waiting" : "")
        }
      >
        <div className="bunny-stage" aria-hidden="true">
          <Bunny hug={phase >= 2} />
          {phase >= 1 && (
            <>
              <Star className="spark" />
              <Sparkles className="spark" />
            </>
          )}
        </div>
        <h3 role="status">{t(label)}</h3>
        <div className="decode-track" aria-hidden="true">
          <span />
        </div>
      </div>
    );
  }
  return (
    <>
      {result.catalog_status && (
        <span className="catalog-status" role="status">
          ✓ {result.catalog_status === "added" ? t("Added to catalog") : t("Updated in catalog")}
        </span>
      )}
      <Score result={result} />
      <button
        className="save-result"
        aria-pressed={saved}
        disabled={pending}
        onClick={save}
      >
        <Heart size={17} fill={saved ? "currentColor" : "none"} />
        {saved ? t("Saved to wishlist") : t("Add to wishlist")}
      </button>
      <Alternatives id={result.id} details={result.details} item={item} skin={skin} budget={budget} />
      {error && <p role="alert">{t(error)}</p>}
    </>
  );
}
