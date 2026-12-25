import { useEffect, useMemo, useRef, useState } from "react";
import { useMeta, useSavedViews } from "../hooks";
import { navigate } from "../router";

interface Item {
  label: string;
  hint: string;
  to: string;
}

const PAGES: Item[] = [
  { label: "Dashboard", hint: "Page", to: "/" },
  { label: "Insights", hint: "Page", to: "/insights" },
  { label: "Market: who drives what, fuel mix", hint: "Page", to: "/market" },
  { label: "Brands", hint: "Page", to: "/brands" },
  { label: "Compare two groups", hint: "Page", to: "/compare" },
  { label: "Head to head: two brands", hint: "Page", to: "/versus" },
  { label: "Crosstab", hint: "Page", to: "/crosstab" },
  { label: "Loyalty and switching", hint: "Page", to: "/switching" },
  { label: "Comments: what people say", hint: "Page", to: "/comments" },
  { label: "Saved views", hint: "Page", to: "/saved" },
  { label: "Data dictionary", hint: "Page", to: "/data" },
  { label: "Sample size calculator", hint: "Tool", to: "/data#sample-size" },
  { label: "Use the API (token and examples)", hint: "Page", to: "/developers" },
  { label: "System: tables, cache, imports", hint: "Page", to: "/system" },
  { label: "How it works", hint: "Page", to: "/about" },
];

/** Match every word typed, anywhere in the label: "vel brand" finds "Velora". */
export function matches(item: Item, query: string): boolean {
  const text = `${item.label} ${item.hint}`.toLowerCase();
  return query.toLowerCase().split(/\s+/).filter(Boolean).every((word) => text.includes(word));
}

/**
 * Ctrl/⌘ K (or "/") opens a quick jump to any page, brand or saved view.
 * Arrow keys move, Enter goes, Escape closes.
 */
export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const meta = useMeta();
  const { list: saved } = useSavedViews();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && event.target.closest("input, textarea, select");
      if ((event.key === "k" && (event.metaKey || event.ctrlKey)) || (event.key === "/" && !typing)) {
        event.preventDefault();
        setOpen((was) => !was);
      }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("sukat:palette", onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("sukat:palette", onOpen);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActive(0);
    const before = document.activeElement;
    input.current?.focus();
    // Closing gives focus back to wherever it was.
    return () => {
      if (before instanceof HTMLElement) before.focus({ preventScroll: true });
    };
  }, [open]);

  // The list scrolls, so keep the option the arrow keys are on in sight.
  useEffect(() => {
    if (open) document.getElementById(`palette-${active}`)?.scrollIntoView?.({ block: "nearest" });
  }, [open, active]);

  const items = useMemo(() => {
    const all: Item[] = [
      ...PAGES,
      ...(meta.data?.brands ?? []).map((b) => ({ label: b.name, hint: "Brand page", to: `/brands/${b.slug}` })),
      ...(saved.data ?? []).map((v) => ({ label: v.name, hint: "Saved view", to: `${v.path}${v.query ? `?${v.query}` : ""}` })),
    ];
    return all.filter((item) => matches(item, query)).slice(0, 12);
  }, [meta.data, saved.data, query]);

  if (!open) return null;

  const go = (item?: Item) => {
    if (!item) return;
    setOpen(false);
    navigate(item.to);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") setOpen(false);
    else if (event.key === "Tab") event.preventDefault(); // the search box is the dialog's only stop
    else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, items.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") go(items[active]);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 p-4 pt-[12vh] print:hidden"
      onMouseDown={(event) => event.target === event.currentTarget && setOpen(false)}
    >
      <div role="dialog" aria-modal="true" aria-label="Go to" className="card w-full max-w-lg p-0" onKeyDown={onKeyDown}>
        <input
          ref={input}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          placeholder="Go to a page, brand or saved view…"
          role="combobox"
          aria-label="Search"
          aria-autocomplete="list"
          aria-expanded={items.length > 0}
          aria-controls="palette-results"
          aria-activedescendant={items[active] ? `palette-${active}` : undefined}
          className="w-full rounded-t-xl border-b border-slate-200 bg-transparent px-4 py-3 outline-none dark:border-zinc-800"
        />
        <p role="status" className={items.length === 0 ? "muted px-4 py-3 text-sm" : "sr-only"}>
          {items.length === 0 ? "Nothing matches." : `${items.length} result${items.length === 1 ? "" : "s"}`}
        </p>
        <ul id="palette-results" role="listbox" aria-label="Results" hidden={items.length === 0} className="max-h-80 overflow-auto py-1">
          {items.map((item, i) => (
            <li
              key={`${item.hint}-${item.to}`}
              id={`palette-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => go(item)}
              className={`flex cursor-pointer items-center gap-3 px-4 py-2 text-sm ${
                i === active ? "bg-indigo-600 text-white" : ""
              }`}
            >
              <span className="mr-auto">{item.label}</span>
              <span className={`text-xs ${i === active ? "text-indigo-100" : "muted"}`}>{item.hint}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** The header button that opens the palette, for people who don't know the shortcut. */
export function PaletteButton() {
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  return (
    <button
      type="button"
      onClick={() => window.dispatchEvent(new Event("sukat:palette"))}
      className="muted hidden items-center gap-2 rounded-lg border border-slate-300 px-2.5 py-1 text-xs hover:border-slate-400 dark:border-zinc-700 sm:flex"
    >
      Go to…
      <kbd className="rounded bg-slate-100 px-1 font-sans text-slate-600 dark:bg-zinc-800 dark:text-zinc-300">{mac ? "⌘" : "Ctrl"} K</kbd>
    </button>
  );
}
