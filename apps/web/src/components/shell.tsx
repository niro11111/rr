"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { api, post, setWorkspaceId } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Icon, type IconName } from "@/components/icons";
import { LogoMark, Wordmark } from "@/components/logo";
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

/** Close an overlay with Escape and stop the page behind it from scrolling while it is open. */
function useOverlay(open: boolean, close: () => void) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open, close]);
}

/** Phones: render the sheet into <body>, because the blurred header would otherwise trap fixed children inside itself.
 *  Larger screens: keep it in place so it opens as a dropdown under its button. */
function Layer({ children }: { children: ReactNode }) {
  const phone = typeof window !== "undefined" && window.matchMedia("(max-width: 639px)").matches;
  return phone ? createPortal(children, document.body) : <>{children}</>;
}

const iconBtn = "relative inline-flex h-10 w-10 items-center justify-center rounded-xl text-muted transition hover:bg-surface2 hover:text-text active:scale-95";

function Notifications() {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  useOverlay(open, close);
  const { data, reload } = useApi<{ items: any[]; unread: number }>("/notifications", { poll: 20000 });
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} className={iconBtn} aria-label={`התראות${data?.unread ? ` (${data.unread} חדשות)` : ""}`} aria-expanded={open}>
        <Icon name="bell" size={20} />
        {!!data?.unread && <span className="absolute top-1 end-1 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] font-bold leading-4 text-on-primary">{data.unread > 9 ? "9+" : data.unread}</span>}
      </button>
      {open && (
        <Layer>
          <div className="fixed inset-0 z-40 bg-black/40 sm:bg-transparent" onClick={close} />
          <div className="sheet fixed inset-x-0 bottom-0 z-50 max-h-[80dvh] overflow-hidden rounded-t-3xl border border-border bg-surface shadow-2xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:end-0 sm:mt-2 sm:w-96 sm:rounded-2xl">
            <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-border sm:hidden" aria-hidden />
            <div className="flex items-center justify-between border-b border-border px-5 py-3">
              <span className="font-semibold">התראות</span>
              <button
                className="text-sm text-primary hover:underline"
                onClick={async () => {
                  await post("/notifications/read-all");
                  reload();
                }}
              >
                סמן הכל כנקרא
              </button>
            </div>
            <ul className="max-h-[calc(80dvh-4rem)] divide-y divide-border/60 overflow-auto pb-[env(safe-area-inset-bottom)] sm:max-h-96">
              {(data?.items ?? []).length === 0 && <li className="p-5 text-sm text-muted">אין התראות</li>}
              {(data?.items ?? []).map((n) => (
                <li key={n.id} className={cx(!n.read && "bg-primary/5")}>
                  <Link href={n.link || "#"} onClick={close} className="block px-5 py-3 text-sm active:bg-surface2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{n.title}</span>
                      <span className="shrink-0 text-xs text-muted">{ago(n.created_at)}</span>
                    </div>
                    {n.body && <div className="mt-0.5 line-clamp-2 text-xs text-muted">{n.body}</div>}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </Layer>
      )}
    </div>
  );
}

function initials(name: string, email: string) {
  const parts = (name || email).trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
}

function AccountMenu({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  useOverlay(open, close);
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} className="ms-1 flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-primary to-secondary text-xs font-bold text-on-primary transition active:scale-95" aria-label="החשבון שלי" aria-expanded={open}>
        {initials(me.user.name, me.user.email)}
      </button>
      {open && (
        <Layer>
          <div className="fixed inset-0 z-40 bg-black/40 sm:bg-transparent" onClick={close} />
          <div className="sheet fixed inset-x-0 bottom-0 z-50 rounded-t-3xl border border-border bg-surface pb-[env(safe-area-inset-bottom)] shadow-2xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:end-0 sm:mt-2 sm:w-80 sm:rounded-2xl sm:pb-0">
            <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-border sm:hidden" aria-hidden />
            <div className="flex items-center gap-3 border-b border-border px-5 py-4">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-primary to-secondary text-sm font-bold text-on-primary">{initials(me.user.name, me.user.email)}</span>
              <div className="min-w-0">
                <div className="truncate font-semibold">{me.user.name || me.user.email}</div>
                <div className="ltr truncate text-xs text-muted">{me.user.email}</div>
              </div>
            </div>
            <div className="space-y-1 p-2">
              <div className="flex items-center justify-between rounded-xl px-3 py-2.5 text-sm">
                <span className="text-muted">סביבת עבודה</span>
                <span className="min-w-0 truncate font-medium">
                  {me.workspace.name} · {ROLE_HE[me.workspace.role]}
                </span>
              </div>
              <div className="flex items-center justify-between rounded-xl px-3 py-2.5 text-sm">
                <span className="text-muted">מצב AI</span>
                <Badge tone={me.ai.live ? "success" : "warning"} icon>
                  {me.ai.live ? "מחובר" : "מצב הדגמה"}
                </Badge>
              </div>
              <div className="flex items-center justify-between rounded-xl px-3 py-1.5 text-sm">
                <span className="text-muted">ערכת צבעים</span>
                <ThemeToggle />
              </div>
              <Link href="/settings" onClick={close} className="flex items-center gap-3 rounded-xl px-3 py-3 text-sm hover:bg-surface2 active:bg-surface2">
                <Icon name="settings" size={18} className="text-muted" /> הגדרות ואבטחה
              </Link>
              <Link href="/billing" onClick={close} className="flex items-center gap-3 rounded-xl px-3 py-3 text-sm hover:bg-surface2 active:bg-surface2">
                <Icon name="billing" size={18} className="text-muted" /> חיוב ומנוי
              </Link>
              <button onClick={onLogout} className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm text-danger hover:bg-danger/10 active:bg-danger/10">
                <Icon name="logout" size={18} /> יציאה
              </button>
            </div>
          </div>
        </Layer>
      )}
    </div>
  );
}

