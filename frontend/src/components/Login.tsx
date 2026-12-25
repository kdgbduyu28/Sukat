import { useState, type FormEvent } from "react";
import { demoLogin, login } from "../api";
import { useAuth } from "../auth";
import { useDocumentTitle } from "../pages";
import { linkProps } from "../router";

export function Login() {
  useDocumentTitle("Sign in");
  const { setToken } = useAuth();
  const [username, setUsername] = useState("demo");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"demo" | "form" | null>(null);

  async function run(kind: "demo" | "form", signIn: () => Promise<string>) {
    setBusy(kind);
    setError(null);
    try {
      setToken(await signIn());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    run("form", () => login(username, password));
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="card w-full max-w-sm space-y-5 p-6">
        <div>
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="h-8 w-8" />
            <h1 className="text-xl font-semibold">Sukat</h1>
          </div>
          <p className="muted mt-2 text-sm">
            Survey insights for UK car buyers: brand funnels, NPS trends and segment comparisons over a
            Django REST API. All data is generated.{" "}
            <a {...linkProps("/about")} className="link-inline">How it works</a>
          </p>
        </div>
        <button
          type="button"
          onClick={() => run("demo", demoLogin)}
          disabled={busy !== null}
          className="w-full rounded-lg bg-indigo-600 py-2.5 font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {busy === "demo" ? "Opening the demo…" : "Try the demo"}
        </button>
        {busy === "demo" && (
          <p role="status" className="muted text-center text-xs">The free server sleeps when idle; the first visit can take up to a minute.</p>
        )}
        {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <details className="text-sm">
          <summary className="muted cursor-pointer">Sign in with an account</summary>
          <form onSubmit={submit} className="mt-3 space-y-3">
            <label className="block">
              Username
              <input
                className="select mt-1 w-full px-3 py-2"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
              />
            </label>
            <label className="block">
              Password
              <input
                type="password"
                className="select mt-1 w-full px-3 py-2"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            </label>
            <button
              type="submit"
              disabled={busy !== null}
              className="w-full rounded-lg border border-slate-300 py-2 font-medium hover:bg-slate-50 disabled:opacity-60 dark:border-zinc-700 dark:hover:bg-zinc-800"
            >
              {busy === "form" ? "Signing in…" : "Sign in"}
            </button>
          </form>
        </details>
      </div>
    </main>
  );
}
