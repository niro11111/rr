"use client";

import Link from "next/link";
import { useState } from "react";
import { BarChart } from "@/components/charts";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Kpi, Loading, Mono, Notice, PageHeader, Table, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ACTION_HE, ENGINE_HE, he, num, STATUS_HE, usd, when } from "@/lib/i18n";

const KPI_HE: Record<string, string> = {
  mission_completion: "השלמת משימות",
  cycle_time: "זמן מחזור",
  accepted_output: "תוצרים שעברו בדיקה",
  rework: "שיעור תיקונים (Rework)",
  evidence_coverage: "כיסוי ראיות",
  cost_per_mission: "עלות למשימה",
  approval_latency: "זמן המתנה לאישור",
  workflow_reliability: "אמינות אוטומציות",
  opportunity_validation: "הזדמנויות בבדיקת לקוח",
};

function fmt(v: number | null, unit: string) {
  if (v == null) return "—";
  if (unit === "%") return `${num(v)}%`;
  if (unit === "$") return usd(v, 4);
  if (unit === "h") return `${num(v)} ש׳`;
  return num(v);
}

type Tab = "kpis" | "ops" | "incidents" | "kill";

export default function Pulse() {
  const [tab, setTab] = useState<Tab>("kpis");
  const [days, setDays] = useState(30);
  const k = useApi<any>(`/metrics/kpis?days=${days}`);
  const o = useApi<any>(`/metrics/observability?days=${Math.min(days, 90)}`, { poll: 15000 });
  const inc = useApi<any>("/incidents");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nexus Pulse"
        subtitle="המערכת מודדת את עצמה: מדדי הצלחה, שימוש ועלות, שגיאות, תקלות ומתג חירום."
        actions={
          <div className="flex items-center gap-2 text-sm">
            <span className="text-muted">תקופה</span>
            {[7, 30, 90].map((d) => (
              <Button key={d} size="sm" variant={d === days ? "primary" : "secondary"} onClick={() => setDays(d)}>
                {d} ימים
              </Button>
            ))}
          </div>
        }
      />
      {o.data?.kill_switch && (o.data.kill_switch.all || o.data.kill_switch.engines.length > 0 || o.data.kill_switch.workflows) && (
        <Notice tone="danger">! מתג חירום פעיל — {o.data.kill_switch.all ? "כל פעילות ה-AI עצורה" : [...o.data.kill_switch.engines.map((e: string) => ENGINE_HE[e] ?? e), ...(o.data.kill_switch.workflows ? ["אוטומציות"] : [])].join(", ")}</Notice>
      )}
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "kpis", label: "מדדי הצלחה" },
          { key: "ops", label: "שימוש ותפעול" },
          { key: "incidents", label: "דוחות תקלה", count: inc.data?.items.length },
          { key: "kill", label: "מתג חירום" },
        ]}
      />
      {tab === "kpis" && <Kpis q={k} />}
      {tab === "ops" && <Ops q={o} />}
      {tab === "incidents" && <Incidents q={inc} />}
      {tab === "kill" && <KillSwitch state={o.data?.kill_switch} onChange={o.reload} />}
    </div>
  );
}

