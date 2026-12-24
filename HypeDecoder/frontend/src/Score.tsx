import { t, decimal } from "./i18n";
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
      {explanation && (
        <details className="why" open>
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
