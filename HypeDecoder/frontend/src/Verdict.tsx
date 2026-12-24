import { Bunny, celebrate } from "./Bunny";
import { Heart } from "lucide-react";
import { Score, type PredictionDetails } from "./Score";
import { useState, useEffect } from "react";

type Input = {
  name: string;
  brand: string;
  ingredients: string;
  tokens?: string[];
  category: string;
  price: number;
  ml: number | null;
};

export function Verdict({ item }: { item: Input }) {
  const [message, setMessage] = useState("Analyzing ingredients…");
  const [result, setResult] = useState<{
    id: number;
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
    fetch("/api/predict", {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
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
    return () => controller.abort();
  }, [item]);
  if (!result)
    return (
      <div className="thinking" role="status">
        <Bunny />
        {message}
      </div>
    );
  return (
    <>
      <Score result={result} />
      <button
        className="save-result"
        aria-pressed={saved}
        disabled={pending}
        onClick={save}
      >
        <Heart size={17} fill={saved ? "currentColor" : "none"} />
        {saved ? "Saved to wishlist" : "Add to wishlist"}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
