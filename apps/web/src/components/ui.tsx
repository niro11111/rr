"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, Ref, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { errorText } from "@/lib/api";
import { STATUS_HE, statusTone, type Tone } from "@/lib/i18n";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function Card({ title, actions, children, className, pad = true }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={cx("min-w-0 rounded-2xl border border-border bg-surface", className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-border px-5 py-3">
          <h2 className="text-[15px] font-semibold text-text">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={pad ? "p-5" : ""}>{children}</div>
    </section>
  );
}

const toneCls: Record<Tone, string> = {
  neutral: "bg-surface2 text-muted border-border",
  primary: "bg-primary/10 text-primary border-primary/30",
  secondary: "bg-secondary/10 text-secondary border-secondary/30",
  success: "bg-success/10 text-success border-success/30",
  warning: "bg-warning/10 text-warning border-warning/30",
  danger: "bg-danger/10 text-danger border-danger/30",
};

const toneIcon: Record<Tone, string> = { neutral: "•", primary: "◔", secondary: "◆", success: "✓", warning: "!", danger: "✕" };

export function Badge({ tone = "neutral", children, icon, className }: { tone?: Tone; children: ReactNode; icon?: boolean; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium", toneCls[tone], className)}>
      {icon && <span aria-hidden>{toneIcon[tone]}</span>}
      {children}
    </span>
  );
}

/** Status is never color-only: icon + Hebrew label. */
export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge tone={statusTone(status)} icon>
      {STATUS_HE[status] ?? status}
    </Badge>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "danger-solid";
  size?: "sm" | "md";
  busy?: boolean;
  ref?: Ref<HTMLButtonElement>;
};

export function Button({ variant = "secondary", size = "md", busy, className, children, disabled, ...rest }: BtnProps) {
  const v = {
    primary: "bg-primary text-on-primary hover:brightness-110 font-semibold",
    secondary: "bg-surface2 text-text border border-border hover:border-primary/50",
    ghost: "text-muted hover:text-text hover:bg-surface2",
    danger: "bg-danger/15 text-danger border border-danger/40 hover:bg-danger/25",
    "danger-solid": "bg-danger text-on-primary font-semibold hover:brightness-110",
  }[variant];
  const s = size === "sm" ? "px-2.5 py-1 text-xs" : "px-4 py-2 text-sm";
  // focus-visible ring comes from globals.css
  return (
    <button {...rest} disabled={disabled || busy} className={cx("inline-flex items-center justify-center gap-2 rounded-lg transition disabled:cursor-not-allowed disabled:opacity-50", v, s, className)}>
      {busy && <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />}
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "secondary" }: { href: string; children: ReactNode; variant?: "primary" | "secondary" }) {
  const v = variant === "primary" ? "bg-primary text-on-primary font-semibold hover:brightness-110" : "bg-surface2 text-text border border-border hover:border-primary/50";
  return (
    <Link href={href} className={cx("inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm transition", v)}>
      {children}
    </Link>
  );
}

const fieldBase = "rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text placeholder:text-muted/60 focus:border-primary focus:outline-none";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted/80">{hint}</span>}
    </label>
  );
}

// Full width unless the caller sets its own width (w-*), so width classes never fight.
const field = (extra?: string) => cx(fieldBase, /(^|\s)(w-|min-w-|flex-1)/.test(extra ?? "") ? "" : "w-full", extra);

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={field(props.className)} />;
}
export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={field(cx("min-h-24 leading-relaxed", props.className))} />;
}
export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={field(props.className)} />;
}

export function Kpi({ label, value, sub, tone = "neutral", href }: { label: string; value: ReactNode; sub?: ReactNode; tone?: Tone; href?: string }) {
  const accent = { neutral: "text-text", primary: "text-primary", secondary: "text-secondary", success: "text-success", warning: "text-warning", danger: "text-danger" }[tone];
  const body = (
    <div className="h-full rounded-2xl border border-border bg-surface p-4 transition hover:border-primary/40">
      <div className="text-xs text-muted">{label}</div>
      <div className={cx("mt-2 text-2xl font-bold tabular-nums", accent)}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-text sm:text-[1.7rem]">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-3xl text-[15px] leading-relaxed text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border px-6 py-10 text-center text-sm text-muted">
      <div>{children}</div>
      {action}
    </div>
  );
}

export function Loading({ label = "טוען…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-muted" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" aria-hidden />
      {label}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
      ✕ {errorText(error)}
    </div>
  );
}

