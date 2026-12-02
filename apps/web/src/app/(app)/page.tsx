"use client";

import Link from "next/link";
import { BarChart, Ring } from "@/components/charts";
import { Badge, Card, DemoNotice, Empty, ErrorBox, Kpi, LinkButton, Loading, PageHeader, StatusBadge } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { ACTION_HE, ago, APPROVAL_KIND_HE, ENGINE_HE, he, RISK_HE, usd } from "@/lib/i18n";

export default function CommandCenter() {
  const { data, error, loading } = useApi<any>("/dashboard", { poll: 8000 });
  if (loading && !data) return <Loading />;
  if (error && !data) return <ErrorBox error={error} />;
  const d = data!;
  const k = d.kpis;

  return (
    <div className="space-y-6">
      <PageHeader
        title="מרכז הפיקוד"
        subtitle="תמונת מצב: משימות פעילות, אישורים ממתינים, הזדמנויות, תקציב ובריאות המנועים."
        actions={
          <>
            <LinkButton href="/products">מנועי מוצר</LinkButton>
            <LinkButton href="/opportunities">צייד הזדמנויות</LinkButton>
            <LinkButton href="/missions/new" variant="primary">
              + משימה חדשה
            </LinkButton>
          </>
        }
      />
      <DemoNotice ai={d.ai} />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="משימות פעילות" value={k.active_missions} tone="primary" href="/missions" />
        <Kpi label="ממתינים לאישור" value={k.pending_approvals} tone={k.pending_approvals ? "warning" : "neutral"} href="/approvals" />
        <Kpi label="הזדמנויות" value={k.opportunities} href="/opportunities" />
        <Kpi label="פוטנציאל גבוה (75+)" value={k.high_potential} tone="success" href="/opportunities" />
        <Kpi label="הוצאה החודש" value={usd(k.month_spend_usd)} sub={`מתוך ${usd(k.monthly_budget_usd, 0)}`} href="/audit" />
        <div className="rounded-2xl border border-border bg-surface p-4">
          <Ring pct={k.budget_used_pct} label="ניצול תקציב חודשי" />
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="פעילות — משימות שנוצרו ב-7 ימים" className="xl:col-span-2">
          <BarChart data={d.activity.map((a: any) => ({ label: a.day.slice(5).split("-").reverse().join("/"), value: a.missions }))} valueLabel="משימות" integer format={(v) => String(Math.round(v))} />
        </Card>
        <Card title="דופק המנועים">
          <ul className="space-y-2">
            {d.pulse.map((p: any) => (
              <li key={p.engine}>
                <Link href={p.engine === "opportunity" ? "/opportunities" : p.engine === "simulation" ? "/simulations" : `/engines/${p.engine}`} className="flex items-center justify-between rounded-lg px-2 py-1.5 hover:bg-surface2">
                  <span className="text-sm">{p.he}</span>
                  <span className="flex items-center gap-2">
                    {p.running > 0 && <span className="text-xs text-muted">{p.running} פעילות</span>}
                    <Badge tone={p.health === "active" ? "primary" : p.health === "degraded" ? "danger" : "neutral"} icon>
                      {p.health === "active" ? "פעיל" : p.health === "degraded" ? "תקלה" : "רגוע"}
                    </Badge>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="משימות אחרונות" className="xl:col-span-2" actions={<Link className="text-xs text-primary hover:underline" href="/missions">לכל המשימות</Link>}>
          {d.recent_missions.length === 0 ? (
            <Empty action={<LinkButton href="/missions/new" variant="primary">צור משימה ראשונה</LinkButton>}>עדיין אין משימות. התחל מפקודה בשפה חופשית — NEXUS יבנה תוכנית ויבקש אישור.</Empty>
          ) : (
            <ul className="divide-y divide-border/60">
              {d.recent_missions.map((m: any) => (
                <li key={m.id}>
                  <Link href={`/missions/${m.id}`} className="flex items-center justify-between gap-3 py-2.5 hover:text-primary">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium">
                        <span className="text-muted">#{m.number}</span> {m.title}
                      </div>
                      <div className="text-xs text-muted">
                        {he(ENGINE_HE, m.engine)} · {ago(m.updated_at)} · {usd(m.spent_usd)} / {usd(m.budget_limit_usd)}
                      </div>
                    </div>
                    <StatusBadge status={m.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="תור אישורים" actions={<Link className="text-xs text-primary hover:underline" href="/approvals">למרכז האישורים</Link>}>
          {d.approval_queue.length === 0 ? (
            <Empty>אין פעולות שממתינות לאישור.</Empty>
          ) : (
            <ul className="space-y-2">
              {d.approval_queue.map((a: any) => (
                <li key={a.id}>
                  <Link href="/approvals" className="block rounded-lg border border-border p-3 hover:border-warning/50">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs text-muted">{he(APPROVAL_KIND_HE, a.kind)}</span>
                      <Badge tone={a.risk === "high" || a.risk === "critical" ? "danger" : a.risk === "medium" ? "warning" : "neutral"} icon>
                        סיכון {he(RISK_HE, a.risk)}
                      </Badge>
                    </div>
                    <div className="mt-1 text-sm font-medium">{a.title}</div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="התראות פתוחות">
          {d.alerts.length === 0 ? (
            <Empty>אין התראות פתוחות.</Empty>
          ) : (
            <ul className="space-y-2">
              {d.alerts.map((n: any) => (
                <li key={n.id} className="flex items-start gap-2 text-sm">
                  <Badge tone={n.severity === "danger" ? "danger" : "warning"} icon>
                    {n.severity === "danger" ? "קריטי" : "אזהרה"}
                  </Badge>
                  <Link href={n.link || "#"} className="hover:text-primary">
                    {n.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="יומן פעילות" actions={<Link className="text-xs text-primary hover:underline" href="/audit">יומן מלא</Link>}>
          <ul className="space-y-1.5 text-sm">
            {d.audit_feed.map((e: any) => (
              <li key={e.id} className="flex items-center justify-between gap-3">
                <span className="truncate">
                  <span className="text-text">{ACTION_HE[e.action] ?? e.action}</span>
                  <span className="ms-2 text-xs text-muted">{e.actor}</span>
                </span>
                <span className="shrink-0 text-xs text-muted">{ago(e.timestamp)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
