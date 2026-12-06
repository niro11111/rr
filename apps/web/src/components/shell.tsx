"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, post, setWorkspaceId } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { SecurityCard } from "@/components/security-card";
import { ago, ROLE_HE } from "@/lib/i18n";
import { Badge, cx } from "./ui";

export type Me = {
  user: { id: string; email: string; name: string; mfa?: boolean; email_verified?: boolean };
  workspace: { id: string; name: string; role: string; monthly_budget_usd: number; locale: string; require_mfa?: boolean };
  workspaces: { id: string; name: string; role: string }[];
  ai: { provider: string; live: boolean; model_high: string; model_low: string; web_search: boolean };
};

const SessionCtx = createContext<{ me: Me; reload: () => void } | null>(null);

export function useSession() {
  const s = useContext(SessionCtx);
  if (!s) throw new Error("useSession outside AppShell");
  return s;
}

const RANK: Record<string, number> = { viewer: 0, operator: 1, admin: 2, owner: 3 };
export function useCan(min: "viewer" | "operator" | "admin" | "owner") {
  const { me } = useSession();
  return (RANK[me.workspace.role] ?? 0) >= RANK[min];
}

const NAV: { group: string; items: { href: string; label: string; icon: string }[] }[] = [
  {
    group: "פיקוד",
    items: [
      { href: "/", label: "מרכז הפיקוד", icon: "◎" },
      { href: "/assistant", label: "Ask NEXUS", icon: "✧" },
      { href: "/missions", label: "משימות", icon: "▤" },
      { href: "/approvals", label: "מרכז אישורים", icon: "✓" },
      { href: "/pulse", label: "Nexus Pulse", icon: "♥" },
      { href: "/reports", label: "סיכום שבועי", icon: "☰" },
    ],
  },
  {
    group: "מנועים",
    items: [
      { href: "/engines/intelligence", label: "מחקר ומודיעין", icon: "⌕" },
      { href: "/opportunities", label: "רדאר הזדמנויות", icon: "◈" },
      { href: "/simulations", label: "מעבדת סימולציות", icon: "∿" },
      { href: "/engines/business", label: "ניהול עסקים", icon: "▦" },
      { href: "/engines/software", label: "מפעל תוכנה", icon: "⌘" },
      { href: "/engines/cyber", label: "הגנה ואבטחה", icon: "⛨" },
      { href: "/products", label: "מנועי מוצר", icon: "❖" },
    ],
  },
  {
    group: "מערכת",
    items: [
      { href: "/knowledge", label: "כספת ידע", icon: "▣" },
      { href: "/learning", label: "למידה", icon: "✦" },
      { href: "/agents", label: "מרכז סוכנים", icon: "◉" },
      { href: "/autoflow", label: "AutoFlow", icon: "↻" },
      { href: "/audit", label: "ביקורת ועלויות", icon: "≣" },
      { href: "/integrations", label: "אינטגרציות", icon: "⇄" },
      { href: "/billing", label: "חיוב ומנוי", icon: "₪" },
      { href: "/settings", label: "הגדרות", icon: "⚙" },
    ],
  },
];

