"use client";

import Link from "next/link";
import { useState } from "react";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Notice, PageHeader, StatusBadge, Table, Textarea } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ENGINE_HE, he, when } from "@/lib/i18n";

export default function AutoFlowPage() {
  const { data, error, loading, reload } = useApi<any>("/workflows", { poll: 10000 });
  const [open, setOpen] = useState<any>(null);

  return (
    <div>
      <PageHeader
        title="AutoFlow — אוטומציות"
        subtitle="Trigger → Context → Agent Plan → Policy Check → Execute → Validate → Notify. כל אוטומציה חייבת לעבור הרצת בדיקה לפני הפעלה, עם מגבלת ניסיונות ותקציב — וכבה אוטומטית אחרי 3 כשלונות רצופים."
      />
      <ErrorBox error={error} />
      {loading && !data ? (
        <Loading />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {data?.items.map((w: any) => (
            <Card key={w.id}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="font-semibold">{w.name}</div>
                  <p className="mt-1 text-sm text-muted">{w.description}</p>
                </div>
                <StatusBadge status={w.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <Badge>{he(ENGINE_HE, w.engine)}</Badge>
                <Badge>{w.trigger?.type === "interval" ? `כל ${w.trigger.every_minutes >= 1440 ? `${w.trigger.every_minutes / 1440} ימים` : `${w.trigger.every_minutes} דק׳`}` : w.trigger?.type}</Badge>
                <Badge>עד {w.policy?.max_retries ?? 0} ניסיונות חוזרים</Badge>
                {w.policy?.budget_usd != null && <Badge>תקציב ${w.policy.budget_usd}</Badge>}
                {w.verified ? <Badge tone="success" icon>נבדק</Badge> : <Badge tone="warning" icon>טרם נבדק</Badge>}
                {w.consecutive_failures > 0 && <Badge tone="danger" icon>{w.consecutive_failures} כשלונות רצופים</Badge>}
              </div>
              <div className="mt-3 text-xs text-muted">
                ריצה אחרונה {when(w.last_run)} · הבאה {w.status === "enabled" ? when(w.next_run) : "—"}
              </div>
              <div className="mt-4">
                <Button size="sm" onClick={() => setOpen(w)}>
                  ניהול והרצות
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
      <WorkflowModal w={open} onClose={() => setOpen(null)} onChanged={reload} />
    </div>
  );
}

function WorkflowModal({ w, onClose, onChanged }: { w: any; onClose: () => void; onChanged: () => void }) {
  const runs = useApi<any>(w ? `/workflows/${w.id}/runs` : null, { poll: 5000 });
  const canRun = useCan("operator");
  const canAdmin = useCan("admin");
  const [cfg, setCfg] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);
  const act = useAction();
  const cur = state && state.id === w?.id ? state : w;

  const call = async (fn: () => Promise<any>) => {
    const r = await act.run(fn);
    if (r) {
      if (r.id && r.key) setState(r);
      runs.reload();
      onChanged();
    }
  };

  if (!w) return null;
  return (
    <Modal
      open={!!w}
      onClose={() => {
        setCfg(null);
        setState(null);
        onClose();
      }}
      title={cur.name}
      wide
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={cur.status} />
          {canRun && (
            <Button size="sm" busy={act.busy} onClick={() => call(() => post(`/workflows/${w.id}/test`))}>
              הרצת בדיקה (dry-run)
            </Button>
          )}
          {canRun && (
            <Button size="sm" busy={act.busy} onClick={() => call(() => post(`/workflows/${w.id}/run`))}>
              ▶ הרץ עכשיו
            </Button>
          )}
          {canAdmin && cur.status !== "enabled" && (
            <Button size="sm" variant="primary" busy={act.busy} disabled={!cur.verified} onClick={() => call(() => post(`/workflows/${w.id}/enable`))}>
              הפעל תזמון
            </Button>
          )}
          {canAdmin && cur.status === "enabled" && (
            <Button size="sm" variant="danger" busy={act.busy} onClick={() => call(() => post(`/workflows/${w.id}/disable`))}>
              כבה
            </Button>
          )}
        </div>
        {!cur.verified && <Notice tone="warning">! יש להריץ בדיקה מוצלחת לפני הפעלת תזמון.</Notice>}
        <ErrorBox error={act.error} />

        <div>
          <div className="mb-1 flex items-center justify-between text-sm font-semibold">
            הגדרות
            {canAdmin && cfg === null && (
              <Button size="sm" variant="ghost" onClick={() => setCfg(JSON.stringify({ config: cur.config, trigger: cur.trigger, policy: cur.policy }, null, 2))}>
                ערוך
              </Button>
            )}
          </div>
          {cfg === null ? (
            <div className="grid gap-2 text-sm md:grid-cols-2">
              {Object.entries(cur.config ?? {}).map(([k, v]) => (
                <Field key={k} label={k}>
                  <div className="rounded-lg bg-bg/60 px-3 py-1.5 text-sm">{String(v) || <span className="text-muted">— לא הוגדר —</span>}</div>
                </Field>
              ))}
            </div>
          ) : (
            <div className="space-y-2">
              <Textarea rows={12} className="ltr font-mono text-xs" value={cfg} onChange={(e) => setCfg(e.target.value)} />
              <div className="flex gap-2">
                <Button
                  variant="primary"
                  busy={act.busy}
                  onClick={async () => {
                    let body: any;
                    try {
                      body = JSON.parse(cfg);
                    } catch {
                      act.setError(new Error("JSON לא תקין"));
                      return;
                    }
                    await call(() => patch(`/workflows/${w.id}`, body));
                    setCfg(null);
                  }}
                >
                  שמור (מחייב בדיקה מחדש)
                </Button>
                <Button onClick={() => setCfg(null)}>ביטול</Button>
              </div>
            </div>
          )}
        </div>

        <div>
          <div className="mb-2 text-sm font-semibold">הרצות</div>
          {!runs.data?.items.length ? (
            <Empty>אין הרצות עדיין.</Empty>
          ) : (
            <Table head={["התחלה", "סוג", "סטטוס", "ניסיונות", "משימה", "לוג"]}>
              {runs.data.items.map((r: any) => (
                <tr key={r.id}>
                  <td className="px-3 py-1.5 text-xs text-muted">{when(r.started_at)}</td>
                  <td className="px-3 py-1.5 text-xs">{r.mode === "test" ? "בדיקה" : "הרצה"}</td>
                  <td className="px-3 py-1.5">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-3 py-1.5 tabular-nums">{r.attempts}</td>
                  <td className="px-3 py-1.5 text-xs">
                    {r.mission_id ? (
                      <Link className="text-primary hover:underline" href={`/missions/${r.mission_id}`}>
                        פתח
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="max-w-sm px-3 py-1.5 text-xs text-muted">
                    <div className="line-clamp-2">{(r.logs ?? []).map((l: any) => (typeof l === "string" ? l : l.msg ?? JSON.stringify(l))).join(" · ")}</div>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </div>
      </div>
    </Modal>
  );
}
