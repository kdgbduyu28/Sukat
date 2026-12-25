import { useRef, useState } from "react";
import { firstError } from "../api";
import { useMe, useSavedViews } from "../hooks";
import { linkProps } from "../router";
import type { SavedView } from "../types";

const PAGE_NAMES: Record<string, string> = {
  "/": "Dashboard",
  "/brands": "Brands",
  "/compare": "Compare",
  "/crosstab": "Crosstab",
  "/switching": "Switching",
  "/insights": "Insights",
  "/comments": "Comments",
  "/market": "Market",
  "/versus": "Head to head",
};

function pageName(path: string): string {
  return PAGE_NAMES[path] ?? (path.startsWith("/brands/") ? `Brand: ${path.slice(8)}` : path);
}

function href(view: SavedView): string {
  return view.query ? `${view.path}?${view.query}` : view.path;
}

/** Your saved views: open, copy a link, rename, delete. */
export function SavedPage() {
  const { list, rename, remove } = useSavedViews();
  const me = useMe();
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState("");
  const [copied, setCopied] = useState<number | null>(null);
  const views = list.data ?? [];
  const heading = useRef<HTMLHeadingElement>(null);

  /** The rename form is about to go: focus returns to the button that opened it. */
  function stopEditing(id: number) {
    setEditing(null);
    document.getElementById(`rename-${id}`)?.focus();
  }

  function removeView(view: SavedView) {
    if (!window.confirm(`Delete “${view.name}”?`)) return;
    remove.mutate(view.id, { onSuccess: () => heading.current?.focus() }); // its row, and this button, are about to go
  }

  async function copy(view: SavedView) {
    await navigator.clipboard?.writeText(new URL(href(view), window.location.origin).toString());
    setCopied(view.id);
    setTimeout(() => setCopied(null), 2000);
  }

  return (
    <section className="card">
      <header className="mb-3">
        <h1 ref={heading} tabIndex={-1} className="text-lg font-semibold">Saved views</h1>
        <p className="muted text-sm">
          Save any page with its filters from “☆ Save view”, then come back to it or share the link.
          {me.data?.visitor && me.data.expires_at && (
            <> This is a temporary demo account; it and its views are deleted {new Date(me.data.expires_at).toLocaleString()}.</>
          )}
        </p>
      </header>
      <span role="status" className="sr-only">{copied === null ? "" : "Link copied"}</span>
      {list.error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">Couldn't load your saved views.</p>}
      {list.isLoading && <p role="status" className="muted text-sm">Loading…</p>}
      {list.data && views.length === 0 && (
        <p className="muted text-sm">
          Nothing saved yet. Open the <a {...linkProps("/")} className="link-inline">dashboard</a>, pick some filters and press
          “☆ Save view”.
        </p>
      )}
      {(rename.error || remove.error) && (
        <p role="alert" className="mb-2 text-sm text-red-600 dark:text-red-400">{firstError(rename.error ?? remove.error)}</p>
      )}
      <ul className="divide-y divide-slate-100 dark:divide-zinc-800">
        {views.map((view) => (
          <li key={view.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
            {editing === view.id ? (
              <form
                className="mr-auto flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  rename.mutate({ id: view.id, name: draft }, { onSuccess: () => stopEditing(view.id) });
                }}
              >
                <input autoFocus aria-label="View name" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} className="select" />
                <button type="submit" className="link text-sm">Save</button>
                <button type="button" onClick={() => stopEditing(view.id)} className="muted text-sm">Cancel</button>
              </form>
            ) : (
              <a {...linkProps(href(view))} className="mr-auto min-w-0">
                <span className="block truncate font-medium hover:underline">{view.name}</span>
                <span className="muted block truncate text-xs">
                  {pageName(view.path)}
                  {view.query && ` · ${decodeURIComponent(view.query).replace(/&/g, " · ")}`}
                </span>
              </a>
            )}
            <span className="flex gap-3 text-xs">
              <button type="button" onClick={() => copy(view)} className="link">
                {copied === view.id ? "Copied" : "Copy link"} <span className="sr-only">{view.name}</span>
              </button>
              <button id={`rename-${view.id}`} type="button" onClick={() => { setEditing(view.id); setDraft(view.name); }} className="link">
                Rename <span className="sr-only">{view.name}</span>
              </button>
              <button
                type="button"
                onClick={() => removeView(view)}
                className="text-red-600 hover:underline dark:text-red-400"
              >
                Delete <span className="sr-only">{view.name}</span>
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