export function Notice({ tone = "primary", children }: { tone?: Tone; children: ReactNode }) {
  return <div className={cx("rounded-lg border px-3 py-2 text-sm", toneCls[tone])}>{children}</div>;
}

export function Meter({ value, max, label }: { value: number; max: number; label?: string }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0;
  const tone = pct >= 90 ? "bg-danger" : pct >= 70 ? "bg-warning" : "bg-primary";
  return (
    <div>
      {label && <div className="mb-1 flex justify-between text-xs text-muted"><span>{label}</span><span className="tabular-nums">{pct.toFixed(0)}%</span></div>}
      <div className="h-2 overflow-hidden rounded-full bg-surface2" role="meter" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
        <div className={cx("h-full rounded-full", tone)} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { key: T; label: string; count?: number }[]; value: T; onChange: (k: T) => void }) {
  return (
    <div role="tablist" className="mb-4 flex flex-wrap gap-1 rounded-xl border border-border bg-surface p-1">
      {tabs.map((t) => (
        <button
          key={t.key}
          role="tab"
          aria-selected={value === t.key}
          onClick={() => onChange(t.key)}
          className={cx("rounded-lg px-3 py-1.5 text-sm transition", value === t.key ? "bg-surface2 text-primary" : "text-muted hover:text-text")}
        >
          {t.label}
          {t.count != null && <span className="ms-1.5 text-xs opacity-70">({t.count})</span>}
        </button>
      ))}
    </div>
  );
}

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-start text-xs text-muted">
            {head.map((h, i) => (
              <th key={i} className="px-3 py-2 text-start font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border/60">{children}</tbody>
      </table>
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 pt-16 backdrop-blur-[2px]" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cx("w-full rounded-2xl border border-border bg-surface shadow-2xl", wide ? "max-w-4xl" : "max-w-xl")} onClick={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-border px-5 py-3">
          <h2 className="font-semibold">{title}</h2>
          <button onClick={onClose} className="rounded p-1 text-muted hover:text-text" aria-label="סגור">
            ✕
          </button>
        </header>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cx("ltr font-mono text-xs", className)}>{children}</span>;
}

export function DemoNotice({ ai }: { ai?: { live: boolean } | null }) {
  if (!ai || ai.live) return null;
  return (
    <Notice tone="warning">
      ! מצב הדגמה: לא הוגדר מפתח Anthropic בשרת, ולכן התוצרים הם דוגמה מסומנת ולא מחקר אמיתי. ראה <Link className="underline" href="/integrations">אינטגרציות</Link>.
    </Notice>
  );
}

type ConfirmOpts = { title: string; body?: ReactNode; confirmLabel?: string; danger?: boolean };

/** Styled replacement for window.confirm. Usage: const [dialog, ask] = useConfirm(); if (await ask({...})) …; render {dialog}. */
export function useConfirm(): [ReactNode, (o: ConfirmOpts) => Promise<boolean>] {
  const [opts, setOpts] = useState<ConfirmOpts | null>(null);
  const resolver = useRef<((v: boolean) => void) | null>(null);
  const ask = useCallback(
    (o: ConfirmOpts) =>
      new Promise<boolean>((resolve) => {
        resolver.current = resolve;
        setOpts(o);
      }),
    [],
  );
  const close = (v: boolean) => {
    resolver.current?.(v);
    resolver.current = null;
    setOpts(null);
  };
  return [opts ? <ConfirmDialog {...opts} onClose={close} /> : null, ask];
}

function ConfirmDialog({ title, body, confirmLabel = "אישור", danger = true, onClose }: ConfirmOpts & { onClose: (v: boolean) => void }) {
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    confirmRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-[2px]" onClick={() => onClose(false)}>
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        className={cx("w-full max-w-md rounded-2xl border bg-surface p-5 shadow-2xl", danger ? "border-danger/40" : "border-border")}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex gap-3">
          <span className={cx("flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-base font-bold", danger ? "bg-danger/15 text-danger" : "bg-primary/15 text-primary")} aria-hidden>
            !
          </span>
          <div className="min-w-0">
            <h2 id="confirm-title" className="font-semibold">
              {title}
            </h2>
            {body && <div className="mt-1.5 text-sm leading-relaxed text-muted">{body}</div>}
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={() => onClose(false)}>ביטול</Button>
          <Button ref={confirmRef} variant={danger ? "danger-solid" : "primary"} onClick={() => onClose(true)}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