/** Phone navigation: the four places people go most, a raised "new mission" action, and "more" for the full menu. */
function TabBar({ active, onMore, pending }: { active: (href: string) => boolean; onMore: () => void; pending: number }) {
  const tab = (href: string, label: string, icon: IconName, badge?: number) => (
    <Link href={href} aria-current={active(href) ? "page" : undefined} className={cx("relative flex flex-1 flex-col items-center gap-0.5 pt-2 pb-1.5 text-[11px] font-medium transition active:scale-95", active(href) ? "text-primary" : "text-muted")}>
      <span className="relative">
        <Icon name={icon} size={22} />
        {!!badge && <span className="absolute -top-1.5 -end-2.5 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] font-bold leading-4 text-on-primary">{badge > 9 ? "9+" : badge}</span>}
      </span>
      {label}
    </Link>
  );
  return (
    <nav aria-label="ניווט ראשי" className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-lg lg:hidden">
      <div className="mx-auto flex max-w-xl items-end">
        {tab("/", "בית", "home")}
        {tab("/missions", "משימות", "missions")}
        <Link href="/missions/new" aria-label="משימה חדשה" className="flex flex-1 flex-col items-center pb-1.5">
          <span className="-mt-5 flex h-13 w-13 items-center justify-center rounded-2xl bg-primary text-on-primary shadow-lg shadow-primary/30 ring-4 ring-bg transition active:scale-95">
            <Icon name="plus" size={26} />
          </span>
          <span className="mt-0.5 text-[11px] font-medium text-muted">חדשה</span>
        </Link>
        {tab("/approvals", "אישורים", "approvals", pending)}
        <button onClick={onMore} className="flex flex-1 flex-col items-center gap-0.5 pt-2 pb-1.5 text-[11px] font-medium text-muted transition active:scale-95">
          <Icon name="menu" size={22} />
          עוד
        </button>
      </div>
    </nav>
  );
}

function PendingApprovals({ children }: { children: (n: number) => ReactNode }) {
  const { data } = useApi<{ items: { status: string }[] }>("/approvals?status=pending", { poll: 30000 });
  return <>{children(data?.items.filter((a) => a.status === "pending").length ?? 0)}</>;
}

