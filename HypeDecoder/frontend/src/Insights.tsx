import { t, locale, money, displayName } from "./i18n";
import { useRef, useState } from "react";
import { ArrowRight, X } from "lucide-react";
import { analytics, groups, type Group } from "./analytics";
import type { RecordItem } from "./records";
import "./insights.css";

type Inspect = (group: Group) => void;
const color = (label: string) => (label === "Worth it" ? "#70b39c" : "#cf819c");
const price = money;

function Breakdown({
  title,
  data,
  inspect,
}: {
  title: string;
  data: Group[];
  inspect: Inspect;
}) {
  const [more, setMore] = useState(false);
  return (
    <section>
      <header>
        <h3>{title}</h3>
        {data.length > 5 && (
          <button onClick={() => setMore(!more)}>
            {more ? t("Top 5") : t("See all")}
          </button>
        )}
      </header>
      <small>{t("Number of analyses")}</small>
      <div className="ranking">
        {data.slice(0, more ? data.length : 5).map((g) => (
          <button key={g.label} onClick={() => inspect(g)}>
            <span>
              {title === t("Categories") ? t(g.label) : displayName(g.label)}
            </span>
            <b>{g.rows.length}</b>
            <i>
              <span
                style={{
                  width: (100 * g.rows.length) / data[0].rows.length + "%",
                }}
              />
            </i>
          </button>
        ))}
      </div>
    </section>
  );
}

function Activity({ data, inspect }: { data: Group[]; inspect: Inspect }) {
  const peak = Math.max(...data.map((g) => g.rows.length));
  const points = data.map((g, i) => ({
    x: data.length === 1 ? 50 : (100 * i) / (data.length - 1),
    y: 100 - (100 * g.rows.length) / peak,
    ...g,
  }));
  const [focus, setFocus] = useState(points.length - 1);
  const point = points[focus] ?? points[points.length - 1];
  const line = points.map((p) => p.x + "," + p.y).join(" ");
  return (
    <section className="activity">
      <h3>{t("Analysis activity")}</h3>
      <small aria-live="polite">
        {point.label} · {t("Analyses: {n}", { n: point.rows.length })}
      </small>
      <div className="trend">
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
        >
          {points.length > 1 && (
            <polygon points={"0,100 " + line + " 100,100"} fill="#dcc1d370" />
          )}
          <polyline
            points={line}
            fill="none"
            stroke="#875c80"
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {points.map((p, i) => (
          <button
            key={i}
            style={{ left: p.x + "%", top: p.y + "%" }}
            aria-label={
              p.label + ", " + t("Analyses: {n}", { n: p.rows.length })
            }
            className={focus === i ? "active" : ""}
            onMouseEnter={() => setFocus(i)}
            onFocus={() => setFocus(i)}
            onClick={() => {
              setFocus(i);
              if (p.rows.length) inspect(p);
            }}
          />
        ))}
      </div>
      <div className="axis">
        {points.length > 1 && <small>{points[0].label.split(" – ")[0]}</small>}
        <small>{points.at(-1)!.label.split(" – ").at(-1)}</small>
      </div>
    </section>
  );
}

function Prices({ data, inspect }: { data: Group[]; inspect: Inspect }) {
  const max = Math.max(
    1,
    ...data.flatMap((g) => g.rows.map((r) => r.product.price_usd)),
  );
  const top = Math.ceil(max / 10) * 10;
  return (
    <section className="prices">
      <h3>{t("Price by verdict")}</h3>
      <small>
        {t(
          "Each dot groups nearby prices. Select it to see exact amounts.",
        )}{" "}
      </small>
      {data.map((g) => (
        <div key={g.label}>
          <b>{t(g.label)}</b>
          <div className="track">
            {groups(g.rows, (r) =>
              String(Math.round((20 * r.product.price_usd) / top)),
            ).map((bucket) => {
              const label =
                t(g.label) +
                " · " +
                bucket.rows.length +
                " · " +
                [
                  ...new Set(
                    bucket.rows.map((r) => price(r.product.price_usd)),
                  ),
                ].join(", ");
              return (
                <button
                  key={bucket.label}
                  title={label}
                  aria-label={label}
                  style={{
                    left: Number(bucket.label) * 5 + "%",
                    background: color(g.label),
                  }}
                  onClick={() => inspect({ label: g.label, rows: bucket.rows })}
                >
                  {bucket.rows.length > 1 ? bucket.rows.length : ""}
                </button>
              );
            })}
          </div>
        </div>
      ))}
      <div className="axis">
        {[0, 0.25, 0.5, 0.75, 1].map((n) => (
          <small key={n}>${n * top}</small>
        ))}
      </div>
    </section>
  );
}

