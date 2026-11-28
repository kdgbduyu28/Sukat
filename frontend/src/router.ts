/**
 * A very small router: the page is `location.pathname`, and everything the
 * page shows (filters, chosen brands, panel settings) lives in the query
 * string. So any view can be shared by copying the address bar.
 *
 * pushState changes the address without reloading; a "popstate" event fires
 * on Back/Forward. Every component reading the URL re-renders on either.
 */
import { useCallback, useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((listener) => listener());
window.addEventListener("popstate", notify);

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const snapshot = () => window.location.pathname + window.location.search;

/** Go to another page (adds a history entry). */
export function navigate(to: string) {
  const [target, hash] = to.split("#");
  if (target !== snapshot()) {
    window.history.pushState(null, "", to);
    notify();
  }
  if (hash) {
    // After React has drawn the page, bring the anchored section into view.
    requestAnimationFrame(() => document.getElementById(hash)?.scrollIntoView({ block: "start" }));
  } else {
    window.scrollTo(0, 0);
  }
}

export interface Location {
  path: string;
  params: URLSearchParams;
}

export function useLocation(): Location {
  const current = useSyncExternalStore(subscribe, snapshot);
  const [path, search = ""] = current.split("?");
  return { path, params: new URLSearchParams(search) };
}

/**
 * Change query parameters on the current page. Replaces the history entry
 * rather than adding one, so ticking ten filters doesn't need ten Backs.
 * `undefined` or "" removes a parameter.
 */
export function useSetParams() {
  return useCallback((patch: Record<string, string | undefined>) => {
    const params = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(patch)) {
      if (value === undefined || value === "") params.delete(key);
      else params.set(key, value);
    }
    const query = params.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${query ? `?${query}` : ""}`);
    notify();
  }, []);
}

/** Props for an <a> that navigates without a page reload (and still opens in a new tab). */
export function linkProps(to: string) {
  return {
    href: to,
    onClick: (event: React.MouseEvent) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      navigate(to);
    },
  };
}