function VerifyEmailBanner({ email }: { email: string }) {
  const [state, setState] = useState<"" | "busy" | "sent" | "unsent" | "hidden">("");
  if (state === "hidden") return null;
  const resend = async () => {
    setState("busy");
    const r = await post<{ sent: boolean; verified: boolean }>("/auth/email/resend").catch(() => null);
    setState(r?.verified ? "hidden" : r?.sent ? "sent" : "unsent");
  };
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-warning/30 bg-warning/10 px-4 py-2 text-sm text-warning lg:px-8">
      <span>
        {state === "sent"
          ? `נשלח קישור אימות אל ${email}.`
          : state === "unsent"
            ? "לא ניתן לשלוח מייל כרגע (שירות הדואר לא הוגדר בשרת)."
            : `כתובת המייל ${email} עדיין לא אומתה.`}
      </span>
      <span className="flex gap-3">
        {state !== "sent" && (
          <button className="font-semibold hover:underline disabled:opacity-60" disabled={state === "busy"} onClick={resend}>
            שלח קישור אימות
          </button>
        )}
        <button className="text-warning/80 hover:underline" onClick={() => setState("hidden")} aria-label="הסתר">
          ✕
        </button>
      </span>
    </div>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const { data, reload } = useApi<{ items: any[]; unread: number }>("/notifications", { poll: 20000 });
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} className="relative rounded-lg border border-border bg-surface2 px-3 py-1.5 text-sm text-muted hover:text-text" aria-label="התראות">
        🔔
        {!!data?.unread && <span className="absolute -top-1.5 -start-1.5 rounded-full bg-danger px-1.5 text-[10px] font-bold text-bg">{data.unread}</span>}
      </button>
      {open && (
        <div className="absolute end-0 z-40 mt-2 w-96 max-w-[90vw] rounded-xl border border-border bg-surface shadow-2xl">
          <div className="flex items-center justify-between border-b border-border px-4 py-2 text-sm">
            <span className="font-semibold">התראות</span>
            <button
              className="text-xs text-primary hover:underline"
              onClick={async () => {
                await post("/notifications/read-all");
                reload();
              }}
            >
              סמן הכל כנקרא
            </button>
          </div>
          <ul className="max-h-96 divide-y divide-border/60 overflow-auto">
            {(data?.items ?? []).length === 0 && <li className="p-4 text-sm text-muted">אין התראות</li>}
            {(data?.items ?? []).map((n) => (
              <li key={n.id} className={cx("px-4 py-2.5 text-sm", !n.read && "bg-surface2/50")}>
                <Link href={n.link || "#"} onClick={() => setOpen(false)} className="block">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{n.title}</span>
                    <span className="text-xs text-muted">{ago(n.created_at)}</span>
                  </div>
                  {n.body && <div className="mt-0.5 line-clamp-2 text-xs text-muted">{n.body}</div>}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [failed, setFailed] = useState(false);
  const [menu, setMenu] = useState(false);

  const load = useCallback(
    (): Promise<void> =>
      api<Me>("/auth/me").then(
        (m) => {
          setWorkspaceId(m.workspace.id);
          setMe(m);
        },
        () => {
          setFailed(true);
          router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
        },
      ),
    [router],
  );

  useEffect(() => {
    load();
    const onUnauth = () => router.replace("/login");
    window.addEventListener("nexus:unauthorized", onUnauth);
    return () => window.removeEventListener("nexus:unauthorized", onUnauth);
  }, [load, router]);

  if (!me) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted">
        {failed ? "מעביר להתחברות…" : "טוען את סביבת העבודה…"}
      </div>
    );
  }

  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  if (me.workspace.require_mfa && !me.user.mfa) {
    return (
      <SessionCtx.Provider value={{ me, reload: load }}>
        <div className="mx-auto max-w-xl space-y-4 p-6 pt-16">
          <h1 className="text-xl font-bold">נדרש אימות דו-שלבי</h1>
          <p className="text-sm text-muted">סביבת העבודה {me.workspace.name} מחייבת אימות דו-שלבי לכל החברים. הפעל אותו כדי להמשיך.</p>
          <SecurityCard onChange={load} />
        </div>
      </SessionCtx.Provider>
    );
  }

  return (
    <SessionCtx.Provider value={{ me, reload: load }}>
      <div className="flex min-h-screen overflow-x-clip">
        <aside className={cx("fixed inset-y-0 start-0 z-30 w-64 shrink-0 overflow-y-auto border-e border-border bg-surface transition-transform lg:static lg:translate-x-0", menu ? "translate-x-0" : "translate-x-full lg:translate-x-0")}>
          <div className="flex items-center gap-2 px-5 py-5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-secondary text-lg font-black text-bg">N</div>
            <div>
              <div className="text-sm font-black tracking-wider">INSTINCT NEXUS</div>
              <div className="text-[11px] text-muted">AI Operating Intelligence</div>
            </div>
          </div>
          <nav className="space-y-5 px-3 pb-6">
            {NAV.map((g) => (
              <div key={g.group}>
                <div className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted/70">{g.group}</div>
                <ul className="space-y-0.5">
                  {g.items.map((it) => (
                    <li key={it.href}>
                      <Link
                        href={it.href}
                        aria-current={active(it.href) ? "page" : undefined}
                        onClick={() => setMenu(false)}
                        className={cx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition", active(it.href) ? "bg-primary/10 text-primary" : "text-muted hover:bg-surface2 hover:text-text")}
                      >
                        <span className="w-4 text-center" aria-hidden>
                          {it.icon}
                        </span>
                        {it.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
        </aside>
        {menu && <div className="fixed inset-0 z-20 bg-black/50 lg:hidden" onClick={() => setMenu(false)} />}

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-bg/85 px-4 py-3 backdrop-blur lg:px-8">
            <div className="flex items-center gap-3">
              <button className="rounded-lg border border-border px-2.5 py-1.5 text-sm lg:hidden" onClick={() => setMenu(true)} aria-label="תפריט">
                ☰
              </button>
              <div className="text-sm">
                <span className="font-semibold">{me.workspace.name}</span>
                <span className="ms-2 text-xs text-muted">{ROLE_HE[me.workspace.role]}</span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone={me.ai.live ? "success" : "warning"} icon>
                {me.ai.live ? "AI מחובר" : "מצב הדגמה"}
              </Badge>
              <Link href="/missions/new" className="hidden rounded-lg bg-primary px-3 py-1.5 text-sm font-semibold text-bg hover:brightness-110 sm:inline-block">
                + משימה חדשה
              </Link>
              <Notifications />
              <button
                className="rounded-lg px-3 py-1.5 text-sm text-muted hover:bg-surface2 hover:text-text"
                title={me.user.email}
                onClick={async () => {
                  await post("/auth/logout").catch(() => null);
                  setWorkspaceId(null);
                  router.replace("/login");
                }}
              >
                יציאה
              </button>
            </div>
          </header>
          {me.user.email_verified === false && <VerifyEmailBanner email={me.user.email} />}
          <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 lg:px-8">{children}</main>
        </div>
      </div>
    </SessionCtx.Provider>
  );
}