function Kpis({ q }: { q: any }) {
  if (q.loading && !q.data) return <Loading />;
  if (!q.data) return <ErrorBox error={q.error} />;
  return (
    <>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {q.data.items.map((i: any) => (
          <Kpi key={i.key} label={KPI_HE[i.key] ?? i.key} value={fmt(i.value, i.unit)} sub={i.detail} />
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <Kpi label="משימות בתקופה" value={q.data.extra.missions} />
        <Kpi label="נחסמו לפחות פעם אחת" value={q.data.extra.blocked_pct == null ? "—" : `${num(q.data.extra.blocked_pct)}%`} />
        <Kpi label="טענות עובדתיות ללא מקור" value={q.data.extra.unsupported_claims} tone={q.data.extra.unsupported_claims ? "warning" : "neutral"} />
      </div>
      <p className="text-xs text-muted">היעד בתקופת ה-pilot: למדוד baseline ואז לשפר. ציון AI לבדו אינו מספיק — הזדמנות נחשבת מאומתת רק כשהגיעה לבדיקת לקוח.</p>
    </>
  );
}

function Ops({ q }: { q: any }) {
  if (q.loading && !q.data) return <Loading />;
  if (!q.data) return <ErrorBox error={q.error} />;
  const d = q.data;
  const engines = Object.entries(d.usage.by_engine).map(([k, v]: any) => ({ label: ENGINE_HE[k] ?? k, value: v.cost_usd }));
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="הוצאה החודש" value={usd(d.budget.month_spend_usd)} sub={`מתוך ${usd(d.budget.monthly_budget_usd, 0)}`} />
        <Kpi label="תחזית לסוף החודש" value={usd(d.budget.forecast_usd)} tone={d.budget.forecast_over ? "danger" : "neutral"} sub={d.budget.forecast_over ? "צפויה חריגה מהתקציב" : "בתוך התקציב"} />
        <Kpi label="עלות לתוצר" value={d.budget.cost_per_deliverable_usd == null ? "—" : usd(d.budget.cost_per_deliverable_usd, 4)} />
        <Kpi label="שיעור שגיאות סוכנים" value={d.tools.error_rate_pct == null ? "—" : `${num(d.tools.error_rate_pct)}%`} sub={`${d.tools.errors} מתוך ${d.tools.agent_runs} ריצות`} tone={d.tools.errors ? "warning" : "neutral"} />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="עלות לפי מנוע">{engines.length ? <BarChart data={engines} valueLabel="USD" format={(v) => usd(v, 3)} /> : <Empty>אין שימוש בתקופה</Empty>}</Card>
        <Card title="שימוש לפי מודל">
          {Object.keys(d.usage.by_model).length ? (
            <Table head={["מודל", "קריאות", "טוקנים", "עלות"]}>
              {Object.entries(d.usage.by_model).map(([m, v]: any) => (
                <tr key={m}>
                  <td>
                    <Mono>{m}</Mono>
                  </td>
                  <td>{num(v.calls)}</td>
                  <td>{num(v.tokens)}</td>
                  <td>{usd(v.cost_usd, 4)}</td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty>אין שימוש בתקופה</Empty>
          )}
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="כלים וזמני תגובה">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">זמן תגובה p50</dt>
            <dd>{d.tools.latency_p50_ms == null ? "—" : `${num(d.tools.latency_p50_ms)}ms`}</dd>
            <dt className="text-muted">זמן תגובה p95</dt>
            <dd>{d.tools.latency_p95_ms == null ? "—" : `${num(d.tools.latency_p95_ms)}ms`}</dd>
            <dt className="text-muted">קריאות כלים</dt>
            <dd>{num(d.tools.tool_calls)}</dd>
          </dl>
          {d.tools.top_errors.length > 0 && (
            <ul className="mt-3 space-y-1 border-t border-border pt-3 text-xs">
              {d.tools.top_errors.map((e: any) => (
                <li key={e.error} className="flex justify-between gap-2">
                  <span className="ltr min-w-0 truncate text-start">{e.error}</span>
                  <span className="text-muted">×{e.count}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="תור עבודות ואוטומציות">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">עבודות</dt>
            <dd>{num(d.jobs.total)}</dd>
            <dt className="text-muted">ניסיונות חוזרים</dt>
            <dd>{num(d.jobs.retries)}</dd>
            <dt className="text-muted">Dead-letter</dt>
            <dd className={d.jobs.dead ? "text-danger" : ""}>{num(d.jobs.dead)}</dd>
            <dt className="text-muted">ממתינות בתור</dt>
            <dd>{num(d.jobs.queued)}</dd>
            <dt className="text-muted">אוטומציות פעילות</dt>
            <dd>{num(d.workflows.enabled)}</dd>
            <dt className="text-muted">הושבתו אוטומטית</dt>
            <dd className={d.workflows.disabled_auto ? "text-warning" : ""}>{num(d.workflows.disabled_auto)}</dd>
          </dl>
          {d.workflows.schedule_drift.length > 0 && (
            <Notice tone="warning">
              ! איחור בתזמון: {d.workflows.schedule_drift.map((w: any) => `${w.workflow} (${w.late_minutes} דק׳)`).join(", ")}
            </Notice>
          )}
        </Card>
        <Card title="אירועי אבטחה">
          {Object.keys(d.security).length ? (
            <ul className="space-y-1 text-sm">
              {Object.entries(d.security).map(([a, n]: any) => (
                <li key={a} className="flex justify-between">
                  <span>{he(ACTION_HE, a)}</span>
                  <Badge tone={a === "access.denied" || a === "auth.login_failed" || a === "approval.hash_mismatch" ? "warning" : "neutral"}>{n}</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>אין אירועים בתקופה</Empty>
          )}
        </Card>
      </div>
    </div>
  );
}

function Incidents({ q }: { q: any }) {
  if (q.loading && !q.data) return <Loading />;
  if (!q.data) return <ErrorBox error={q.error} />;
  if (!q.data.items.length) return <Empty>אין תקלות פתוחות. משימות שנכשלו או נחסמו, עבודות dead-letter ואוטומציות שהושבתו יופיעו כאן כדוח תקלה.</Empty>;
  return (
    <div className="space-y-4">
      {q.data.items.map((i: any) => (
        <Card
          key={i.incident_id}
          title={
            <span className="flex flex-wrap items-center gap-2">
              <Mono>{i.incident_id}</Mono>
              <Badge tone={i.status === "blocked" ? "warning" : "danger"} icon>
                {he(STATUS_HE, i.status)}
              </Badge>
              {i.affected_mission && (
                <Link href={`/missions/${i.affected_mission.id}`} className="text-sm text-primary hover:underline">
                  #{i.affected_mission.number} {i.affected_mission.title}
                </Link>
              )}
            </span>
          }
          actions={<span className="text-xs text-muted">{when(i.timestamp)}</span>}
        >
          <dl className="grid gap-x-4 gap-y-2 text-sm md:grid-cols-[10rem_1fr]">
            <dt className="text-muted">היקף</dt>
            <dd>
              <Mono>{i.scope}</Mono>
            </dd>
            <dt className="text-muted">שגיאה</dt>
            <dd className="ltr text-start break-words">{i.error || "—"}</dd>
            <dt className="text-muted">ניסיונות חוזרים</dt>
            <dd>{i.attempted_retries}</dd>
            <dt className="text-muted">השערת שורש</dt>
            <dd>{i.root_cause_hypothesis}</dd>
            {i.evidence.length > 0 && (
              <>
                <dt className="text-muted">ראיות</dt>
                <dd className="ltr text-start text-xs">
                  {i.evidence.map((e: string) => (
                    <div key={e}>{e}</div>
                  ))}
                </dd>
              </>
            )}
            <dt className="text-muted">השפעה על המשתמש</dt>
            <dd>{i.user_impact}</dd>
            <dt className="text-muted">מיתון</dt>
            <dd>{i.mitigation}</dd>
            <dt className="text-muted">Rollback</dt>
            <dd>{i.rollback}</dd>
            <dt className="text-muted">הצעד הבא</dt>
            <dd>{i.next_action}</dd>
          </dl>
        </Card>
      ))}
    </div>
  );
}

function KillSwitch({ state, onChange }: { state?: { all: boolean; engines: string[]; workflows: boolean }; onChange: () => void }) {
  const canAdmin = useCan("admin");
  const [draft, setDraft] = useState<{ all: boolean; engines: string[]; workflows: boolean } | null>(null);
  const [reason, setReason] = useState("");
  const act = useAction();
  if (!state) return <Loading />;
  const s = draft ?? state;
  const toggleEngine = (e: string) => setDraft({ ...s, engines: s.engines.includes(e) ? s.engines.filter((x) => x !== e) : [...s.engines, e] });
  const save = async () => {
    const r = await act.run(() => api("/kill-switch", { method: "PUT", body: { ...s, reason } }));
    if (r) {
      setDraft(null);
      setReason("");
      onChange();
    }
  };
  return (
    <Card title="מתג חירום (Kill switch)">
      <p className="mb-4 text-sm text-muted">
        עוצר קריאות למודלים לפני שהן יוצאות. משימות שנעצרות עוברות למצב <b>חסום</b> וניתן להמשיך אותן (Resume) אחרי שחרור המתג — משימות-משנה שהושלמו לא ירוצו שוב.
      </p>
      {!canAdmin && <Notice tone="warning">! רק מנהל או בעלים יכולים לשנות את המתג.</Notice>}
      <div className="space-y-4">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={s.all} disabled={!canAdmin} onChange={(e) => setDraft({ ...s, all: e.target.checked })} />
          <b>עצור את כל פעילות ה-AI בסביבה</b>
        </label>
        <div>
          <div className="mb-2 text-sm text-muted">או עצור מנועים מסוימים:</div>
          <div className="flex flex-wrap gap-2">
            {Object.entries(ENGINE_HE).map(([k, v]) => (
              <label key={k} className="flex items-center gap-1.5 rounded-lg border border-border px-2.5 py-1.5 text-sm">
                <input type="checkbox" checked={s.engines.includes(k)} disabled={!canAdmin || s.all} onChange={() => toggleEngine(k)} />
                {v}
              </label>
            ))}
          </div>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={s.workflows} disabled={!canAdmin || s.all} onChange={(e) => setDraft({ ...s, workflows: e.target.checked })} />
          השהה אוטומציות מתוזמנות (AutoFlow)
        </label>
        <Field label="סיבה (נרשמת ב-Audit)">
          <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} disabled={!canAdmin} />
        </Field>
        <div className="flex gap-2">
          <Button variant="primary" onClick={save} busy={act.busy} disabled={!canAdmin || !draft}>
            שמור
          </Button>
          {draft && <Button onClick={() => setDraft(null)}>בטל שינויים</Button>}
        </div>
        <ErrorBox error={act.error} />
      </div>
    </Card>
  );
}
