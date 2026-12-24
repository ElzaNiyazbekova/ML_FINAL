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
        setMessage(data.verdict + " · " + data.version);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setMessage("Prediction service unavailable.");
      });
    return () => controller.abort();
  }, [item]);
  return <p role="status">{message}</p>;
}
