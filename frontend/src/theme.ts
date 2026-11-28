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

export function isDark(): boolean {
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
