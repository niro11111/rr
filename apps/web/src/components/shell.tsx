"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, post, setWorkspaceId } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Icon, type IconName } from "@/components/icons";
import { Wordmark } from "@/components/logo";
import { SecurityCard } from "@/components/security-card";
import { ThemeToggle } from "@/components/theme-toggle";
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

const NAV: { group: string; items: { href: string; label: string; icon: IconName }[] }[] = [
  {
    group: "פיקוד",
    items: [
      { href: "/", label: "מרכז הפיקוד", icon: "home" },
      { href: "/assistant", label: "Ask NEXUS", icon: "sparkles" },
      { href: "/missions", label: "משימות", icon: "missions" },
      { href: "/approvals", label: "מרכז אישורים", icon: "approvals" },
      { href: "/pulse", label: "Nexus Pulse", icon: "pulse" },
      { href: "/reports", label: "סיכום שבועי", icon: "report" },
    ],
  },
  {
    group: "מנועים",
    items: [
      { href: "/engines/intelligence", label: "מחקר ומודיעין", icon: "research" },
      { href: "/opportunities", label: "רדאר הזדמנויות", icon: "radar" },
      { href: "/simulations", label: "מעבדת סימולציות", icon: "simulation" },
      { href: "/engines/business", label: "ניהול עסקים", icon: "business" },
      { href: "/engines/software", label: "מפעל תוכנה", icon: "software" },
      { href: "/engines/cyber", label: "הגנה ואבטחה", icon: "shield" },
      { href: "/products", label: "מנועי מוצר", icon: "products" },
    ],
  },
  {
    group: "מערכת",
    items: [
      { href: "/knowledge", label: "כספת ידע", icon: "knowledge" },
      { href: "/learning", label: "למידה", icon: "learning" },
      { href: "/agents", label: "מרכז סוכנים", icon: "agents" },
      { href: "/autoflow", label: "AutoFlow", icon: "autoflow" },
      { href: "/audit", label: "ביקורת ועלויות", icon: "audit" },
      { href: "/integrations", label: "אינטגרציות", icon: "integrations" },
      { href: "/billing", label: "חיוב ומנוי", icon: "billing" },
      { href: "/settings", label: "הגדרות", icon: "settings" },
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
    <div className="flex items-center justify-between gap-3 border-b border-warning/30 bg-warning/10 px-4 py-2 text-sm text-warning lg:px-8">
      <span className="min-w-0 truncate">
        {state === "sent" ? (
          `נשלח קישור אימות אל ${email}.`
        ) : state === "unsent" ? (
          "לא ניתן לשלוח מייל כרגע (שירות הדואר לא הוגדר בשרת)."
        ) : (
          <>
            <span className="sm:hidden">המייל עדיין לא אומת.</span>
            <span className="hidden sm:inline">כתובת המייל {email} עדיין לא אומתה.</span>
          </>
        )}
      </span>
      <span className="flex shrink-0 gap-3">
        {state !== "sent" && (
          <button className="font-semibold hover:underline disabled:opacity-60" disabled={state === "busy"} onClick={resend}>
            <span className="sm:hidden">אמת עכשיו</span>
            <span className="hidden sm:inline">שלח קישור אימות</span>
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
      <button onClick={() => setOpen((o) => !o)} className="relative inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-surface2 text-sm text-muted hover:text-text" aria-label="התראות">
        <Icon name="bell" size={16} />
        {!!data?.unread && <span className="absolute -top-1.5 -start-1.5 rounded-full bg-danger px-1.5 text-[10px] font-bold text-on-primary">{data.unread}</span>}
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
          // Visitors without a session see the product page; deep links go to sign-in and come back.
          const path = window.location.pathname;
          router.replace(path === "/" ? "/welcome" : `/login?next=${encodeURIComponent(path)}`);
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
          <div className="px-5 py-5">
            <Link href="/" aria-label="מרכז הפיקוד">
              <Wordmark />
            </Link>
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
                        <Icon name={it.icon} size={17} className="shrink-0" />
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
          <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-bg/85 px-3 py-2.5 backdrop-blur sm:px-4 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border text-muted hover:text-text lg:hidden" onClick={() => setMenu(true)} aria-label="תפריט">
                <Icon name="menu" size={16} />
              </button>
              <div className="min-w-0 text-sm">
                <div className="truncate font-semibold">{me.workspace.name}</div>
                <div className="text-xs text-muted sm:hidden">{ROLE_HE[me.workspace.role]}</div>
              </div>
              <span className="hidden text-xs text-muted sm:inline">{ROLE_HE[me.workspace.role]}</span>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <Badge tone={me.ai.live ? "success" : "warning"} icon className="hidden md:inline-flex">
                {me.ai.live ? "AI מחובר" : "מצב הדגמה"}
              </Badge>
              <Link href="/missions/new" className="hidden rounded-lg bg-primary px-3 py-1.5 text-sm font-semibold text-on-primary hover:brightness-110 sm:inline-block">
                + משימה חדשה
              </Link>
              <ThemeToggle />
              <Notifications />
              <button
                className="rounded-lg px-2 py-1.5 text-sm text-muted hover:bg-surface2 hover:text-text sm:px-3"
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
          <main className="mx-auto w-full min-w-0 max-w-[1400px] flex-1 px-3 py-5 sm:px-4 sm:py-6 lg:px-8">{children}</main>
        </div>
      </div>
    </SessionCtx.Provider>
  );
}
