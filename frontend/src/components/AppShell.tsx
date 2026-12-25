import { useEffect, useRef, type ReactNode } from "react";
import { API_BASE } from "../api";
import { useAuth } from "../auth";
import { useDocumentTitle, usePageTitle } from "../pages";
import { linkProps, useLocation } from "../router";
import { toggleTheme, useDark } from "../theme";
import { CommandPalette, PaletteButton } from "./CommandPalette";
import { NotificationBell } from "./NotificationBell";
import { SaveViewButton } from "./SaveViewButton";

const NAV = [
  { to: "/", label: "Dashboard", match: (path: string) => path === "/" },
  { to: "/insights", label: "Insights", match: (path: string) => path === "/insights" },
  { to: "/market", label: "Market", match: (path: string) => path === "/market" },
  { to: "/brands", label: "Brands", match: (path: string) => path.startsWith("/brands") || path === "/versus" },
  { to: "/compare", label: "Compare", match: (path: string) => path === "/compare" },
  { to: "/crosstab", label: "Crosstab", match: (path: string) => path === "/crosstab" },
  { to: "/switching", label: "Switching", match: (path: string) => path === "/switching" },
  { to: "/comments", label: "Comments", match: (path: string) => path === "/comments" },
  { to: "/saved", label: "Saved", match: (path: string) => path === "/saved" },
];
const CARRIED = ["wave_from", "wave_to", "weighted", "rolling", "confidence", "age_band", "gender", "region", "fuel_type", "current_brand"];

/** Header, navigation and page frame shared by every signed-in page. */
export function AppShell({ children }: { children: ReactNode }) {
  const { logout } = useAuth();
  const { path, params } = useLocation();
  const dark = useDark();
  const title = usePageTitle();
  useDocumentTitle(title);

  // A new page loads without a reload, so nothing would tell a screen reader
  // about it, and the link that was pressed may be gone. Move focus to the page.
  const main = useRef<HTMLElement>(null);
  const shownPath = useRef(path);
  useEffect(() => {
    if (shownPath.current === path) return;
    shownPath.current = path;
    main.current?.focus({ preventScroll: true });
  }, [path]);

  // Carry the filters between pages, so "Brands" shows the same people.
  const keep = (to: string) => {
    const filters = new URLSearchParams();
    for (const [key, value] of params) {
      if (CARRIED.includes(key)) {
        filters.set(key, value);
      }
    }
    const query = ["/compare", "/saved", "/data", "/developers", "/system"].includes(to) ? "" : filters.toString();
    return query ? `${to}?${query}` : to;
  };

  return (
    <>
    <a
      href="#main"
      className="sr-only rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50"
    >
      Skip to content
    </a>
    <div className="mx-auto max-w-7xl space-y-4 p-3 sm:p-4 print:max-w-none print:p-0">
      <header className="relative flex flex-wrap items-center gap-x-4 gap-y-2 print:hidden">
        <a {...linkProps("/")} className="mr-auto flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          <span>
            <span className="block text-lg font-semibold leading-tight">Sukat</span>
            <span className="muted block text-xs">UK car-buyer survey · sample data</span>
          </span>
        </a>
        <PaletteButton />
        {!["/saved", "/data", "/developers", "/system"].includes(path) && <SaveViewButton />}
        <NotificationBell />
        <button
          type="button"
          onClick={toggleTheme}
          className="muted rounded p-1.5 hover:bg-slate-200/60 dark:hover:bg-zinc-800 sm:order-last"
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
          title={dark ? "Light mode" : "Dark mode"}
        >
          {dark ? "☀︎" : "☾"}
        </button>
        <nav aria-label="Main" className="order-last flex w-full gap-1 overflow-x-auto text-sm sm:order-none sm:w-auto">
          {NAV.map((item) => (
            <a
              key={item.to}
              {...linkProps(keep(item.to))}
              aria-current={item.match(path) ? "page" : undefined}
              className={`whitespace-nowrap rounded-lg px-3 py-1.5 ${
                item.match(path)
                  ? "bg-indigo-600 text-white"
                  : "text-slate-600 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800"
              }`}
            >
              {item.label}
            </a>
          ))}
          <a
            href={`${API_BASE}/api/docs/`}
            target="_blank"
            rel="noreferrer"
            className="whitespace-nowrap rounded-lg px-3 py-1.5 text-slate-600 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            API docs ↗
          </a>
          <button
            type="button"
            onClick={logout}
            className="whitespace-nowrap rounded-lg px-3 py-1.5 text-slate-600 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            Sign out
          </button>
        </nav>
      </header>
      <main id="main" ref={main} tabIndex={-1} aria-label={title} className="outline-none focus-visible:outline-none">
        {children}
      </main>
      <CommandPalette />
      <footer className="muted pb-4 pt-2 text-center text-xs print:hidden">
        All respondents and brands are generated. Built with Django REST Framework, Postgres, React and TypeScript.{" "}
        <a {...linkProps("/about")} className="link-inline">How it works</a> ·{" "}
        <a {...linkProps("/data")} className="link-inline">Data dictionary</a> ·{" "}
        <a {...linkProps("/developers")} className="link-inline">Use the API</a> ·{" "}
        <a {...linkProps("/system")} className="link-inline">System</a>
      </footer>
    </div>
    </>
  );
}
