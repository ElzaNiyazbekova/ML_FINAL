import Analyze from "./Analyze";
import { useRef, useState, useEffect } from "react";
import {
  LayoutDashboard,
  Sparkles,
  Heart,
  History,
  ChartNoAxesColumn,
  ArrowRight,
  Info,
  X,
  Flower2,
  ArrowUpRight,
} from "lucide-react";
import { Product, type Shape } from "./Product";

type RecordItem = {
  id: number;
  product: { name: string; brand: string; functional_category: string };
  saved: boolean;
  version: string;
  verdict: string;
  created: string;
};
function appearance({ product }: RecordItem): [string, string, Shape, string] {
  const category = product.functional_category;
  const [shape, color]: [Shape, string] =
    category === "moisturizers"
      ? ["cream", "#bbb3ce"]
      : category === "face_serums"
        ? ["serum", "#efa978"]
        : ["toner", "#93beb1"];
  return [product.name, product.brand, shape, color];
}
const navigation = [
  ["Dashboard", LayoutDashboard],
  ["Analyze", Sparkles],
  ["History", History],
  ["Wishlist", Heart],
  ["Insights", ChartNoAxesColumn],
  ["About model", Info],
] as const;
type Section = (typeof navigation)[number][0];

function Stats({ samples }: { samples: RecordItem[] }) {
  const worth = samples.filter((item) => item.verdict === "Worth it").length;
  return (
    <div className="stats">
      <div>
        <strong>{samples.length}</strong>Products analyzed
      </div>
      {[worth, samples.length - worth].map((count, index) => {
        const percent = Math.round((100 * count) / (samples.length || 1));
        return (
          <div key={index}>
            <span
              className="ring"
              style={{
                background:
                  "conic-gradient(" +
                  (index ? "#ffb7c2" : "#a1e0cc") +
                  " " +
                  percent +
                  "%, #ffffff26 0)",
              }}
            >
              <b>{percent}%</b>
            </span>
            {index ? "Mixed or Overhyped" : "Worth it"}
          </div>
        );
      })}
    </div>
  );
}

export default function Dashboard() {
  const [samples, setSamples] = useState<RecordItem[]>([]);
  const [error, setError] = useState("");
  const saved = samples.filter((r) => r.saved);
  const [section, setSection] = useState<Section>("Dashboard");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (section === "Analyze") return;
    const controller = new AbortController();
    fetch("/api/history", { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        setSamples(data);
        setError("");
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("History unavailable. Check the API connection.");
      });
    return () => controller.abort();
  }, [section]);
  async function toggle(item: RecordItem) {
    try {
      const response = await fetch("/api/wishlist/" + item.id, {
        method: item.saved ? "DELETE" : "PUT",
      });
      if (!response.ok) throw Error();
      setSamples((rows) =>
        rows.map((r) => (r.id === item.id ? { ...r, saved: !item.saved } : r)),
      );
      setError("");
    } catch {
      setError("Could not update wishlist.");
    }
  }
  function open(name: Section) {
    setSection(name);
    if (name === "Dashboard") window.scrollTo(0, 0);
    else if (name === "Analyze") window.scrollTo(0, 0);
    else dialog.current?.showModal();
  }
  function row(item: RecordItem) {
    const [name, brand, shape, color] = appearance(item);
    const worth = item.verdict === "Worth it";
    const liked = item.saved;
    return (
      <div key={item.id} className="row">
        <span className="thumb" style={{ background: color + "40" }}>
          <Product shape={shape} color={color} />
        </span>
        <div className="flex-1">
          <b>{name}</b>
          <small>
            {brand} · {item.version} ·{" "}
            {new Date(item.created).toLocaleDateString()}
          </small>
        </div>
        <span className={worth ? "good" : "bad"}>{item.verdict}</span>
        <button
          aria-label={"Save " + name}
          aria-pressed={liked}
          onClick={() => toggle(item)}
        >
          <Heart size={18} fill={liked ? "currentColor" : "none"} />
        </button>
      </div>
    );
  }
  return (
    <div className="shell">
      <aside>
        <div className="logo">
          <Flower2 />
          HypeDecoder
        </div>
        <div className="profile">
          <span>S</span>
          <b>
            Saniya<small>Personal space</small>
          </b>
        </div>
        <nav>
          {navigation.map(([label, Icon]) => (
            <button
              key={label}
              onClick={() => open(label)}
              aria-current={
                label === (section === "Analyze" ? "Analyze" : "Dashboard")
                  ? "page"
                  : undefined
              }
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
        </nav>
      </aside>
      {section === "Analyze" ? (
        <Analyze back={() => open("Dashboard")} />
      ) : (
        <main>
          <header>
            <h1>Hello, Saniya!</h1>
            <span>Guest history</span>
          </header>
          {error && <p role="alert">{error}</p>}
          <div className="layout">
            <section className="hero">
              <div className="art" aria-hidden="true">
                <Product shape="toner" color="#e69eaf" />
                <Product shape="serum" color="#c5a3d6" />
                <Product shape="cream" color="#eed2ad" />
                <Sparkles />
              </div>
              <h2>
                Is it worth
                <br />
                the <i>hype?</i>
              </h2>
              <button onClick={() => open("Analyze")}>
                Analyze product <ArrowRight size={17} />
              </button>
            </section>
            <section className="summary">
              <h3>My insights</h3>
              <Stats samples={samples} />
            </section>
            <section>
              <header>
                <h3>Recent analyses</h3>
                <button onClick={() => open("History")}>
                  See all <ArrowUpRight size={16} />
                </button>
              </header>
              {samples.length ? (
                samples.slice(0, 3).map(row)
              ) : (
                <p className="mt-4">
                  Analyze a product to see your results here.
                </p>
              )}
            </section>
            <section className="wishlist">
              <header>
                <h3>My wishlist · {saved.length}</h3>
                <button onClick={() => open("Wishlist")}>
                  View all <ArrowUpRight size={16} />
                </button>
              </header>
              <div className="cards">
                {saved.slice(0, 3).map((i) => {
                  const [name, brand, shape, color] = appearance(i);
                  return (
                    <button
                      key={i.id}
                      style={{ background: color + "38" }}
                      onClick={() => open("Wishlist")}
                    >
                      <Product shape={shape} color={color} />
                      <span>
                        <small>{brand}</small>
                        {name}
                      </span>
                    </button>
                  );
                })}
              </div>
              {!saved.length && <p>Tap a heart to save a product here.</p>}
            </section>
          </div>
        </main>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="title"
        onClose={() => setSection("Dashboard")}
      >
        <header>
          <h3 id="title">{section}</h3>
          <button aria-label="Close" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </header>
        {section === "History" &&
          (samples.length ? samples.map(row) : "No analyses yet.")}
        {section === "Wishlist" &&
          (saved.length ? saved.map(row) : "No saved products yet.")}
        {section === "Insights" && <Stats samples={samples} />}
        {section === "About model" && (
          <p>
            Each result shows the model version used. The v3.2 labels are Worth
            it and Mixed or Overhyped. Skin type and budget do not affect the
            model verdict.
          </p>
        )}
      </dialog>
    </div>
  );
}
