import { t, decimal } from "./i18n";
import { Rabbit } from "lucide-react";
import "./score.css";

type Factor = { label: string; value: number };
export type PredictionDetails = {
  classes: { label: string; probability: number }[];
  threshold: number;
  ingredient_count: number;
  review_count?: number;
  negative_count?: number;
  explanation: { baseline: number; factors: Factor[] } | null;
};
type Prediction = {
  verdict: string;
  version: string;
  details?: PredictionDetails | null;
};
const percent = (p: number) => decimal(p * 100, 1) + "%";

function VerdictSummary({ details, verdict }: { details: PredictionDetails; verdict: string }) {
  const { explanation, classes } = details;
  if (!explanation || !details.review_count) return null;
  const { baseline, factors } = explanation;
  const value = (label: string) => factors.find(f => f.label === label)?.value;
  const volume = value("Review volume");
  const tone = value("Review sentiment");
  if (volume == null || tone == null) return null;

  // Review features are standardized. Zeroing their terms sets them to training means.
  const other = factors.filter(f => !["Review volume", "Review sentiment"].includes(f.label));
  const logit = baseline + other.reduce((sum, f) => sum + f.value, 0);
  const index = classes.findIndex(c => c.label === verdict);
  if (index < 0) return null;
  const reference = 1 / (1 + Math.exp(index === 1 ? -logit : logit));
  const reasons = [
    { value: volume, text: t("Number of reviews") },
    { value: tone, text: t("Review tone and differences of opinion") },
    { value: value("Price, size and formula"), text: t("Price, size and formula") },
    { value: value("Ingredient groups by category"), text: t("Ingredient groups in this product category") },
    { value: value("Ingredient names"), text: t("Ingredient names") },
    { value: value("Product category"), text: t("Product category") },
  ].filter((r): r is { value: number; text: string } =>
    r.value != null && Math.abs(r.value) >= 0.001,
  )
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value)).slice(0, 4);

  return (
    <section className="verdict-summary">
      <strong><Rabbit aria-hidden="true" size={21} />{t("Why this verdict?")}</strong>
      <p>{t("With average review volume and sentiment, the model would give “{label}” {before}. With this product’s reviews, it gives {after}.", {
        label: t(verdict), before: percent(reference), after: percent(classes[index].probability),
      })}</p>
      <ul>
        {reasons.map(({ value, text }) => (
          <li key={text} className={value < 0 ? "mint" : "rose"}>
            <span>{text}</span>
            <b>{t("Favors “{label}”", { label: t(classes[value > 0 ? 1 : 0].label) })}</b>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Score({ result }: { result: Prediction }) {
  const { verdict, version, details } = result;
  if (!details)
    return (
      <div>
        <h3>{t(verdict)}</h3>
        <small>
          {t("Model")} {version}{" "}
          {t("· No breakdown recorded for this analysis.")}{" "}
        </small>
      </div>
    );
  const { classes, explanation, ingredient_count, threshold } = details;
  const contributions = explanation
    ? [
        { label: "Model starting point", value: explanation.baseline },
        ...explanation.factors,
      ]
    : [];
  const scale = Math.max(0.001, ...contributions.map((f) => Math.abs(f.value)));
  return (
    <div className="score">
      <div className="score-heading" role="status">
        <small>
          {t("Model")} {version} ·{" "}
          {t("Ingredients: {n}", { n: ingredient_count })}
        </small>
        <h3>{t(verdict)}</h3>
      </div>
      <div className="score-bar" aria-hidden="true">
        {classes.map((c) => (
          <span key={c.label} style={{ width: 100 * c.probability + "%" }} />
        ))}
      </div>
      <div className="score-labels">
        {classes.map((c) => (
          <div key={c.label}>
            <b>{percent(c.probability)}</b>
            {t(c.label)}
          </div>
        ))}
      </div>
      <small>
        {t(
          "Model probabilities estimate the two labels. They do not measure effectiveness or skin compatibility.",
        )}{" "}
      </small>
      {details.review_count && details.negative_count != null && (
        <div className="why">
          <strong>{t("Reviews analyzed: {n}", { n: details.review_count })}</strong>
          <p>{t("Positive reviews")} · {percent(1 - details.negative_count / details.review_count)}
            {" · "}{t("Negative reviews")} · {percent(details.negative_count / details.review_count)}</p>
        </div>
      )}
      {version === "v6" && <VerdictSummary details={details} verdict={verdict} />}
      {explanation && (
        <details className="why">
          <summary>{t("What influenced this result?")}</summary>
          <small>
            {t(
              "Longer bars show a stronger push toward the label on that side.",
            )}{" "}
          </small>
          <div className="directions">
            <b>← {t(classes[0].label)}</b>
            <b>{t(classes[1].label)} →</b>
          </div>
          {contributions.map(({ label, value }) => {
            const positive = value > 0;
            return (
              <div className="factor" key={label}>
                <span>{t(label)}</span>
                <div
                  className="meter"
                  aria-label={
                    value === 0
                      ? t("No effect")
                      : t("Toward") + " " + t(classes[Number(positive)].label)
                  }
                >
                  <i
                    className={positive ? "right" : "left"}
                    style={{ width: (50 * Math.abs(value)) / scale + "%" }}
                  />
                </div>
                <span>
                  {value > 0 ? "+" : ""}
                  {decimal(value, 3)}
                </span>
              </div>
            );
          })}
          <small>
            {t(
              "Log-odds for “{label}”: {value}. The model converts this sum to a probability and applies a {threshold} cutoff.",
              {
                label: t(classes[1].label),
                value: decimal(
                  contributions.reduce((sum, f) => sum + f.value, 0),
                  3,
                ),
                threshold: percent(threshold),
              },
            )}
          </small>
          {explanation.factors.some((f) => f.label.includes("imputed")) && (
            <small>
              {t("Missing volume and unit price use training medians.")}
            </small>
          )}
        </details>
      )}
    </div>
  );
}
