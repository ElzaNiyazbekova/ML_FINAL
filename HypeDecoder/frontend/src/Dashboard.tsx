import { MusicToggle } from "./MusicToggle";
import {
  t,
  displayName,
  language,
  locale,
  languages,
  languageName,
  setLanguage,
  type Language,
} from "./i18n";
import { Bunny, Bow, HugButton, SavedBunny, celebrate } from "./Bunny";
import { Profile, type Account } from "./Profile";
import { Insights } from "./Insights";
import Analyze from "./Analyze";
import { useRef, useState, useEffect } from "react";
import {
  Menu,
  LayoutDashboard,
  Sparkles,
  Heart,
  History,
  ChartNoAxesColumn,
  ArrowRight,
  Info,
  X,
  UserRound,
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
  ["Profile", UserRound],
  ["About model", Info],
] as const;
type Section = (typeof navigation)[number][0];

function Stats({ samples }: { samples: RecordItem[] }) {
  const worth = samples.filter((item) => item.verdict === "Worth it").length;
  const percent = samples.length
    ? Math.round((100 * worth) / samples.length)
    : 0;
  return (
    <div className="stats">
      <div className="counted">
        <strong>{samples.length}</strong>
        {t("Products analyzed")}{" "}
      </div>
      <div
        className="stat-disc"
        style={{
          background: samples.length
            ? "conic-gradient(#a6c8a4 " + percent + "%,#eda8b4 0)"
            : "#f3d5db",
        }}
      >
        <b>{samples.length ? percent + "%" : "♡"}</b>
      </div>
      <div className="stat-labels">
        <span>
          {worth} {t("Worth it")}
        </span>
        <span>
          {samples.length - worth} {t("Overhyped")}
        </span>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [, render] = useState(language);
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
        {t("Account service unavailable.")}{" "}
        <button onClick={() => location.reload()}>{t("Retry")}</button>
      </main>
    );
  if (account === undefined) return <main>{t("Loading HypeDecoder...")}</main>;
  return (
    <Workspace
      account={account}
      switchLanguage={(code) => {
        setLanguage(code);
        localStorage.setItem("hype.language", code);
        render(code);
      }}
    />
  );
}
function Workspace({
  account,
  switchLanguage,
}: {
  account: Account | null;
  switchLanguage: (code: Language) => void;
}) {
  const [samples, setSamples] = useState<RecordItem[]>([]);
  const [error, setError] = useState("");
  const saved = samples.filter((r) => r.saved);
  const [section, setSection] = useState<Section>(page);
  const drawer = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const panel = drawer.current!;
    const compact = window.matchMedia("(max-width: 1024px)");
    function syncMenu() {
      panel.close();
      if (!compact.matches) panel.show();
    }
    function dismissMenu() {
      if (compact.matches) panel.close();
    }
    syncMenu();
    compact.addEventListener("change", syncMenu);
    window.addEventListener("hashchange", dismissMenu);
    return () => {
      compact.removeEventListener("change", syncMenu);
      window.removeEventListener("hashchange", dismissMenu);
    };
  }, []);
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
      if (!item.saved) celebrate();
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
    if (drawer.current?.matches(":modal")) drawer.current.close();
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
          <b>{displayName(name)}</b>
          <small>
            {displayName(brand)} · {item.version} ·{" "}
            {new Date(item.created).toLocaleDateString(locale)}
          </small>
        </div>
        <span className={worth ? "good" : "bad"}>{t(item.verdict)}</span>
        <button
          aria-label={t("Save") + " " + name}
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
      <SavedBunny />
      <div className="menu-bar">
        <button aria-label={t("Menu")} aria-haspopup="dialog" aria-controls="menu"
          onClick={() => drawer.current?.showModal()}>
          <Menu />
        </button>
        <div className="logo"><Bow />HypeDecoder</div>
      </div>
      <dialog id="menu" ref={drawer} aria-label={t("Menu")}
        onClick={(event) => {
          if (event.target === event.currentTarget && event.currentTarget.matches(":modal"))
            event.currentTarget.close();
        }}>
        <aside>
          <button className="menu-close" aria-label={t("Close")} onClick={() => drawer.current?.close()}>
            <X />
          </button>
          <div className="logo">
            <Bow />
            HypeDecoder
          </div>
          <button
            className="profile"
            aria-current={section === "Profile" ? "page" : undefined}
            onClick={() => open("Profile")}
          >
            <span>
              <Bunny />
            </span>
            <b>
              {account?.name ?? t("Sign in")}
              <small>{account ? t("My profile") : t("or create account")}</small>
            </b>
          </button>
          <div className="preferences-row">
          <div className="languages" role="group" aria-label={t("Language")}>
            {languages.map((code) => (
              <button
                key={code}
                lang={code}
                aria-label={languageName(code)}
                title={languageName(code)}
                aria-pressed={language === code}
                onClick={() => switchLanguage(code)}
              >
                {code === "kk" ? "ҚАЗ" : code.toUpperCase()}
              </button>
            ))}
          </div>
          <MusicToggle />
          </div>
          <nav>
            {navigation.map(([label, Icon]) => (
              <button
                key={label}
                onClick={() => open(label)}
                aria-current={label === section ? "page" : undefined}
              >
                <Icon size={18} />
                {t(
                  label === "Insights"
                    ? "Beauty stats"
                    : label === "History"
                      ? "Beauty diary"
                      : label === "Profile"
                        ? "My profile"
                        : label,
                )}
              </button>
            ))}
          </nav>
        </aside>
      </dialog>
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
          defaultSkin={account?.skin}
          wishlist={section === "Wishlist"}
          rows={samples}
          error={error}
          toggle={toggle}
          analyze={() => open("Analyze")}
          batchDone={(ids, action) =>
            setSamples((prev) =>
              action === "delete"
                ? prev.filter((r) => !ids.has(r.id))
                : prev.map((r) => (ids.has(r.id) ? { ...r, saved: true } : r)),
            )
          }
          added={(item) => setSamples((prev) => [item, ...prev])}
          remove={(id) => setSamples((prev) => prev.filter((r) => r.id !== id))}
        />
      ) : section === "Analyze" ? (
        <Analyze account={account} back={() => open("Dashboard")} />
      ) : (
        <main className="home">
          <header>
            <h1>
              {t("Hey gorgeous")}
              {account ? ", " + account.name : ""}! <i>♡</i>
            </h1>
            <div className="shortcuts">
              <button
                aria-label={t("My wishlist")}
                onClick={() => open("Wishlist")}
              >
                <Heart size={19} />
              </button>
              <button
                aria-label={t("My profile")}
                onClick={() => open("Profile")}
              >
                <Bunny />
              </button>
            </div>
          </header>
          {error && <p role="alert">{t(error)}</p>}
          <div className="layout">
            <section className="hero">
              <p>{t("Pretty packaging is cute,")}</p>
              <h2>
                {t("but is it worth")} <br />
                {language === "en" ? (
                  <>
                    the <i>hype?</i>
                  </>
                ) : (
                  <i>{t("the hype?")}</i>
                )}
              </h2>
              <button onClick={() => open("Analyze")}>
                {t("Let’s find out")} <ArrowRight size={17} />
              </button>
            </section>
            <section className="summary">
              <Bow />
              <h3>
                <button className="mx-auto" onClick={() => open("Insights")}>
                  {t("My beauty stats")}{" "}
                </button>
              </h3>
              <Stats samples={samples} />
              <HugButton />
            </section>
            <section>
              <header>
                <h3>{t("My beauty diary")}</h3>
                <button onClick={() => open("History")}>
                  {t("See all")} <ArrowUpRight size={16} />
                </button>
              </header>
              {samples.length ? (
                samples.slice(0, 3).map(row)
              ) : (
                <p className="mt-4">
                  {t("Analyze a product to see your results here.")}{" "}
                </p>
              )}
            </section>
            <section className="wishlist">
              <header>
                <h3>{t("My little wishlist ♡")}</h3>
                <button onClick={() => open("Wishlist")}>
                  {t("View all")} <ArrowUpRight size={16} />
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
                        <small>{displayName(brand)}</small>
                        {displayName(name)}
                      </span>
                    </button>
                  );
                })}
              </div>
              {!saved.length && (
                <p>{t("Tap a heart to save a product here.")}</p>
              )}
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
          <h3 id="title">{t(section)}</h3>
          <button
            aria-label={t("Close")}
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
        </header>

        {section === "About model" && (
          <p>
            {t(
              "Each result shows the model version used. The v6 labels are Worth it and Overhyped. Skin type and budget do not affect the model verdict.",
            )}{" "}
          </p>
        )}
      </dialog>
    </div>
  );
}
