import Analyze from "./Analyze";
import { useRef, useState } from "react";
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

const samples: [string, string, Shape, string, boolean][] = [
  ["Glow Serum", "Beauty of Joseon", "serum", "#efa978", true],
  ["Barrier Restore Cream", "Rhode", "cream", "#bbb3ce", false],
  ["Milky Toner", "Byoma", "toner", "#efa3b4", true],
  ["Water Bank Cream", "Laneige", "cream", "#91bcdb", true],
  ["Hydrating Serum", "The Ordinary", "serum", "#d1d6ad", false],
  ["Heartleaf Toner", "Anua", "toner", "#93beb1", true],
];
const navigation = [
  ["Dashboard", LayoutDashboard],
  ["Analyze", Sparkles],
  ["History", History],
  ["Wishlist", Heart],
  ["Insights", ChartNoAxesColumn],
  ["About model", Info],
] as const;
type Section = (typeof navigation)[number][0];

function Stats() {
  const worth = samples.filter((item) => item[4]).length;
  return (
    <div className="stats">
      <div>
        <strong>{samples.length}</strong>Products analyzed
      </div>
      {[worth, samples.length - worth].map((count, index) => {
        const percent = Math.round((100 * count) / samples.length);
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
            {index ? "Overhyped" : "Worth it"}
          </div>
        );
      })}
    </div>
  );
}

export default function Dashboard() {
  const [saved, setSaved] = useState([0, 1, 3]);
  const [section, setSection] = useState<Section>("Dashboard");
  const dialog = useRef<HTMLDialogElement>(null);
  function open(name: Section) {
    setSection(name);
    if (name === "Dashboard") window.scrollTo(0, 0);
    else if (name === "Analyze") window.scrollTo(0, 0);
    else dialog.current?.showModal();
  }
  function row(index: number) {
    const [name, brand, shape, color, worth] = samples[index];
    const liked = saved.includes(index);
    return (
      <div key={name} className="row">
        <span className="thumb" style={{ background: color + "40" }}>
          <Product shape={shape} color={color} />
        </span>
        <div className="flex-1">
          <b>{name}</b>
          <small>{brand}</small>
        </div>
        <span className={worth ? "good" : "bad"}>
          {worth ? "Worth it" : "Overhyped"}
        </span>
        <button
          aria-label={"Save " + name}
          aria-pressed={liked}
          onClick={() =>
            setSaved(
              liked ? saved.filter((i) => i !== index) : [index, ...saved],
            )
          }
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
            <span>Demo data</span>
          </header>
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
              <Stats />
            </section>
            <section>
              <header>
                <h3>Recent analyses</h3>
                <button onClick={() => open("History")}>
                  See all <ArrowUpRight size={16} />
                </button>
              </header>
              {[0, 1, 2].map(row)}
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
                  const [name, brand, shape, color] = samples[i];
                  return (
                    <button
                      key={i}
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
          <h3 id="title">{section} · Demo</h3>
          <button aria-label="Close" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </header>
        {section === "History" && samples.map((_, i) => row(i))}
        {section === "Wishlist" &&
          (saved.length ? saved.map(row) : "No saved products yet.")}
        {section === "Insights" && <Stats />}
        {section === "About model" && (
          <p>
            Analyze uses the v3.2 demo model when available. Its labels are
            Worth it and Mixed or Overhyped. Dashboard statistics are sample
            data.
          </p>
        )}
      </dialog>
    </div>
  );
}
