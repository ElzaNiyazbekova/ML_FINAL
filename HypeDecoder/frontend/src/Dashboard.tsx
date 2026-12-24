import { Profile, type Account } from "./Profile";
import { Insights } from "./Insights";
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
import { Product } from "./Product";

import { appearance, type RecordItem } from "./records";
import { Library } from "./Library";
function page(): Section {
  switch (location.hash) {
    case "#profile":
      return "Profile";
    case "#insights":
      return "Insights";
    case "#history":
      return "History";
    case "#wishlist":
      return "Wishlist";
    case "#analyze":
      return "Analyze";
    default:
      return "Dashboard";
  }
}
const navigation = [
  ["Dashboard", LayoutDashboard],
  ["Analyze", Sparkles],
  ["History", History],
  ["Wishlist", Heart],
  ["Insights", ChartNoAxesColumn],
  ["About model", Info],
] as const;
type Section = (typeof navigation)[number][0] | "Profile";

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
  const [account, setAccount] = useState<Account | null>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key === "hype.authChange") location.reload();
    };
    window.addEventListener("storage", sync);
    fetch("/api/auth/me", { cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(setAccount)
      .catch(() => setFailed(true));
    return () => window.removeEventListener("storage", sync);
  }, []);
  if (failed)
    return (
      <main>
        Account service unavailable.{" "}
        <button onClick={() => location.reload()}>Retry</button>
      </main>
    );
  if (account === undefined) return <main>Loading HypeDecoder...</main>;
  return <Workspace account={account} />;
}
function Workspace({ account }: { account: Account | null }) {
  const [samples, setSamples] = useState<RecordItem[]>([]);
  const [error, setError] = useState("");
  const saved = samples.filter((r) => r.saved);
  const [section, setSection] = useState<Section>(page);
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
  useEffect(() => {
    function sync() {
      setSection(page());
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function open(name: Section) {
    if (name === "About model") {
      setSection(name);
      dialog.current?.showModal();
      return;
    }
    location.hash = name.toLowerCase();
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
        <button
          className="profile"
          aria-current={section === "Profile" ? "page" : undefined}
          onClick={() => open("Profile")}
        >
          <span>{account ? account.name[0].toUpperCase() : "G"}</span>
          <b>
            {account?.name ?? "Sign in"}
            <small>{account ? "My profile" : "or create account"}</small>
          </b>
        </button>
        <nav>
          {navigation.map(([label, Icon]) => (
            <button
              key={label}
              onClick={() => open(label)}
              aria-current={label === section ? "page" : undefined}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
        </nav>
      </aside>
      {section === "Profile" ? (
        <Profile account={account} />
      ) : section === "Insights" ? (
        <Insights
          rows={samples}
          error={error}
          analyze={() => open("Analyze")}
        />
      ) : section === "History" || section === "Wishlist" ? (
        <Library
          key={section}
          defaultBudget={account?.budget}
          wishlist={section === "Wishlist"}
          rows={samples}
          error={error}
          toggle={toggle}
          analyze={() => open("Analyze")}
          added={(item) => setSamples((prev) => [item, ...prev])}
          remove={(id) => setSamples((prev) => prev.filter((r) => r.id !== id))}
        />
      ) : section === "Analyze" ? (
        <Analyze account={account} back={() => open("Dashboard")} />
      ) : (
        <main>
          <header>
            <h1>
              {account ? "Hello, " + account.name + "!" : "Hello, guest!"}
            </h1>
            <button onClick={() => open("Profile")}>
              {account ? "My profile" : "Sign in"}
            </button>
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
              <h3>
                <button className="mx-auto" onClick={() => open("Insights")}>
                  My insights <ArrowUpRight size={16} />
                </button>
              </h3>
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
        onClose={() => setSection(page())}
      >
        <header>
          <h3 id="title">{section}</h3>
          <button aria-label="Close" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </header>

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
