/**
 * Light / dark mode. Follows the system setting until the user picks one,
 * then remembers the choice. index.html sets the class before first paint,
 * so the page never flashes the wrong colours.
 */
import { useSyncExternalStore } from "react";

const KEY = "sukat.theme";
const media = window.matchMedia?.("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();

function stored(): "light" | "dark" | null {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

let printing = false;

export function isDark(): boolean {
  if (printing) return false;
  return (stored() ?? (media?.matches ? "dark" : "light")) === "dark";
}

function apply() {
  document.documentElement.classList.toggle("dark", isDark());
  listeners.forEach((listener) => listener());
}
media?.addEventListener?.("change", apply);

export function toggleTheme() {
  try {
    localStorage.setItem(KEY, isDark() ? "light" : "dark");
  } catch {
    // storage blocked: the toggle still works until reload
  }
  apply();
}

export function useDark(): boolean {
  return useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, isDark);
}

// Print in light colours whatever the screen uses: dark pages waste ink and
// some printers drop backgrounds anyway. Charts redraw too, since they read
// isDark() through useDark(), and external-store updates render at once.
window.addEventListener?.("beforeprint", () => {
  printing = true;
  apply();
});
window.addEventListener?.("afterprint", () => {
  printing = false;
  apply();
});
