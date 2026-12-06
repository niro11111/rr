"use client";

import Link from "next/link";
import { use, useState } from "react";
import { ApprovalCard } from "@/components/approval-card";
import { ArtifactViewer } from "@/components/artifact-viewer";
import { Markdown } from "@/components/markdown";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Meter, Mono, Notice, PageHeader, StatusBadge, Tabs, useConfirm } from "@/components/ui";
import { api, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ACTION_HE, CONF_HE, ENGINE_HE, he, PRIORITY_HE, usd, when } from "@/lib/i18n";

const ACTIVE = ["received", "planning", "delegated", "running", "validation"];
const QUALITY_HE: Record<string, string> = { accuracy: "דיוק", completeness: "שלמות", evidence: "ראיות", clarity: "בהירות", actionability: "ישימות", safety: "בטיחות" };

type Tab = "overview" | "tasks" | "artifacts" | "approvals" | "timeline";

export function MissionDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, loading, reload } = useApi<any>(`/missions/${id}`, { poll: 4000 });
  const [tab, setTab] = useState<Tab>("overview");
  const [artifact, setArtifact] = useState<string | null>(null);
  const can = useCan("operator");
  const act = useAction();
  const [confirmDialog, ask] = useConfirm();

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErrorBox error={error} />;
  const { mission: m, tasks, artifacts, approvals, timeline } = data;
  const pendingApprovals = approvals.filter((a: any) => a.status === "pending");

  const control = (action: string) => act.run(async () => {
    await post(`/missions/${m.id}/${action}`);
    await reload();
  });

  const exportReport = async () => {
    const md = await api<string>(`/missions/${m.id}/audit-report?format=md`);
    const blob = new Blob([typeof md === "string" ? md : JSON.stringify(md, null, 2)], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `mission-${m.number}-audit.md`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const report = artifacts.find((a: any) => a.kind === "mission_report");

  return (
    <div className="space-y-6">
      {confirmDialog}
      <PageHeader
        title={`#${m.number} · ${m.title}`}
        subtitle={m.objective}
        actions={
          <>
            <StatusBadge status={m.status} />
            {can && ACTIVE.includes(m.status) && (
              <Button size="sm" onClick={() => control("pause")} busy={act.busy}>
                ⏸ השהה
              </Button>
            )}
            {can && ["paused", "failed", "blocked", "expired"].includes(m.status) && (
              <Button size="sm" variant="primary" onClick={() => control("resume")} busy={act.busy}>
                ▶ המשך
              </Button>
            )}
            {can && ["review", "blocked", "paused", "failed", "awaiting_approval"].includes(m.status) && (
              <Button size="sm" onClick={() => control("plan")} busy={act.busy}>
                ↻ תכנן מחדש
              </Button>
            )}
            {can && m.status === "review" && (
              <Button size="sm" variant="primary" onClick={() => control("close")} busy={act.busy}>
                ✓ סגור כהושלמה
              </Button>
            )}
            {can && !["completed", "cancelled"].includes(m.status) && (
              <Button
                size="sm"
                variant="danger"
                busy={act.busy}
                onClick={async () => {
                  if (await ask({ title: "לבטל את המשימה?", body: "משימות-משנה פתוחות יבוטלו. תוצרים שכבר נוצרו נשמרים.", confirmLabel: "בטל משימה" })) control("cancel");
                }}
              >
                ✕ בטל
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={exportReport}>
              ⇩ דוח ביקורת
            </Button>
          </>
        }
      />
      <ErrorBox error={act.error} />
      {m.status_reason && ["blocked", "failed", "paused", "expired"].includes(m.status) && (
        <Notice tone={m.status === "paused" ? "warning" : "danger"}>
          {m.status === "paused" ? "!" : "✕"} {m.status_reason}
        </Notice>
      )}
      {pendingApprovals.length > 0 && (
        <Notice tone="warning">
          ! {pendingApprovals.length} פעולות ממתינות לאישורך.{" "}
          <button className="underline" onClick={() => setTab("approvals")}>
            לאישורים
          </button>
        </Notice>
      )}

      <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-4">
        <Card>
          <Meter value={m.spent_usd} max={m.budget_limit_usd} label="תקציב" />
          <div className="mt-2 text-sm tabular-nums">
            {usd(m.spent_usd, 4)} <span className="text-muted">/ {usd(m.budget_limit_usd)}</span>
          </div>
        </Card>
        <Card>
          <Meter value={m.steps_used} max={m.max_steps} label="צעדים" />
          <div className="mt-2 text-sm tabular-nums">
            {m.steps_used} <span className="text-muted">/ {m.max_steps}</span>
          </div>
        </Card>
        <Card>
          <div className="text-xs text-muted">משימות-משנה</div>
          <div className="mt-1 text-xl font-bold tabular-nums">
            {tasks.filter((t: any) => t.status === "done").length}/{tasks.length}
          </div>
          <div className="text-xs text-muted">
            {he(ENGINE_HE, m.engine)} · עדיפות {he(PRIORITY_HE, m.priority)}
          </div>
        </Card>
        <Card>
          <div className="text-xs text-muted">ציון איכות</div>
          <div className="mt-1 text-xl font-bold tabular-nums">{m.confidence != null ? `${m.confidence}/5` : "—"}</div>
          <div className="text-xs text-muted">נוצרה {when(m.created_at)}</div>
        </Card>
      </div>

      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "overview", label: "סקירה ודוח" },
          { key: "tasks", label: "משימות-משנה", count: tasks.length },
          { key: "artifacts", label: "תוצרים", count: artifacts.length },
          { key: "approvals", label: "אישורים", count: approvals.length },
          { key: "timeline", label: "ציר זמן", count: timeline.length },
        ]}
      />

      {tab === "overview" && (
        <div className="grid gap-6 xl:grid-cols-3">
          <div className="space-y-6 xl:col-span-2">
            {m.report ? (
              <Card title="דוח משימה" actions={report && <Button size="sm" onClick={() => setArtifact(report.id)}>פתח תוצר מלא</Button>}>
                {m.report.executive_summary && <Markdown text={m.report.executive_summary} />}
                {m.report.recommendation && (
                  <div className="mt-3 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm">
                    <span className="font-semibold text-primary">המלצה: </span>
                    {m.report.recommendation}
                  </div>
                )}
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <ListBlock title="הושלם" items={m.report.completed} />
                  <ListBlock title="חסום / לא הושלם" items={m.report.blocked} />
                  <ListBlock title="סיכונים" items={m.report.risks} />
                  <ListBlock title="פעולות הבאות" items={m.report.next_actions} />
                </div>
                <div className="mt-3 text-xs text-muted">
                  ראיות: {m.report.evidence?.sources ?? 0} מקורות ({m.report.evidence?.a_grade ?? 0} בדירוג A) · עלות {usd(m.report.budget_used_usd, 4)}
                </div>
              </Card>
            ) : (
              <Card title="תוכנית">
                {m.plan?.tasks ? (
                  <div className="space-y-3 text-sm">
                    {m.plan.summary && <p>{m.plan.summary}</p>}
                    {m.plan.clarifying_question && <Notice tone="secondary">? שאלת הבהרה: {m.plan.clarifying_question}</Notice>}
                    <div className="text-xs text-muted">
                      עלות משוערת {usd(m.plan.estimated_cost_usd)} · {m.plan.tasks.length} משימות
                    </div>
                  </div>
                ) : (
                  <Empty>{ACTIVE.includes(m.status) ? "NEXUS בונה תוכנית…" : "אין תוכנית עדיין."}</Empty>
                )}
              </Card>
            )}
            <Card title="התקדמות">
              <TaskGraph tasks={tasks} />
            </Card>
          </div>
          <div className="space-y-6">
            {m.quality?.scores && (
              <Card title="בקרת איכות (0–5)">
                <ul className="space-y-2">
                  {Object.entries(m.quality.scores).map(([k, v]: any) => (
                    <li key={k}>
                      <Meter value={v} max={5} label={QUALITY_HE[k] ?? k} />
                    </li>
                  ))}
                </ul>
                {m.quality.issues?.length > 0 && <ListBlock title="בעיות שזוהו" items={m.quality.issues} />}
                {m.quality.lessons_captured > 0 && (
                  <p className="mt-3 text-xs text-muted">
                    המערכת הפיקה {m.quality.lessons_captured} לקחים מהבדיקה — <Link href="/learning" className="text-primary hover:underline">למידה</Link>
                  </p>
                )}
              </Card>
            )}
            {["completed", "review", "closed", "failed"].includes(m.status) && can && <FeedbackCard missionId={m.id} history={m.quality?.human_feedback ?? []} onSaved={reload} />}
            <Card title="הגדרת המשימה">
              <dl className="space-y-2 text-sm">
                {m.scope && <Def k="היקף" v={m.scope} />}
                {m.constraints?.length > 0 && <Def k="מגבלות" v={m.constraints.join(" · ")} />}
                {m.success_criteria?.length > 0 && <Def k="קריטריוני הצלחה" v={m.success_criteria.join(" · ")} />}
                {m.deliverables?.length > 0 && <Def k="תוצרים" v={m.deliverables.join(" · ")} />}
                <Def k="מגבלת זמן" v={`${Math.round(m.time_limit_s / 60)} דקות`} />
                <Def k="מקור" v={m.source} />
              </dl>
            </Card>
          </div>
        </div>
      )}

      {tab === "tasks" && (
        <Card pad={false}>
          {tasks.length === 0 ? (
            <div className="p-5">
              <Empty>אין משימות-משנה עדיין.</Empty>
            </div>
          ) : (
            <ul className="divide-y divide-border/60">
              {tasks.map((t: any) => {
                const art = artifacts.find((a: any) => a.task_id === t.id);
                return (
                  <li key={t.id} className="p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Mono className="text-muted">{t.key}</Mono>
                      <span className="font-medium">{t.title}</span>
                      <StatusBadge status={t.status} />
                      <Badge>{he(ENGINE_HE, t.engine)}</Badge>
                      <span className="text-xs text-muted">{t.assigned_role}</span>
                      <span className="ms-auto text-xs tabular-nums text-muted">
                        ניסיונות {t.attempts}/{t.max_attempts} · {usd(t.cost_usd, 4)}
                      </span>
                    </div>
                    {t.description && <p className="mt-1 text-sm text-muted">{t.description}</p>}
                    {t.summary && <p className="mt-2 text-sm">{t.summary}</p>}
                    {t.error && <p className="mt-2 text-sm text-danger">✕ {t.error}</p>}
                    <div className="mt-2 flex flex-wrap gap-3 text-xs text-muted">
                      {t.dependencies?.length > 0 && <span>תלוי ב: {t.dependencies.join(", ")}</span>}
                      {t.confidence && <span>ביטחון: {he(CONF_HE, t.confidence)}</span>}
                      {t.started_at && <span>התחיל {when(t.started_at)}</span>}
                      {t.finished_at && <span>הסתיים {when(t.finished_at)}</span>}
                      {art && (
                        <button className="text-primary hover:underline" onClick={() => setArtifact(art.id)}>
                          פתח תוצר
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      )}

      {tab === "artifacts" && (
        <Card>
          {artifacts.length === 0 ? (
            <Empty>אין תוצרים עדיין.</Empty>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {artifacts.map((a: any) => (
                <button key={a.id} onClick={() => setArtifact(a.id)} className="rounded-xl border border-border p-4 text-start transition hover:border-primary/50">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge tone={a.kind === "mission_report" ? "secondary" : "neutral"}>{a.kind === "mission_report" ? "דוח משימה" : a.kind}</Badge>
                    <Badge>v{a.version}</Badge>
                    {a.demo && <Badge tone="warning">הדגמה</Badge>}
                  </div>
                  <div className="mt-2 font-medium">{a.title}</div>
                  <div className="mt-1 text-xs text-muted">
                    {a.sources_count} מקורות · {a.confidence ? `ביטחון ${he(CONF_HE, a.confidence)} · ` : ""}
                    {when(a.created_at)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === "approvals" && (
        <div className="space-y-3">
          {approvals.length === 0 ? <Empty>אין אישורים למשימה זו.</Empty> : approvals.map((a: any) => <ApprovalCard key={a.id} a={a} onDone={reload} showMission={false} />)}
        </div>
      )}

      {tab === "timeline" && (
        <Card>
          <ol className="relative space-y-3 border-s border-border ps-5">
            {timeline.map((e: any) => (
              <li key={e.id} className="relative">
                <span className="absolute -start-[25px] top-1.5 h-2.5 w-2.5 rounded-full bg-primary" aria-hidden />
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium">{ACTION_HE[e.action] ?? e.action}</span>
                  <span className="text-xs text-muted">{e.actor}</span>
                  <span className="ms-auto text-xs text-muted">{when(e.timestamp)}</span>
                </div>
                {e.metadata && Object.keys(e.metadata).length > 0 && (
                  <div className="mt-0.5 truncate text-xs text-muted ltr text-start">{Object.entries(e.metadata).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</div>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}

      <ArtifactViewer id={artifact} onClose={() => setArtifact(null)} />
      <div className="text-xs text-muted">
        <Link href="/missions" className="hover:text-primary">
          ← חזרה למשימות
        </Link>
      </div>
    </div>
  );
}

function Def({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}

function ListBlock({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div className="mt-2">
      <div className="mb-1 text-xs font-semibold text-muted">{title}</div>
      <ul className="list-disc space-y-0.5 ps-5 text-sm">
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </div>
  );
}

/** Dependency layers: tasks whose dependencies are all in earlier columns. */
function TaskGraph({ tasks }: { tasks: any[] }) {
  if (!tasks.length) return <Empty>התוכנית תופיע כאן לאחר התכנון.</Empty>;
  const level: Record<string, number> = {};
  for (const t of tasks) level[t.key] = Math.max(0, ...(t.dependencies ?? []).map((d: string) => (level[d] ?? -1) + 1));
  const cols: any[][] = [];
  for (const t of tasks) (cols[level[t.key]] ??= []).push(t);
  const dot: Record<string, string> = { done: "bg-success", running: "bg-primary animate-pulse", failed: "bg-danger", queued: "bg-muted/50", cancelled: "bg-muted/30", skipped: "bg-muted/30" };
  return (
    <div className="flex gap-3 overflow-x-auto pb-2">
      {cols.map((col, i) => (
        <div key={i} className="flex min-w-48 flex-1 flex-col gap-2">
          <div className="text-[11px] text-muted">שלב {i + 1}</div>
          {col.map((t) => (
            <div key={t.id} className="rounded-lg border border-border bg-bg/50 p-2.5 text-sm">
              <div className="flex items-center gap-2">
                <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${dot[t.status] ?? "bg-muted/50"}`} aria-hidden />
                <span className="truncate font-medium">{t.title}</span>
              </div>
              <div className="mt-1 flex items-center justify-between text-xs text-muted">
                <span className="truncate">{t.assigned_role}</span>
                <StatusBadge status={t.status} />
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}


function FeedbackCard({ missionId, history, onSaved }: { missionId: string; history: any[]; onSaved: () => void }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState(false);
  const act = useAction();
  const send = async () => {
    const r = await act.run(() => post(`/missions/${missionId}/feedback`, { rating, comment }));
    if (r) {
      setDone(true);
      setComment("");
      setRating(0);
      onSaved();
    }
  };
  return (
    <Card title="משוב — המערכת לומדת ממנו">
      <div className="mb-2 flex gap-1" role="radiogroup" aria-label="דירוג">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} role="radio" aria-checked={rating === n} onClick={() => setRating(n)} className={`h-8 w-8 rounded-lg border text-sm ${rating >= n ? "border-primary bg-primary/20 text-primary" : "border-border text-muted"}`}>
            {n}
          </button>
        ))}
      </div>
      <textarea
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        rows={3}
        placeholder="מה לשפר או מה עבד טוב? המשוב הופך ללקח שיופעל במשימות הבאות של המנוע."
        className="w-full rounded-lg border border-border bg-surface2 p-2 text-sm"
      />
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{history.length > 0 && `${history.length} משובים קודמים`}</span>
        <Button size="sm" variant="primary" onClick={send} busy={act.busy} disabled={!rating}>
          שלח משוב
        </Button>
      </div>
      {done && <Notice tone="success">✓ נשמר. ההערה תיושם בתכנון הבא.</Notice>}
      <ErrorBox error={act.error} />
    </Card>
  );
}
