"use client";

import { useSyncExternalStore } from "react";
import { cx } from "./ui";

type Pref = "system" | "light" | "dark";
const KEY = "nexus-theme";
const listeners = new Set<() => void>();

function readPref(): Pref {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

function apply() {
  const p = readPref();
  const light = p === "light" || (p === "system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  const mq = matchMedia("(prefers-color-scheme: light)");
  const onSystem = () => {
    if (readPref() === "system") apply();
  };
  mq.addEventListener("change", onSystem);
  return () => {
    listeners.delete(cb);
    mq.removeEventListener("change", onSystem);
  };
}

function setPref(p: Pref) {
  try {
    if (p === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, p);
  } catch {
    /* private mode: theme still applies for this page */
  }
  apply();
  listeners.forEach((l) => l());
}

const NEXT: Record<Pref, Pref> = { system: "light", light: "dark", dark: "system" };
const LABEL: Record<Pref, string> = { system: "ערכת צבעים: לפי המערכת", light: "ערכת צבעים: בהירה", dark: "ערכת צבעים: כהה" };

function Icon({ pref }: { pref: Pref }) {
  const common = { width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };
  if (pref === "light")
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </svg>
    );
  if (pref === "dark")
    return (
      <svg {...common}>
        <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z" />
      </svg>
    );
  return (
    <svg {...common}>
      <rect x="3" y="4" width="18" height="12" rx="2" />
      <path d="M8 20h8M12 16v4" />
    </svg>
  );
}

/** Cycles system → light → dark. The choice is remembered on this device. */
export function ThemeToggle({ className }: { className?: string }) {
  const pref = useSyncExternalStore(subscribe, readPref, () => "system" as Pref);
  return (
    <button
      type="button"
      onClick={() => setPref(NEXT[pref])}
      title={LABEL[pref]}
      aria-label={LABEL[pref]}
      className={cx("inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-surface2 text-muted transition hover:text-text", className)}
    >
      <Icon pref={pref} />
    </button>
  );
}
