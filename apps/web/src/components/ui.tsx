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
        <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-border px-4 py-3 sm:px-5">
          <h2 className="text-[15px] font-semibold text-text">{title}</h2>
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={pad ? "p-4 sm:p-5" : ""}>{children}</div>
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
  const s = size === "sm" ? "min-h-9 px-3 py-1 text-[13px] sm:min-h-0 sm:px-2.5 sm:text-xs" : "min-h-11 px-4 py-2 text-[15px] sm:min-h-10 sm:text-sm";
  // focus-visible ring comes from globals.css
  return (
    <button {...rest} disabled={disabled || busy} className={cx("inline-flex select-none items-center justify-center gap-2 rounded-xl transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50", v, s, className)}>
      {busy && <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />}
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "secondary" }: { href: string; children: ReactNode; variant?: "primary" | "secondary" }) {
  const v = variant === "primary" ? "bg-primary text-on-primary font-semibold hover:brightness-110" : "bg-surface2 text-text border border-border hover:border-primary/50";
  return (
    <Link href={href} className={cx("inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2 text-[15px] transition active:scale-[0.98] sm:min-h-10 sm:text-sm", v)}>
      {children}
    </Link>
  );
}

const fieldBase = "min-h-11 rounded-xl border border-border bg-bg px-3.5 py-2.5 text-base text-text placeholder:text-muted/60 transition focus:border-primary focus:ring-2 focus:ring-primary/20 focus:outline-none sm:min-h-10 sm:py-2 sm:text-sm";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[13px] font-medium text-muted sm:text-xs">{label}</span>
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
    <div className="h-full rounded-2xl border border-border bg-surface p-4 transition hover:border-primary/40 active:scale-[0.99]">
      <div className="text-xs text-muted">{label}</div>
      <div className={cx("mt-2 text-2xl font-bold tabular-nums", accent)}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-col gap-4 sm:mb-6 sm:flex-row sm:flex-wrap sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-[1.6rem] font-bold leading-tight tracking-tight text-text sm:text-[1.7rem]">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-3xl text-[15px] leading-relaxed text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions flex flex-wrap items-center gap-2">{actions}</div>}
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
    <div role="tablist" className="no-scrollbar -mx-4 mb-4 flex gap-1 overflow-x-auto px-4 sm:mx-0 sm:flex-wrap sm:rounded-xl sm:border sm:border-border sm:bg-surface sm:p-1">
      {tabs.map((t) => (
        <button
          key={t.key}
          role="tab"
          aria-selected={value === t.key}
          onClick={() => onChange(t.key)}
          className={cx("shrink-0 whitespace-nowrap rounded-full border px-4 py-2 text-sm transition sm:rounded-lg sm:border-0 sm:px-3 sm:py-1.5", value === t.key ? "border-primary/40 bg-primary/10 font-medium text-primary sm:bg-surface2" : "border-border bg-surface text-muted hover:text-text sm:bg-transparent")}
        >
          {t.label}
          {t.count != null && <span className="ms-1.5 text-xs opacity-70">({t.count})</span>}
        </button>
      ))}
    </div>
  );
}

/** On phones each row becomes a card: the header text is copied into every cell as its label (CSS in globals.css). */
export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  const ref = useRef<HTMLTableElement>(null);
  useEffect(() => {
    const t = ref.current;
    if (!t) return;
    const label = () => {
      const names = [...t.tHead!.rows[0].cells].map((c) => c.textContent?.trim() ?? "");
      for (const row of t.tBodies[0].rows) {
        let i = 0;
        for (const cell of row.cells) {
          if (cell.dataset.l == null) cell.dataset.l = names[i] ?? "";
          i += cell.colSpan;
        }
      }
    };
    label();
    const mo = new MutationObserver(label);
    mo.observe(t.tBodies[0], { childList: true, subtree: true });
    return () => mo.disconnect();
  }, []);
  return (
    <div className="sm:overflow-x-auto">
      <table ref={ref} className="rtable w-full text-sm">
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
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 backdrop-blur-[2px] sm:items-start sm:overflow-y-auto sm:p-4 sm:pt-16" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cx("sheet flex max-h-[92dvh] w-full flex-col rounded-t-3xl border border-border bg-surface shadow-2xl sm:max-h-none sm:rounded-2xl", wide ? "sm:max-w-4xl" : "sm:max-w-xl")} onClick={(e) => e.stopPropagation()}>
        <div className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-border sm:hidden" aria-hidden />
        <header className="flex shrink-0 items-center justify-between border-b border-border px-5 py-3">
          <h2 className="font-semibold">{title}</h2>
          <button onClick={onClose} className="-me-2 inline-flex h-10 w-10 items-center justify-center rounded-xl text-muted hover:bg-surface2 hover:text-text" aria-label="סגור">
            ✕
          </button>
        </header>
        <div className="overflow-y-auto overscroll-contain p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">{children}</div>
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
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 backdrop-blur-[2px] sm:items-center sm:p-4" onClick={() => onClose(false)}>
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        className={cx("sheet w-full rounded-t-3xl border bg-surface p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-2xl sm:max-w-md sm:rounded-2xl sm:pb-5", danger ? "border-danger/40" : "border-border")}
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
        <div className="mt-6 flex flex-col-reverse gap-2 sm:mt-5 sm:flex-row sm:justify-end">
          <Button onClick={() => onClose(false)}>ביטול</Button>
          <Button ref={confirmRef} variant={danger ? "danger-solid" : "primary"} onClick={() => onClose(true)}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
