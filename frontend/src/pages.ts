/** The name of the page at the current address, for its heading, its tab title and the main landmark. */
import { useEffect } from "react";
import { useMeta } from "./hooks";
import { useLocation } from "./router";
import type { Meta } from "./types";

const TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/insights": "Insights",
  "/market": "Market",
  "/brands": "Brands",
  "/compare": "Compare two groups",
  "/versus": "Head to head",
  "/crosstab": "Crosstab",
  "/switching": "Loyalty and switching",
  "/comments": "Comments",
  "/saved": "Saved views",
  "/data": "Data dictionary",
  "/developers": "Use the API",
  "/system": "System",
};

export function pageTitle(path: string, meta?: Meta): string {
  const trimmed = path.length > 1 ? path.replace(/\/$/, "") : path;
  if (trimmed.startsWith("/brands/")) {
    if (!meta) return "Brand";
    return meta.brands.find((b) => b.slug === trimmed.slice(8))?.name ?? "Brand not found";
  }
  return TITLES[trimmed] ?? "Page not found";
}

/** The title of the page being shown (signed-in pages only: it reads the brand names). */
export function usePageTitle(): string {
  const { path } = useLocation();
  return pageTitle(path, useMeta().data);
}

/** Name the browser tab, so history, bookmarks and screen readers can tell pages apart. */
export function useDocumentTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Sukat`;
  }, [title]);
}