export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [failed, setFailed] = useState(false);
  const [menu, setMenu] = useState(false);
  const closeMenu = useCallback(() => setMenu(false), []);
  useOverlay(menu, closeMenu);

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
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4 text-sm text-muted">
        <span className="h-8 w-8 animate-spin rounded-full border-[3px] border-primary border-t-transparent" aria-hidden />
        {failed ? "מעביר להתחברות…" : "טוען את סביבת העבודה…"}
      </div>
    );
  }

  const active = (href: string) => (href === "/" ? pathname === "/" : href === "/missions" ? pathname === "/missions" || (pathname.startsWith("/missions/") && pathname !== "/missions/new") : pathname.startsWith(href));
  const logout = async () => {
    await post("/auth/logout").catch(() => null);
    setWorkspaceId(null);
    router.replace("/login");
  };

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
      <div className="flex min-h-dvh overflow-x-clip">
        <aside
          aria-label="תפריט"
          className={cx(
            "fixed inset-y-0 start-0 z-50 flex w-[86vw] max-w-80 shrink-0 flex-col border-e border-border bg-surface transition-transform duration-300 ease-out lg:static lg:z-auto lg:w-64 lg:translate-x-0 lg:transition-none",
            menu ? "translate-x-0 shadow-2xl" : "translate-x-full lg:translate-x-0",
          )}
        >
          <div className="flex items-center justify-between px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-4">
            <Link href="/" aria-label="מרכז הפיקוד" onClick={closeMenu}>
              <Wordmark />
            </Link>
            <button className={cx(iconBtn, "lg:hidden")} onClick={closeMenu} aria-label="סגור תפריט">
              <Icon name="close" size={20} />
            </button>
          </div>
          <nav className="flex-1 space-y-5 overflow-y-auto overscroll-contain px-3 pb-6">
            {NAV.map((g) => (
              <div key={g.group}>
                <div className="px-3 pb-1.5 text-xs font-semibold text-muted/80">{g.group}</div>
                <ul className="space-y-0.5">
                  {g.items.map((it) => (
                    <li key={it.href}>
                      <Link
                        href={it.href}
                        aria-current={active(it.href) ? "page" : undefined}
                        onClick={closeMenu}
                        className={cx("flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] transition lg:py-2 lg:text-sm", active(it.href) ? "bg-primary/10 font-medium text-primary" : "text-muted hover:bg-surface2 hover:text-text active:bg-surface2")}
                      >
                        <Icon name={it.icon} size={18} className="shrink-0" />
                        {it.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
          <div className="border-t border-border px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] text-xs text-muted lg:hidden">
            {me.workspace.name} · {ROLE_HE[me.workspace.role]}
          </div>
        </aside>
        <div className={cx("fixed inset-0 z-40 bg-black/50 backdrop-blur-[2px] transition-opacity duration-300 lg:hidden", menu ? "opacity-100" : "pointer-events-none opacity-0")} onClick={closeMenu} aria-hidden />

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 border-b border-border bg-bg/85 pt-[env(safe-area-inset-top)] backdrop-blur-lg">
            <div className="flex h-14 items-center justify-between gap-3 px-3 sm:px-4 lg:h-16 lg:px-8">
              <div className="flex min-w-0 items-center gap-2.5">
                <Link href="/" className="lg:hidden" aria-label="מרכז הפיקוד">
                  <LogoMark size={32} />
                </Link>
                <div className="min-w-0 leading-tight">
                  <div className="truncate text-[15px] font-semibold">{me.workspace.name}</div>
                  <div className="text-xs text-muted">{ROLE_HE[me.workspace.role]}</div>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-1 sm:gap-2">
                <span className="hidden md:block">
                  <Badge tone={me.ai.live ? "success" : "warning"} icon>
                    {me.ai.live ? "AI מחובר" : "מצב הדגמה"}
                  </Badge>
                </span>
                <Link href="/missions/new" className="hidden items-center gap-1.5 rounded-xl bg-primary px-3.5 py-2 text-sm font-semibold text-on-primary transition hover:brightness-110 lg:inline-flex">
                  <Icon name="plus" size={16} /> משימה חדשה
                </Link>
                <Notifications />
                <AccountMenu me={me} onLogout={logout} />
              </div>
            </div>
          </header>
          {me.user.email_verified === false && <VerifyEmailBanner email={me.user.email} />}
          <main className="mx-auto w-full min-w-0 max-w-[1400px] flex-1 px-4 pt-5 pb-[calc(6rem+env(safe-area-inset-bottom))] sm:px-5 sm:pt-6 lg:px-8 lg:pb-10">{children}</main>
        </div>
        <PendingApprovals>{(n) => <TabBar active={active} onMore={() => setMenu(true)} pending={n} />}</PendingApprovals>
      </div>
    </SessionCtx.Provider>
  );
}
