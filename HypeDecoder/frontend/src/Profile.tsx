import { useState } from "react";
import { Flower2, LogOut } from "lucide-react";
import "./profile.css";

export type Account = {
  name: string;
  email: string;
  budget: number;
  skin: string;
};

export function Profile({ account }: { account: Account | null }) {
  const [register, setRegister] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const editing = account !== null;
  const settings = editing || register;
  async function submit(path: string, body?: object) {
    setPending(true);
    setError("");
    try {
      const response = await fetch("/api/auth/" + path, {
        method: path === "me" ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const data = await response.json();
        setError(
          typeof data.detail === "string"
            ? data.detail
            : "Check your email and profile details.",
        );
        return;
      }
      if (path === "register") {
        localStorage.removeItem("hype.budget");
        localStorage.removeItem("hype.skin");
      }
      localStorage.setItem("hype.authChange", String(Date.now()));
      location.replace(location.pathname + "#dashboard");
      location.reload();
    } catch {
      setError("Could not reach your account. Try again.");
    } finally {
      setPending(false);
    }
  }
  return (
    <main className="account-page">
      <header>
        <h1>
          {editing
            ? "My profile"
            : register
              ? "Create account"
              : "Welcome back"}
        </h1>
        {editing && (
          <button disabled={pending} onClick={() => submit("logout")}>
            <LogOut size={17} />
            Sign out
          </button>
        )}
      </header>
      <div className="account-grid">
        <section className="account-intro">
          <Flower2 size={44} strokeWidth={1.2} />
          <h2>{editing ? account.name : "Your skincare history"}</h2>
          <p>
            {editing
              ? account.email
              : register
                ? "Your guest analyses and wishlist will move to this account."
                : "Sign in to access your saved analyses and wishlist. Guest history stays separate."}
          </p>
        </section>
        <section>
          <form
            key={String(register)}
            onSubmit={(e) => {
              e.preventDefault();
              const fields = new FormData(e.currentTarget);
              const body = Object.fromEntries(fields);
              submit(
                editing ? "me" : register ? "register" : "login",
                settings ? { ...body, budget: Number(body.budget) } : body,
              );
            }}
          >
            {settings && (
              <label>
                Display name
                <input
                  name="name"
                  autoComplete="nickname"
                  defaultValue={account?.name}
                  required
                  maxLength={48}
                  pattern=".*\S.*"
                />
              </label>
            )}
            {!editing && (
              <>
                <label>
                  Email
                  <input
                    name="email"
                    type="email"
                    autoComplete="username"
                    required
                  />
                </label>
                <label>
                  Password
                  <input
                    name="password"
                    type="password"
                    required
                    minLength={register ? 12 : 1}
                    maxLength={256}
                    autoComplete={
                      register ? "new-password" : "current-password"
                    }
                  />
                  {register && <small>Use at least 12 characters.</small>}
                </label>
              </>
            )}
            {settings && (
              <>
                <label>
                  Skin type
                  <select
                    name="skin"
                    defaultValue={
                      account?.skin ?? localStorage.getItem("hype.skin") ?? ""
                    }
                  >
                    <option value="">Choose later</option>
                    {["Normal", "Dry", "Oily", "Combination"].map((s) => (
                      <option key={s} value={s.toLowerCase()}>
                        {s}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Budget · USD
                  <input
                    type="number"
                    min={0}
                    step=".01"
                    name="budget"
                    required
                    defaultValue={
                      account?.budget ??
                      (localStorage.getItem("hype.budget") || 50)
                    }
                  />
                </label>
                <small>
                  These defaults apply to new analyses. Your skin type filters
                  reviews only.
                </small>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <button className="account-submit" disabled={pending}>
              {pending
                ? "Please wait…"
                : editing
                  ? "Save changes"
                  : register
                    ? "Create account"
                    : "Sign in"}
            </button>
            {!editing && (
              <button
                type="button"
                disabled={pending}
                onClick={() => {
                  setError("");
                  setRegister(!register);
                }}
              >
                {register
                  ? "Already registered? Sign in"
                  : "New here? Create account"}
              </button>
            )}
          </form>
        </section>
      </div>
    </main>
  );
}
