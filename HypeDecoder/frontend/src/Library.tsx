import { Bunny, celebrate } from "./Bunny";
import { Score } from "./Score";
import { useRef, useState } from "react";
import { Heart, RotateCw, Trash2, X, ArrowRight } from "lucide-react";
import { Product } from "./Product";
import { appearance, type RecordItem } from "./records";
import "./library.css";

const usd = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD" });
const human = (name: string) => name.replaceAll("_", " ");
const date = (item: RecordItem) =>
  new Date(item.created).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  });

type Props = {
  batchDone: (ids: Set<number>, action: "save" | "delete") => void;
  defaultBudget?: number;
  wishlist: boolean;
  rows: RecordItem[];
  error: string;
  toggle: (item: RecordItem) => Promise<void>;
  remove: (id: number) => void;
  added: (item: RecordItem) => void;
  analyze: () => void;
};

export function Library({
  batchDone,
  defaultBudget,
  wishlist,
  rows,
  error,
  toggle,
  remove,
  added,
  analyze,
}: Props) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [verdict, setVerdict] = useState("");
  const [order, setOrder] = useState("Newest");
  const [budget, setBudget] = useState(
    defaultBudget !== undefined
      ? String(defaultBudget)
      : localStorage.getItem("hype.budget") || "50",
  );
  const [under, setUnder] = useState(false);
  const [id, setId] = useState<number>();
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const list = wishlist ? rows.filter((r) => r.saved) : rows;
  const selected = rows.find((r) => r.id === id);
  const visible = list
    .filter(
      ({ product: p, verdict: v }) =>
        (p.brand + " " + p.name)
          .toLowerCase()
          .includes(query.trim().toLowerCase()) &&
        (!category || category === p.functional_category) &&
        (!verdict || verdict === v) &&
        (!under || !budget || p.price_usd <= Number(budget)),
    )
    .sort((a, b) => {
      const delta = a.product.price_usd - b.product.price_usd;
      switch (order) {
        case "Lowest price":
          return delta;
        case "Highest price":
          return -delta;
        case "Oldest":
          return a.id - b.id;
        default:
          return b.id - a.id;
      }
    });
  const [selecting, setSelecting] = useState(false);
  const [checked, setChecked] = useState(new Set<number>());
  const [batchError, setBatchError] = useState("");
  const confirmBatch = useRef<HTMLDialogElement>(null);
  const chosen = visible.filter((item) => checked.has(item.id));
  const count = chosen.length;
  const favorites = chosen.filter((item) => item.saved).length;
  function mark(id: number) {
    const next = new Set(checked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setChecked(next);
  }
  function resetSelection() {
    setChecked(new Set());
    setBatchError("");
  }
  async function perform(action: "save" | "delete") {
    if (busy || !count) return;
    setBusy(true);
    setBatchError("");
    const ids = chosen.map((item) => item.id);
    try {
      const response = await fetch("/api/history/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, ids }),
      });
      if (!response.ok) throw Error();
      confirmBatch.current?.close();
      batchDone(new Set(ids), action);
      if (action === "save") celebrate();
      if (action === "delete" && count === visible.length) {
        setCategory("");
        setVerdict("");
        setQuery("");
      }
      setSelecting(false);
      resetSelection();
    } catch {
      confirmBatch.current?.close();
      setBatchError(
        "Could not update the selection. Refresh your diary and try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  const total = list.reduce((sum, i) => sum + i.product.price_usd, 0);
  const worth = list.filter((r) => r.verdict === "Worth it").length;
  function view(item: RecordItem, confirm = false) {
    setId(item.id);
    setDeleting(confirm);
    setMessage("");
    dialog.current?.showModal();
  }
  async function act(item: RecordItem, confirmDelete: boolean) {
    setBusy(true);
    setMessage("");
    try {
      const res = confirmDelete
        ? await fetch("/api/history/" + item.id, { method: "DELETE" })
        : await fetch("/api/predict", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(item.product),
          });
      if (!res.ok) throw Error();
      if (confirmDelete) {
        remove(item.id);
        dialog.current?.close();
      } else {
        const result = await res.json();
        const fresh = {
          ...item,
          ...result,
          created: new Date().toISOString(),
          saved: false,
        };
        added(fresh);
        setId(fresh.id);
        setMessage(
          "New result saved in History. The previous analysis is unchanged.",
        );
      }
    } catch {
      setMessage("Could not complete this action. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  function heart(item: RecordItem) {
    return (
      <button
        className="like"
        aria-label={
          (item.saved ? "Remove from wishlist: " : "Save to wishlist: ") +
          item.product.name
        }
        aria-pressed={item.saved}
        onClick={() => toggle(item)}
      >
        <Heart size={19} fill={item.saved ? "currentColor" : "none"} />
      </button>
    );
  }
  return (
    <main className="library">
      <header>
        <h1>{wishlist ? "My little wishlist" : "My beauty diary"}</h1>
        <button onClick={analyze}>
          Analyze product <ArrowRight size={16} />
        </button>
      </header>
      {error && <p role="alert">{error}</p>}
      <div className="metrics">
        <div>
          <small>{wishlist ? "Wishlist total" : "Analyses"}</small>
          <b>{wishlist ? usd(total) : list.length}</b>
        </div>
        <div>
          <small>Worth it</small>
          <b>{worth}</b>
        </div>
        <div>
          <small>Mixed or Overhyped</small>
          <b>{list.length - worth}</b>
        </div>
      </div>
      {list.length > 0 && (
        <>
          <div className="filters" onChange={resetSelection}>
            <input
              type="search"
              aria-label="Search by product or brand"
              placeholder="Product or brand"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <select
              aria-label="Category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">All categories</option>
              {[...new Set(list.map((r) => r.product.functional_category))]
                .sort()
                .map((c) => (
                  <option value={c} key={c}>
                    {human(c)}
                  </option>
                ))}
            </select>
            <select
              aria-label="Verdict"
              value={verdict}
              onChange={(e) => setVerdict(e.target.value)}
            >
              <option value="">All verdicts</option>
              {[...new Set(list.map((r) => r.verdict))].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
            <select
              aria-label="Sort by"
              value={order}
              onChange={(e) => setOrder(e.target.value)}
            >
              {["Newest", "Oldest", "Lowest price", "Highest price"].map(
                (s) => (
                  <option key={s}>{s}</option>
                ),
              )}
            </select>
          </div>
          <div className="count">
            <small>
              Showing {visible.length} of {list.length}
            </small>
            {!wishlist && (
              <button
                className="select-mode"
                disabled={busy}
                aria-pressed={selecting}
                onClick={() => {
                  resetSelection();
                  setSelecting(!selecting);
                }}
              >
                {selecting ? "Cancel selection" : "Select"}
              </button>
            )}
            {wishlist && (
              <label>
                <input
                  type="checkbox"
                  checked={under}
                  onChange={(e) => setUnder(e.target.checked)}
                />
                Max per item · $
                <input
                  type="number"
                  aria-label="Maximum price"
                  min="0"
                  step=".01"
                  value={budget}
                  onChange={(e) => {
                    setBudget(e.target.value);
                    setUnder(true);
                  }}
                />
              </label>
            )}
          </div>
        </>
      )}
      {selecting && (
        <>
          <div className="batch-tools">
            <button
              disabled={busy || !visible.length}
              onClick={() =>
                setChecked(
                  count === visible.length
                    ? new Set()
                    : new Set(visible.map((r) => r.id)),
                )
              }
            >
              {count && count === visible.length
                ? "Deselect all"
                : "Select all"}
            </button>
            <b aria-live="polite">{count} selected</b>
            <button
              disabled={busy || count === favorites}
              onClick={() => perform("save")}
            >
              <Heart size={16} />
              Add to wishlist
            </button>
            <button
              disabled={busy || !count}
              onClick={() => confirmBatch.current?.showModal()}
            >
              <Trash2 size={16} />
              Delete
            </button>
          </div>
          {batchError && <p role="alert">{batchError}</p>}
          <dialog
            ref={confirmBatch}
            aria-labelledby="batch-title"
            onCancel={(e) => {
              if (busy) e.preventDefault();
            }}
          >
            <h3 id="batch-title">
              Delete {count} {count === 1 ? "analysis" : "analyses"}?
            </h3>
            <p>
              {favorites > 0 && (
                <>
                  This also removes {favorites}{" "}
                  {favorites === 1 ? "item" : "items"} from your wishlist.{" "}
                </>
              )}
              This cannot be undone.
            </p>
            <div className="actions">
              <button
                disabled={busy}
                onClick={() => confirmBatch.current?.close()}
              >
                Cancel
              </button>
              <button
                className="action"
                disabled={busy}
                onClick={() => perform("delete")}
              >
                Delete permanently
              </button>
            </div>
          </dialog>
        </>
      )}
      <div className={wishlist ? "collection" : "timeline"}>
        {visible.map((item) => {
          const [name, brand, shape, color] = appearance(item);
          return (
            <article key={item.id} className={selecting ? "selectable" : ""}>
              {selecting && (
                <input
                  type="checkbox"
                  aria-label={"Select " + name}
                  checked={checked.has(item.id)}
                  disabled={busy}
                  onChange={() => mark(item.id)}
                />
              )}
              <button
                className="identity"
                disabled={busy}
                onClick={() => (selecting ? mark(item.id) : view(item))}
              >
                <span style={{ background: color + "40" }}>
                  <Product shape={shape} color={color} />
                </span>
                <div>
                  <small>
                    {brand} · {human(item.product.functional_category)}
                  </small>
                  <b>{name}</b>
                  <small>
                    {date(item)} · {item.version}
                  </small>
                </div>
              </button>
              <div className="price">
                <b>{usd(item.product.price_usd)}</b>
                <span className={item.verdict === "Worth it" ? "good" : "bad"}>
                  {item.verdict}
                </span>
              </div>
              {!selecting && (
                <div className="tools">
                  {heart(item)}
                  {!wishlist && (
                    <>
                      <button
                        aria-label={"Re-analyze " + name}
                        title="Re-analyze"
                        onClick={() => {
                          view(item);
                          void act(item, false);
                        }}
                      >
                        <RotateCw size={17} />
                      </button>
                      <button
                        aria-label={"Delete " + name}
                        title="Delete"
                        onClick={() => view(item, true)}
                      >
                        <Trash2 size={17} />
                      </button>
                    </>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
      {!visible.length && (
        <section className="blank">
          <Bunny />
          {list.length ? (
            <>
              <h3>No matches</h3>
              <button
                onClick={() => {
                  setQuery("");
                  setCategory("");
                  setVerdict("");
                  setUnder(false);
                }}
              >
                Clear filters
              </button>
            </>
          ) : (
            <>
              <h3>
                {wishlist
                  ? "Save products with the heart button"
                  : "Your first analysis will appear here"}
              </h3>
              <button onClick={analyze}>
                Analyze product <ArrowRight size={16} />
              </button>
            </>
          )}
        </section>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="record-title"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        {selected && (
          <>
            <header>
              <h3 id="record-title">
                {deleting ? "Delete analysis?" : selected.product.name}
              </h3>
              <button
                disabled={busy}
                aria-label="Close"
                onClick={() => dialog.current?.close()}
              >
                <X />
              </button>
            </header>
            {deleting ? (
              <p>
                Delete {selected.product.name} from History
                {selected.saved ? " and Wishlist" : ""}? This cannot be undone.
              </p>
            ) : (
              <>
                <small>
                  {selected.product.brand} ·{" "}
                  {human(selected.product.functional_category)} ·{" "}
                  {usd(selected.product.price_usd)}{" "}
                  {selected.product.size_ml
                    ? " · " + selected.product.size_ml + " ml"
                    : ""}
                </small>
                <section>
                  <small>{date(selected)}</small>
                  <Score result={selected} />
                </section>
                <details>
                  <summary>Ingredients</summary>
                  {selected.product.ingredients}
                </details>
              </>
            )}
            <p role="status">{busy ? "Working…" : message || error}</p>
            <div className="actions">
              {deleting ? (
                <button onClick={() => dialog.current?.close()} disabled={busy}>
                  Cancel
                </button>
              ) : (
                heart(selected)
              )}
              <button
                className="action"
                disabled={busy}
                onClick={() => act(selected, deleting)}
              >
                {deleting ? "Delete permanently" : "Re-analyze"}
              </button>
            </div>
          </>
        )}
      </dialog>
    </main>
  );
}
