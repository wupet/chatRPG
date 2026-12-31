import { useSyncExternalStore } from "react";

/** How the page looks on this device. Kept in the browser, so it applies before anything loads. */
export interface Preferences {
  text: number;
  interface: number;
  face: "serif" | "sans";
  theme: "system" | "light" | "dark";
  collapsed: boolean;
}
export const TEXT = { min: 14, max: 26 };
export const INTERFACE = { min: 80, max: 140 };
export const DEFAULTS: Preferences = {
  text: 18,
  interface: 100,
  face: "serif",
  theme: "system",
  collapsed: false,
};
const KEY = "preferences";

const between = (value: unknown, { min, max }: { min: number; max: number }, or: number) =>
  typeof value === "number" && Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : or;

/** Anything missing or strange falls back to its default. */
export function readPreferences(saved: string | null): Preferences {
  let found: Partial<Record<keyof Preferences, unknown>> = {};
  try {
    const parsed: unknown = JSON.parse(saved ?? "{}");
    if (parsed && typeof parsed === "object") found = parsed;
  } catch {
    // keep the defaults
  }
  return {
    text: between(found.text, TEXT, DEFAULTS.text),
    interface: between(found.interface, INTERFACE, DEFAULTS.interface),
    face: found.face === "sans" ? "sans" : "serif",
    theme: found.theme === "light" || found.theme === "dark" ? found.theme : "system",
    collapsed: found.collapsed === true,
  };
}

let current = DEFAULTS;
const listeners = new Set<() => void>();

function apply() {
  const { style } = document.documentElement;
  style.setProperty("--text", String(current.text));
  style.setProperty("--interface", String(current.interface / 100));
  style.setProperty("--story-face", `var(--${current.face === "sans" ? "ui" : "serif"}-face)`);
  style.setProperty("color-scheme", current.theme === "system" ? "light dark" : current.theme);
}

export function loadPreferences() {
  current = readPreferences(localStorage.getItem(KEY));
  apply();
  window.addEventListener("storage", (event) => {
    if (event.key !== KEY) return;
    current = readPreferences(event.newValue);
    apply();
    listeners.forEach((changed) => changed());
  });
}

export function setPreferences(change: Partial<Preferences>) {
  current = { ...current, ...change };
  localStorage.setItem(KEY, JSON.stringify(current));
  apply();
  listeners.forEach((changed) => changed());
}

export function usePreferences(): Preferences {
  return useSyncExternalStore(
    (changed) => {
      listeners.add(changed);
      return () => listeners.delete(changed);
    },
    () => current,
  );
}
