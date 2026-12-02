"use client";

import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";

/*
 * Hand-rolled SVG charts following one system:
 * thin marks, 4px rounded data-ends on the baseline, 2px lines, recessive grid, one y-axis,
 * hover tooltips (value first), legend for ≥2 series plus direct end labels, and a table view.
 * Series colors are the validated dark-surface categorical set (see globals.css).
 */

export const SERIES = ["var(--color-series1)", "var(--color-series2)", "var(--color-series3)"];

/** Track the rendered width so 1 SVG unit = 1 CSS pixel and text stays at its real size. */
function useWidth(initial = 640) {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const PAD = { t: 12, r: 16, b: 26, l: 56 };

function niceTicks(min: number, max: number, count = 4, integer = false): number[] {
  if (min === max) {
    max = min + 1;
  }
  const span = max - min;
  const step0 = span / count;
  const mag = 10 ** Math.floor(Math.log10(step0));
  let step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count + 0.5) ?? step0;
  if (integer) step = Math.max(1, Math.round(step));
  const start = Math.floor(min / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= max + step * 0.001; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
  if (ticks[ticks.length - 1] < max) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}

const compact = (v: number) => {
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${(v / 1e3).toFixed(a >= 1e4 ? 0 : 1)}K`;
  return `${Math.round(v * 100) / 100}`;
};

function Frame({ title, table, children, legend }: { title?: ReactNode; table: ReactNode; children: ReactNode; legend?: ReactNode }) {
  const [showTable, setShowTable] = useState(false);
  return (
    <figure className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        {title ? <figcaption className="text-xs font-medium text-muted">{title}</figcaption> : <span />}
        <button onClick={() => setShowTable((s) => !s)} className="text-xs text-muted underline-offset-2 hover:text-text hover:underline">
          {showTable ? "הצג גרף" : "הצג כטבלה"}
        </button>
      </div>
      {legend}
      {showTable ? <div className="max-h-72 overflow-auto rounded-lg border border-border">{table}</div> : children}
    </figure>
  );
}

function Tip({ x, W, yPct, children }: { x: number; W: number; yPct: number; children: ReactNode }) {
  return (
    <div
      className="pointer-events-none absolute z-10 min-w-28 -translate-x-1/2 -translate-y-full rounded-lg border border-border bg-bg/95 px-2.5 py-1.5 text-xs shadow-xl"
      style={{ left: `${(x / W) * 100}%`, top: `calc(${yPct}% - 8px)` }}
      dir="rtl"
    >
      {children}
    </div>
  );
}

function SimpleTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <table className="w-full text-xs">
      <thead>
        <tr className="text-muted">{head.map((h) => <th key={h} className="px-2 py-1 text-start">{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className="border-t border-border/60">
            {r.map((c, j) => <td key={j} className="px-2 py-1 tabular-nums">{c}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Single-series vertical bars (magnitude). */
export function BarChart({ data, title, format = compact, height = 180, color = SERIES[0], valueLabel = "ערך", integer = false }: { data: { label: string; value: number }[]; title?: ReactNode; format?: (v: number) => string; height?: number; color?: string; valueLabel?: string; integer?: boolean }) {
  const [box, W] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const H = height;
  const vals = data.map((d) => d.value);
  const ticks = niceTicks(Math.min(0, ...vals), Math.max(0, ...vals, 1), 4, integer);
  const lo = ticks[0];
  const hi = ticks[ticks.length - 1];
  const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
  const band = (W - PAD.l - PAD.r) / Math.max(1, data.length);
  const bw = Math.max(3, Math.min(36, band - 2)); // ≥2px surface gap between bars
  const showEvery = Math.ceil(data.length / 8);

  return (
    <Frame title={title} table={<SimpleTable head={["", valueLabel]} rows={data.map((d) => [d.label, format(d.value)])} />}>
      <div ref={box} className="relative ltr">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={typeof title === "string" ? title : "bar chart"}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="var(--color-border)" strokeWidth={t === 0 ? 1 : 0.5} strokeDasharray={t === 0 ? undefined : "2 4"} />
              <text x={PAD.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--color-muted)">
                {format(t)}
              </text>
            </g>
          ))}
          {data.map((d, i) => {
            const cx = PAD.l + band * i + band / 2;
            const top = y(Math.max(0, d.value));
            const h = Math.max(d.value === 0 ? 0 : 1, Math.abs(y(d.value) - y(0)));
            const r = Math.min(4, bw / 2, h);
            const up = d.value >= 0;
            // rounded data-end, square on the baseline
            const x0 = cx - bw / 2;
            const path = up
              ? `M${x0},${top + h} V${top + r} Q${x0},${top} ${x0 + r},${top} H${x0 + bw - r} Q${x0 + bw},${top} ${x0 + bw},${top + r} V${top + h} Z`
              : `M${x0},${top} V${top + h - r} Q${x0},${top + h} ${x0 + r},${top + h} H${x0 + bw - r} Q${x0 + bw},${top + h} ${x0 + bw},${top + h - r} V${top} Z`;
            return (
              <g key={i} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} tabIndex={0} onFocus={() => setHover(i)} onBlur={() => setHover(null)}>
                <rect x={cx - band / 2} y={PAD.t} width={band} height={H - PAD.t - PAD.b} fill="transparent" />
                <path d={path} fill={color} opacity={hover === null || hover === i ? 1 : 0.55} />
                {i % showEvery === 0 && (
                  <text x={cx} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--color-muted)">
                    {d.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        {hover !== null && data[hover] && (
          <Tip W={W} x={PAD.l + band * hover + band / 2} yPct={(y(Math.max(0, data[hover].value)) / H) * 100}>
            <div className="font-semibold tabular-nums text-text">{format(data[hover].value)}</div>
            <div className="text-muted">{data[hover].label}</div>
          </Tip>
        )}
      </div>
    </Frame>
  );
}

export type Series = { name: string; values: number[]; color?: string };

/** Multi-series lines over a shared x (time). Crosshair + one tooltip listing every series. */
export function LineChart({ x, series, title, format = compact, height = 240, xLabel = "" }: { x: (string | number)[]; series: Series[]; title?: ReactNode; format?: (v: number) => string; height?: number; xLabel?: string }) {
  const [box, W] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const clip = useId();
  const H = height;
  const all = series.flatMap((s) => s.values);
  const ticks = niceTicks(Math.min(0, ...all), Math.max(0, ...all));
  const lo = ticks[0];
  const hi = ticks[ticks.length - 1];
  const R = PAD.r + 70; // room for direct labels
  const xs = (i: number) => PAD.l + (i / Math.max(1, x.length - 1)) * (W - PAD.l - R);
  const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
  const showEvery = Math.ceil(x.length / 9);
  const colors = series.map((s, i) => s.color ?? SERIES[i % SERIES.length]);

  // de-collide direct labels
  const ends = series.map((s, i) => ({ i, y: y(s.values[s.values.length - 1] ?? 0) })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < ends.length; k++) if (ends[k].y - ends[k - 1].y < 13) ends[k].y = ends[k - 1].y + 13;
  const labelY = Object.fromEntries(ends.map((e) => [e.i, e.y]));

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const i = Math.round(((px - PAD.l) / (W - PAD.l - R)) * (x.length - 1));
    setHover(Math.max(0, Math.min(x.length - 1, i)));
  };

  const legend =
    series.length >= 2 ? (
      <div className="flex flex-wrap gap-4 text-xs text-muted">
        {series.map((s, i) => (
          <span key={s.name} className="inline-flex items-center gap-1.5">
            <svg width="16" height="4" aria-hidden>
              <line x1="0" x2="16" y1="2" y2="2" stroke={colors[i]} strokeWidth="2" strokeLinecap="round" />
            </svg>
            {s.name}
          </span>
        ))}
      </div>
    ) : null;

  return (
    <Frame
      title={title}
      legend={legend}
      table={<SimpleTable head={[xLabel || "x", ...series.map((s) => s.name)]} rows={x.map((xv, i) => [xv, ...series.map((s) => format(s.values[i] ?? 0))])} />}
    >
      <div ref={box} className="relative ltr">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full touch-none" onPointerMove={onMove} onPointerLeave={() => setHover(null)} role="img" aria-label={typeof title === "string" ? title : "line chart"}>
          <defs>
            <clipPath id={clip}>
              <rect x={PAD.l} y={0} width={W - PAD.l - R + 2} height={H} />
            </clipPath>
          </defs>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.l} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--color-border)" strokeWidth={t === 0 ? 1 : 0.5} strokeDasharray={t === 0 ? undefined : "2 4"} />
              <text x={PAD.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--color-muted)">
                {format(t)}
              </text>
            </g>
          ))}
          {x.map((xv, i) =>
            i % showEvery === 0 ? (
              <text key={i} x={xs(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--color-muted)">
                {xv}
              </text>
            ) : null,
          )}
          <g clipPath={`url(#${clip})`}>
            {series.map((s, si) => (
              <polyline key={s.name} fill="none" stroke={colors[si]} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" points={s.values.map((v, i) => `${xs(i)},${y(v)}`).join(" ")} />
            ))}
          </g>
          {series.map((s, si) => (
            <text key={s.name} x={W - R + 8} y={labelY[si] + 4} fontSize="11" fill="var(--color-text)">
              <tspan fill={colors[si]}>●</tspan> {s.name}
            </text>
          ))}
          {hover !== null && (
            <g>
              <line x1={xs(hover)} x2={xs(hover)} y1={PAD.t} y2={H - PAD.b} stroke="var(--color-muted)" strokeWidth="1" strokeDasharray="3 3" />
              {series.map((s, si) => (
                <circle key={s.name} cx={xs(hover)} cy={y(s.values[hover] ?? 0)} r="4.5" fill={colors[si]} stroke="var(--color-surface)" strokeWidth="2" />
              ))}
            </g>
          )}
        </svg>
        {hover !== null && (
          <Tip W={W} x={Math.min(Math.max(xs(hover), 90), W - 90)} yPct={30}>
            <div className="mb-1 text-muted">
              {xLabel} {x[hover]}
            </div>
            {series.map((s, si) => (
              <div key={s.name} className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-muted">
                  <svg width="12" height="4" aria-hidden>
                    <line x1="0" x2="12" y1="2" y2="2" stroke={colors[si]} strokeWidth="2" />
                  </svg>
                  {s.name}
                </span>
                <span className="font-semibold tabular-nums text-text">{format(s.values[hover] ?? 0)}</span>
              </div>
            ))}
          </Tip>
        )}
      </div>
    </Frame>
  );
}

/** Sensitivity tornado: diverging horizontal bars around the base result (gray zero line). */
export function Tornado({ rows, title, format = compact }: { rows: { label: string; minus: number; plus: number }[]; title?: ReactNode; format?: (v: number) => string }) {
  const [box, W] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const sorted = useMemo(() => [...rows].sort((a, b) => Math.max(Math.abs(b.minus), Math.abs(b.plus)) - Math.max(Math.abs(a.minus), Math.abs(a.plus))), [rows]);
  const max = Math.max(1, ...sorted.flatMap((r) => [Math.abs(r.minus), Math.abs(r.plus)]));
  const rowH = 26;
  const L = Math.min(190, Math.round(W * 0.34));
  const H = sorted.length * rowH + 30;
  const mid = L + (W - L - 16) / 2;
  const half = (W - L - 16) / 2;
  const sx = (v: number) => mid + (v / max) * half;
  const neg = "var(--color-series3)";
  const pos = "var(--color-series1)";

  return (
    <Frame
      title={title}
      legend={
        <div className="flex flex-wrap gap-4 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: neg }} /> משתנה ‎−20%</span>
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: pos }} /> משתנה ‎+20%</span>
        </div>
      }
      table={<SimpleTable head={["משתנה", "‎−20%", "‎+20%"]} rows={sorted.map((r) => [r.label, format(r.minus), format(r.plus)])} />}
    >
      <div ref={box} className="relative ltr">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="sensitivity">
          <line x1={mid} x2={mid} y1={4} y2={H - 22} stroke="var(--color-muted)" strokeWidth="1" />
          <text x={mid} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--color-muted)">
            בסיס
          </text>
          {sorted.map((r, i) => {
            const yy = 8 + i * rowH;
            const bar = (v: number, color: string, key: string) => {
              const x0 = Math.min(sx(0), sx(v));
              const w = Math.max(1, Math.abs(sx(v) - sx(0)));
              return <rect key={key} x={x0} y={yy + 3} width={w} height={rowH - 8} rx={3} fill={color} opacity={hover === null || hover === i ? 1 : 0.55} />;
            };
            return (
              <g key={r.label} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
                <rect x={0} y={yy} width={W} height={rowH} fill="transparent" />
                <text x={L - 10} y={yy + rowH / 2 + 3} textAnchor="end" fontSize="11" fill="var(--color-text)" >
                  {r.label}
                </text>
                {bar(r.minus, neg, "m")}
                {bar(r.plus, pos, "p")}
              </g>
            );
          })}
        </svg>
        {hover !== null && sorted[hover] && (
          <Tip W={W} x={mid} yPct={((8 + hover * rowH) / H) * 100}>
            <div className="mb-1 text-muted">{sorted[hover].label}</div>
            <div className="flex justify-between gap-3"><span className="text-muted">‎−20%</span><span className="font-semibold tabular-nums">{format(sorted[hover].minus)}</span></div>
            <div className="flex justify-between gap-3"><span className="text-muted">‎+20%</span><span className="font-semibold tabular-nums">{format(sorted[hover].plus)}</span></div>
          </Tip>
        )}
      </div>
    </Frame>
  );
}

/** Small inline progress ring for a single headline percentage. */
export function Ring({ pct, label }: { pct: number; label: string }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, pct));
  const color = v >= 90 ? "var(--color-danger)" : v >= 70 ? "var(--color-warning)" : "var(--color-primary)";
  return (
    <div className="flex items-center gap-3">
      <svg width="64" height="64" viewBox="0 0 64 64" aria-hidden>
        <circle cx="32" cy="32" r={r} stroke="var(--color-surface2)" strokeWidth="6" fill="none" />
        <circle cx="32" cy="32" r={r} stroke={color} strokeWidth="6" fill="none" strokeDasharray={`${(v / 100) * c} ${c}`} strokeLinecap="round" transform="rotate(-90 32 32)" />
      </svg>
      <div>
        <div className="text-xl font-bold tabular-nums">{v.toFixed(0)}%</div>
        <div className="text-xs text-muted">{label}</div>
      </div>
    </div>
  );
}
