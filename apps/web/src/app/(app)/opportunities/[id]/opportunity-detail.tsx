"use client";

import Link from "next/link";
import { use, useState } from "react";
import { RatingSliders, scoreClass } from "@/components/opportunity";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, Notice, PageHeader, Select } from "@/components/ui";
import { patch } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { CONF_HE, CRITERIA_HE, he, STAGE_HE, when } from "@/lib/i18n";

export function OpportunityDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: o, error, loading, setData } = useApi<any>(`/opportunities/${id}`);
  const can = useCan("operator");
  const act = useAction();
  const [localRatings, setRatings] = useState<Record<string, number> | null>(null);
  const [ev, setEv] = useState({ claim: "", url: "" });

  const ratings = localRatings ?? (o ? Object.fromEntries(Object.entries(o.scores ?? {}).map(([k, v]: any) => [k, v.rating])) : null);

  if (loading && !o) return <Loading />;
  if (error && !o) return <ErrorBox error={error} />;

  const save = async (body: any) => {
    const r = await act.run(() => patch(`/opportunities/${id}`, body));
    if (r) setData(r);
  };
  const stageIdx = o.stage ? ["discovery", "evidence", "problem_validation", "competition", "customer_fit", "business_case", "simulation", "risk_review", "decision", "build", "launch"].indexOf(o.stage) : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title={o.title}
        subtitle={o.problem}
        actions={
          <div className="flex items-center gap-3">
            <span className={`text-4xl font-black tabular-nums ${scoreClass(o.total_score)}`}>{Math.round(o.total_score)}</span>
            <span className="text-xs text-muted">/100</span>
          </div>
        }
      />
      {o.recommendation && <Notice tone={o.evidence?.length ? "primary" : "warning"}>{o.recommendation}</Notice>}
      <ErrorBox error={act.error} />

      <Card title="שלב בצנרת">
        <ol className="flex flex-wrap gap-1.5">
          {Object.keys(STAGE_HE)
            .filter((s) => s !== "archived")
            .map((s, i) => (
              <li key={s}>
                <button
                  disabled={!can || act.busy}
                  onClick={() => save({ stage: s })}
                  className={`rounded-lg border px-2.5 py-1 text-xs transition ${s === o.stage ? "border-primary bg-primary/15 text-primary" : i < stageIdx ? "border-success/30 text-success" : "border-border text-muted hover:text-text"}`}
                >
                  {i < stageIdx ? "✓ " : ""}
                  {STAGE_HE[s]}
                </button>
              </li>
            ))}
          {can && (
            <li>
              <button onClick={() => save({ stage: "archived" })} className="rounded-lg border border-border px-2.5 py-1 text-xs text-muted hover:text-danger">
                ארכב
              </button>
            </li>
          )}
        </ol>
        <p className="mt-2 text-xs text-muted">מעבר מעבר לשלב &quot;אימות בעיה&quot; דורש לפחות ראיה אחת (Evidence-first).</p>
      </Card>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="פרטי ההזדמנות">
            <dl className="grid gap-4 text-sm md:grid-cols-2">
              <D k="פרסונה" v={o.persona} />
              <D k="מתחרים" v={o.competitors} />
              <D k="מודל הכנסה" v={o.revenue_model} />
              <D k="הערכת עלויות" v={o.cost_estimate} />
              <D k="מבחן התשלום הקטן ביותר" v={o.smallest_test} />
              <D k="נימוק" v={o.rationale} />
            </dl>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <L title="סיכונים" items={o.risks} />
              <L title="לא ידוע / לבדיקה" items={o.unknowns} />
            </div>
            {o.mission_id && (
              <Link href={`/missions/${o.mission_id}`} className="mt-3 inline-block text-xs text-primary hover:underline">
                למשימת המחקר המקורית
              </Link>
            )}
          </Card>

          <Card title={`ראיות (${o.evidence?.length ?? 0})`}>
            {!o.evidence?.length ? (
              <Empty>אין ראיות עדיין — ללא ראיות הציון אינו מבוסס.</Empty>
            ) : (
              <ul className="space-y-2 text-sm">
                {o.evidence.map((e: any, i: number) => (
                  <li key={i} className="flex flex-wrap items-center gap-2">
                    {e.grade && <Badge tone={e.grade === "A" ? "success" : e.grade === "B" ? "primary" : "warning"}>{e.grade}</Badge>}
                    <span>{e.claim ?? e.title}</span>
                    {e.url && (
                      <a href={e.url} target="_blank" rel="noopener noreferrer nofollow" className="text-xs text-primary hover:underline">
                        מקור
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {can && (
              <form
                className="mt-4 flex flex-wrap gap-2 border-t border-border pt-3"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!ev.claim.trim()) return;
                  await save({ evidence: [...(o.evidence ?? []), { claim: ev.claim, url: ev.url || undefined, added_at: new Date().toISOString() }] });
                  setEv({ claim: "", url: "" });
                }}
              >
                <Input className="min-w-60 flex-1" placeholder="ראיה (טענה מבוססת)" value={ev.claim} onChange={(e) => setEv({ ...ev, claim: e.target.value })} />
                <Input className="ltr w-64" placeholder="https://…" type="url" value={ev.url} onChange={(e) => setEv({ ...ev, url: e.target.value })} />
                <Button type="submit" busy={act.busy}>
                  הוסף ראיה
                </Button>
              </form>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="פירוק ציון">
            <ul className="space-y-2 text-sm">
              {Object.entries(CRITERIA_HE).map(([k, label]) => {
                const s = o.scores?.[k];
                return (
                  <li key={k} className="flex items-center justify-between">
                    <span>{label}</span>
                    <span className="tabular-nums text-muted">
                      {s?.rating ?? 0}/10 → <span className="text-text">{s?.points ?? 0}</span>/{s?.weight ?? ""}
                    </span>
                  </li>
                );
              })}
            </ul>
            {can && ratings && (
              <div className="mt-4 space-y-3 border-t border-border pt-3">
                <RatingSliders ratings={ratings} onChange={setRatings} />
                <Button size="sm" onClick={() => save({ ratings })} busy={act.busy}>
                  עדכן דירוג
                </Button>
              </div>
            )}
          </Card>

          <Card title="רשימת אימות">
            <ul className="space-y-1.5 text-sm">
              {(o.validation_checklist ?? []).map((c: any, i: number) => (
                <li key={i}>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={!!c.done}
                      disabled={!can}
                      onChange={() => save({ validation_checklist: o.validation_checklist.map((x: any, j: number) => (j === i ? { ...x, done: !x.done } : x)) })}
                      className="accent-[var(--color-primary)]"
                    />
                    <span className={c.done ? "text-muted line-through" : ""}>{c.item ?? c.label ?? c.title}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="ביטחון">
            <Select disabled={!can} value={o.confidence} onChange={(e) => save({ confidence: e.target.value })}>
              {Object.entries(CONF_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
            <div className="mt-2 text-xs text-muted">
              שלב: {he(STAGE_HE, o.stage)} · עודכן {when(o.updated_at)}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

function D({ k, v }: { k: string; v?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{k}</dt>
      <dd className="mt-0.5">{v || "—"}</dd>
    </div>
  );
}

function L({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <div className="mb-1 text-xs font-semibold text-muted">{title}</div>
      <ul className="list-disc space-y-0.5 ps-5 text-sm">
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </div>
  );
}
