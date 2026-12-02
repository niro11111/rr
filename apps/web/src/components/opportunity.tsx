"use client";

import { CRITERIA_HE } from "@/lib/i18n";

export function scoreClass(s: number) {
  return s >= 75 ? "text-success" : s >= 55 ? "text-primary" : s >= 35 ? "text-warning" : "text-danger";
}

export function RatingSliders({ ratings, onChange }: { ratings: Record<string, number>; onChange: (r: Record<string, number>) => void }) {
  return (
    <div className="grid grid-cols-2 gap-3">
      {Object.entries(CRITERIA_HE).map(([k, label]) => (
        <label key={k} className="text-xs text-muted">
          <div className="flex justify-between">
            <span>{label}</span>
            <span className="tabular-nums text-text">{ratings[k] ?? 0}/10</span>
          </div>
          <input type="range" min={0} max={10} value={ratings[k] ?? 0} onChange={(e) => onChange({ ...ratings, [k]: Number(e.target.value) })} className="w-full accent-[var(--color-primary)]" />
        </label>
      ))}
    </div>
  );
}