export function Insights({
  rows,
  error,
  analyze,
}: {
  rows: RecordItem[];
  error: string;
  analyze: () => void;
}) {
  const [days, setDays] = useState(7);
  const [version, setVersion] = useState("");
  const [detail, setDetail] = useState<Group>();
  const dialog = useRef<HTMLDialogElement>(null);
  const { filtered, activity, verdicts, categories, brands } = analytics(
    rows,
    days,
    version,
    new Date(),
    locale,
  );
  const inspect = (g: Group) => {
    setDetail(g);
    dialog.current?.showModal();
  };
  const percent = (g: Group) => (100 * g.rows.length) / filtered.length;
  let start = 0;
  const stops = verdicts
    .map((g) => {
      const from = start;
      start += percent(g);
      return color(g.label) + " " + from + "% " + start + "%";
    })
    .join(",");
  return (
    <main className="insights">
      <header>
        <h1>{t("My beauty stats")}</h1>
        <button onClick={analyze}>
          {t("Analyze product")} <ArrowRight size={16} />
        </button>
      </header>
      <div className="period">
        {[7, 30, 0].map((n) => (
          <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>
            {n ? t(n + " days") : t("All time")}
          </button>
        ))}
        <select
          aria-label={t("Model version")}
          value={version}
          onChange={(e) => setVersion(e.target.value)}
        >
          <option value="">{t("All models")}</option>
          {[...new Set(rows.map((r) => r.version))].map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </div>
      {error ? (
        <p role="alert">{t(error)}</p>
      ) : !filtered.length ? (
        <section className="empty">
          <h3>
            {rows.length
              ? t("No analyses for these filters")
              : t("Your insights start with one analysis")}
          </h3>
          {rows.length ? (
            <button
              onClick={() => {
                setDays(0);
                setVersion("");
              }}
            >
              {t("Show all analyses")}{" "}
            </button>
          ) : (
            <button onClick={analyze}>
              {t("Analyze your first product")} <ArrowRight size={16} />
            </button>
          )}
        </section>
      ) : (
        <>
          <div className="plots">
            <section>
              <h3>{t("Verdict breakdown")}</h3>
              <small>{t("Includes repeat analyses")}</small>
              <div className="donut-wrap">
                <button
                  className="donut"
                  style={{ background: "conic-gradient(" + stops + ")" }}
                  onClick={() =>
                    inspect({ label: "All analyses", rows: filtered })
                  }
                >
                  <span>
                    <b>{filtered.length}</b>
                    {t("Analyses")}{" "}
                  </span>
                </button>
                <div>
                  {verdicts.map((g) => (
                    <button
                      className="legend"
                      key={g.label}
                      onClick={() => inspect(g)}
                    >
                      <i style={{ background: color(g.label) }} />
                      <span>
                        {t(g.label)}
                        <b>
                          {g.rows.length} · {Math.round(percent(g))}%
                        </b>
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </section>
            <Activity
              key={[days, version, filtered.length, activity.length].join(":")}
              data={activity}
              inspect={inspect}
            />
            <Breakdown
              title={t("Categories")}
              data={categories}
              inspect={inspect}
            />
            <Breakdown title={t("Brands")} data={brands} inspect={inspect} />
            <Prices data={verdicts} inspect={inspect} />
          </div>
          <small className="hint">
            {t(
              "Select a chart item to explore its results. Counts reflect your own analyses.",
            )}{" "}
          </small>
        </>
      )}
      <dialog ref={dialog} aria-labelledby="insight-label">
        <header>
          <h3 id="insight-label">{t(detail?.label ?? "")}</h3>
          <button
            aria-label={t("Close")}
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
        </header>
        {detail?.rows.map((r) => (
          <div key={r.id} className="insight-row">
            <strong>{displayName(r.product.name)}</strong>
            <small>
              {displayName(r.product.brand)} · {price(r.product.price_usd)} ·{" "}
              {new Date(r.created).toLocaleDateString(locale)}
            </small>
            {t(r.verdict)} · {r.version}
          </div>
        ))}
      </dialog>
    </main>
  );
}
