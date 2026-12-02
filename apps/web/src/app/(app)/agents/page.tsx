"use client";

import { useMemo, useState } from "react";
import { Markdown } from "@/components/markdown";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Field, Input, Loading, Modal, Notice, PageHeader, Select, StatusBadge, Table, Tabs, Textarea } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ENGINE_HE, he, usd, when } from "@/lib/i18n";

export default function AgentsPage() {
  const { data, error, loading, reload } = useApi<any>("/agents");
  const [cluster, setCluster] = useState("all");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);

  const clusters = useMemo(() => {
    const c: Record<string, number> = {};
    for (const a of data?.items ?? []) c[a.cluster] = (c[a.cluster] ?? 0) + 1;
    return c;
  }, [data]);

  const items = (data?.items ?? []).filter((a: any) => (cluster === "all" || a.cluster === cluster) && (!q || `${a.name} ${a.key} ${a.mission}`.toLowerCase().includes(q.toLowerCase())));

  return (
    <div>
      <PageHeader title="מרכז סוכנים" subtitle="כל סוכן הוא תפקיד עם משימה, הרשאות כלים מוגדרות (allowlist), רמת מודל, תקציב ו-prompt בגרסאות. סוכן לא יכול להפעיל כלי שאינו ברשימה." />
      <Tabs
        value={cluster}
        onChange={setCluster}
        tabs={[{ key: "all", label: "הכל", count: data?.items.length }, ...Object.entries(clusters).map(([k, n]) => ({ key: k, label: k, count: n }))]}
      />
      <Card pad={false} actions={<Input placeholder="חיפוש סוכן…" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" />} title={`${items.length} סוכנים`}>
        <div className="p-3">
          <ErrorBox error={error} />
          {loading && !data ? (
            <Loading />
          ) : (
            <Table head={["סוכן", "מנוע", "משימה", "כלים", "מודל", "אוטונומיה", "Prompt", "מצב"]}>
              {items.map((a: any) => (
                <tr key={a.id} className="cursor-pointer hover:bg-surface2/40" onClick={() => setOpen(a.id)}>
                  <td className="px-3 py-2.5">
                    <div className="font-medium">{a.name}</div>
                    <div className="font-mono text-xs text-muted ltr text-start">{a.key}</div>
                  </td>
                  <td className="px-3 py-2.5 text-muted">{he(ENGINE_HE, a.engine)}</td>
                  <td className="max-w-xs px-3 py-2.5 text-xs text-muted">{a.mission}</td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {(a.tool_scope ?? []).length === 0 ? <span className="text-xs text-muted">ללא</span> : a.tool_scope.map((t: string) => <Badge key={t}>{t}</Badge>)}
                    </div>
                  </td>
                  <td className="px-3 py-2.5">
                    <Badge tone={a.model_tier === "high" ? "secondary" : "neutral"}>{a.model_tier === "high" ? "חזק" : "חסכוני"}</Badge>
                  </td>
                  <td className="px-3 py-2.5 tabular-nums">L{a.autonomy_level}</td>
                  <td className="px-3 py-2.5 tabular-nums text-muted">v{a.prompt_version}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={a.enabled ? "enabled" : "disabled"} />
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </div>
      </Card>
      <AgentModal id={open} onClose={() => setOpen(null)} onChanged={reload} />
    </div>
  );
}

function AgentModal({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const { data, loading, setData } = useApi<any>(id ? `/agents/${id}` : null);
  const canEdit = useCan("admin");
  const canRun = useCan("operator");
  const [prompt, setPrompt] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [testInput, setTestInput] = useState("");
  const [test, setTest] = useState<any>(null);
  const act = useAction();

  const save = async (body: any) => {
    const r = await act.run(() => patch(`/agents/${id}`, body));
    if (r) {
      setData({ ...data, agent: r });
      setPrompt(null);
      setNote("");
      onChanged();
    }
  };

  const close = () => {
    setPrompt(null);
    setTest(null);
    onClose();
  };

  const a = data?.agent;
  return (
    <Modal open={!!id} onClose={close} title={a?.name ?? "סוכן"} wide>
      {loading || !a ? (
        <Loading />
      ) : (
        <div className="space-y-5">
          <p className="text-sm text-muted">{a.mission}</p>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="מצב">
              <Select disabled={!canEdit} value={a.enabled ? "1" : "0"} onChange={(e) => save({ enabled: e.target.value === "1" })}>
                <option value="1">פעיל</option>
                <option value="0">כבוי</option>
              </Select>
            </Field>
            <Field label="רמת מודל">
              <Select disabled={!canEdit} value={a.model_tier} onChange={(e) => save({ model_tier: e.target.value })}>
                <option value="low">חסכוני (מהיר וזול)</option>
                <option value="high">חזק (ניתוח מורכב)</option>
              </Select>
            </Field>
            <Field label="אוטונומיה" hint="L4 לעולם לא ניתנת לסוכן">
              <Select disabled={!canEdit} value={a.autonomy_level} onChange={(e) => save({ autonomy_level: Number(e.target.value) })}>
                {[0, 1, 2, 3].map((l) => (
                  <option key={l} value={l}>
                    L{l}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="תקציב / timeout">
              <div className="py-2 text-sm tabular-nums">
                {usd(a.budget_usd)} · {a.timeout_s}s · {a.max_retries} retries
              </div>
            </Field>
          </div>
          {a.scope && (
            <div className="grid gap-3 text-sm md:grid-cols-2">
              <div>
                <div className="text-xs text-muted">בתחום</div>
                {a.scope}
              </div>
              <div>
                <div className="text-xs text-muted">מחוץ לתחום</div>
                {a.out_of_scope}
              </div>
            </div>
          )}

          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-sm font-semibold">Prompt · v{a.prompt_version}</span>
              {canEdit && prompt === null && (
                <Button size="sm" onClick={() => setPrompt(a.prompt)}>
                  ערוך (גרסה חדשה)
                </Button>
              )}
            </div>
            {prompt === null ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-border bg-bg/60 p-3 text-xs text-muted">{a.prompt}</pre>
            ) : (
              <div className="space-y-2">
                <Textarea rows={12} value={prompt} onChange={(e) => setPrompt(e.target.value)} className="font-mono text-xs" />
                <Input placeholder="מה השתנה ולמה (חובה לתיעוד)" value={note} onChange={(e) => setNote(e.target.value)} />
                <div className="flex gap-2">
                  <Button variant="primary" busy={act.busy} disabled={!note.trim()} onClick={() => save({ prompt, change_note: note })}>
                    שמור גרסה
                  </Button>
                  <Button onClick={() => setPrompt(null)}>ביטול</Button>
                </div>
              </div>
            )}
            {a.changelog?.length > 0 && (
              <details className="mt-2 text-xs text-muted">
                <summary className="cursor-pointer">היסטוריית גרסאות ({a.changelog.length})</summary>
                <ul className="mt-1 space-y-0.5">
                  {a.changelog.map((c: any, i: number) => (
                    <li key={i}>
                      v{c.version} · {c.note}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          {canRun && (
            <div className="rounded-xl border border-border p-4">
              <div className="mb-2 text-sm font-semibold">הרצת בדיקה (Test run)</div>
              <div className="flex gap-2">
                <Input value={testInput} onChange={(e) => setTestInput(e.target.value)} placeholder="קלט לבדיקה…" />
                <Button
                  busy={act.busy}
                  disabled={testInput.trim().length < 3}
                  onClick={async () => {
                    const r = await act.run(() => post(`/agents/${id}/test-run`, { input: testInput }));
                    if (r) setTest(r);
                  }}
                >
                  הרץ
                </Button>
              </div>
              {test && (
                <div className="mt-3 space-y-2">
                  {test.demo && <Notice tone="warning">! תוצאת הדגמה — אין מפתח AI מוגדר.</Notice>}
                  <div className="text-xs text-muted">
                    מודל: <span className="ltr">{test.model}</span> · טוקנים {test.tokens.input}/{test.tokens.output}
                  </div>
                  <div className="max-h-64 overflow-auto rounded-lg border border-border bg-bg/50 p-3">
                    <Markdown text={test.output?.content_markdown || test.output?.summary || JSON.stringify(test.output)} />
                  </div>
                </div>
              )}
            </div>
          )}
          <ErrorBox error={act.error} />

          {data.runs?.length > 0 && (
            <div>
              <div className="mb-2 text-sm font-semibold">הרצות אחרונות</div>
              <Table head={["מתי", "סטטוס", "מודל", "עלות", "משך", "Prompt"]}>
                {data.runs.map((r: any) => (
                  <tr key={r.id}>
                    <td className="px-3 py-1.5 text-xs text-muted">{when(r.created_at)}</td>
                    <td className="px-3 py-1.5">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-3 py-1.5 font-mono text-xs ltr text-start">{r.model}</td>
                    <td className="px-3 py-1.5 tabular-nums">{usd(r.cost_usd, 4)}</td>
                    <td className="px-3 py-1.5 tabular-nums text-muted">{r.duration_ms ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}</td>
                    <td className="px-3 py-1.5 tabular-nums text-muted">v{r.prompt_version}</td>
                  </tr>
                ))}
              </Table>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}
