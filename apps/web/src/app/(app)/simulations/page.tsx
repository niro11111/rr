"use client";

import { useState } from "react";
import { BarChart, LineChart, Tornado } from "@/components/charts";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Kpi, Notice, PageHeader } from "@/components/ui";
import { api, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ils, num2, when } from "@/lib/i18n";

const LABELS: Record<string, { label: string; pct?: boolean }> = {
  months: { label: "חודשים" },
  starting_cash: { label: "מזומן התחלתי (₪)" },
  starting_customers: { label: "לקוחות בתחילה" },
  price: { label: "מחיר ללקוח לחודש (₪)" },
  cac: { label: "עלות רכישת לקוח CAC (₪)" },
  churn_rate: { label: "נטישה חודשית (%)", pct: true },
  organic_growth: { label: "צמיחה אורגנית חודשית (%)", pct: true },
  cogs_pct: { label: "עלות משתנה (% מההכנסה)", pct: true },
  fixed_costs: { label: "הוצאות קבועות לחודש (₪)" },
  marketing_budget: { label: "תקציב שיווק לחודש (₪)" },
};

const SCEN = [
  { key: "base", name: "בסיס" },
  { key: "optimistic", name: "אופטימי" },
  { key: "stress", name: "לחץ" },
];

export default function SimulationLab() {
  const can = useCan("operator");
  const { data: defaults } = useApi<any>("/simulations/defaults");
  const saved = useApi<any>("/simulations");
  const [localInputs, setInputs] = useState<Record<string, number> | null>(null);
  const inputs = localInputs ?? defaults?.inputs ?? null;
  const [name, setName] = useState("סימולציה עסקית");
  const [result, setResult] = useState<any>(null);
  const act = useAction();

  const run = async (save: boolean) => {
    const r = await act.run(() => post("/simulations/run", { name, inputs, monte_carlo: true, save }));
    if (r) {
      setResult(r.results ?? r);
      if (save) saved.reload();
    }
  };
  const load = async (id: string) => {
    const s = await act.run(() => api(`/simulations/${id}`));
    if (s) {
      setInputs(s.inputs);
      setName(s.name);
      setResult(s.results);
    }
  };

  const res = result;
  const base = res?.scenarios?.base;

  return (
    <div className="space-y-6">
      <PageHeader title="מעבדת סימולציות" subtitle="מודל תזרים חודשי בשלושה תרחישים, ניתוח רגישות ±20% ו-Monte Carlo (1,000 הרצות). התוצאות הן טווחים — לא תחזית ודאית." />
      <div className="grid gap-6 xl:grid-cols-4">
        <Card title="הנחות">
          {!inputs ? (
            <Empty>טוען…</Empty>
          ) : (
            <div className="space-y-3">
              <Field label="שם">
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
              {Object.entries(LABELS).map(([k, meta]) => (
                <Field key={k} label={meta.label}>
                  <Input
                    type="number"
                    className="ltr"
                    step={meta.pct ? 0.5 : 1}
                    value={meta.pct ? Math.round((inputs[k] ?? 0) * 1000) / 10 : inputs[k] ?? 0}
                    onChange={(e) => setInputs({ ...inputs, [k]: meta.pct ? Number(e.target.value) / 100 : Number(e.target.value) })}
                  />
                </Field>
              ))}
              <div className="flex flex-wrap gap-2 pt-2">
                <Button variant="primary" onClick={() => run(false)} busy={act.busy}>
                  ∿ הרץ
                </Button>
                {can && (
                  <Button onClick={() => run(true)} busy={act.busy}>
                    הרץ ושמור
                  </Button>
                )}
                <Button variant="ghost" onClick={() => defaults && setInputs(defaults.inputs)}>
                  אפס
                </Button>
              </div>
              <ErrorBox error={act.error} />
            </div>
          )}
        </Card>

        <div className="space-y-6 xl:col-span-3">
          {!res ? (
            <Card>
              <Empty>הגדר הנחות והרץ סימולציה. כל התוצאות מוצגות כטווחים, עם הנחות, סיכונים וטריגר להחלטה.</Empty>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Kpi label="מזומן בסוף (בסיס)" value={ils(base.final_cash)} tone={base.final_cash >= 0 ? "success" : "danger"} />
                <Kpi label="חודש איזון (בסיס)" value={base.break_even_month ?? "לא בטווח"} />
                <Kpi label="LTV/CAC (בסיס)" value={base.ltv_cac != null ? num2(base.ltv_cac) : "—"} tone={base.ltv_cac >= 3 ? "success" : "warning"} />
                <Kpi label="הסתברות למחסור במזומן" value={`${Math.round((res.monte_carlo?.prob_cash_out ?? 0) * 100)}%`} tone={(res.monte_carlo?.prob_cash_out ?? 0) > 0.3 ? "danger" : "success"} sub="Monte Carlo" />
              </div>

              <Card title="יתרת מזומנים לפי חודש — שלושה תרחישים">
                <LineChart
                  x={base.rows.map((r: any) => r.month)}
                  xLabel="חודש"
                  series={SCEN.map((s) => ({ name: s.name, values: res.scenarios[s.key].rows.map((r: any) => r.cash) }))}
                  format={(v) => ils(v)}
                />
                <div className="mt-4 grid gap-3 md:grid-cols-3">
                  {SCEN.map((s) => {
                    const sc = res.scenarios[s.key];
                    return (
                      <div key={s.key} className="rounded-lg border border-border p-3 text-sm">
                        <div className="mb-1 font-semibold">{s.name}</div>
                        <div className="text-muted">
                          מזומן סופי <span className="tabular-nums text-text">{ils(sc.final_cash)}</span>
                        </div>
                        <div className="text-muted">
                          לקוחות <span className="tabular-nums text-text">{Math.round(sc.final_customers)}</span>
                        </div>
                        <div className="text-muted">איזון: {sc.break_even_month ? `חודש ${sc.break_even_month}` : "לא בטווח"}</div>
                        {sc.cash_out_month && (
                          <Badge tone="danger" icon>
                            מחסור בחודש {sc.cash_out_month}
                          </Badge>
                        )}
                      </div>
                    );
                  })}
                </div>
              </Card>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="ניתוח רגישות — השפעה על המזומן הסופי">
                  <Tornado rows={res.sensitivity.map((s: any) => ({ label: s.label, minus: s.minus, plus: s.plus }))} format={(v) => ils(v)} />
                </Card>
                <Card title={`Monte Carlo — ${res.monte_carlo.runs} הרצות`}>
                  <BarChart data={res.monte_carlo.histogram.map((h: any) => ({ label: `${Math.round(h.from / 1000)}K`, value: h.count }))} valueLabel="הרצות" integer format={(v) => String(Math.round(v))} />
                  <div className="mt-2 grid grid-cols-3 gap-2 text-center text-sm">
                    <div>
                      <div className="text-xs text-muted">P10 (פסימי)</div>
                      <div className="tabular-nums">{ils(res.monte_carlo.p10)}</div>
                    </div>
                    <div>
                      <div className="text-xs text-muted">P50 (חציון)</div>
                      <div className="font-semibold tabular-nums">{ils(res.monte_carlo.p50)}</div>
                    </div>
                    <div>
                      <div className="text-xs text-muted">P90 (אופטימי)</div>
                      <div className="tabular-nums">{ils(res.monte_carlo.p90)}</div>
                    </div>
                  </div>
                </Card>
              </div>

              <Card title="מסקנות">
                <div className="space-y-3 text-sm">
                  {res.recommendation && <Notice tone="primary">{res.recommendation}</Notice>}
                  {res.decision_trigger && (
                    <p>
                      <span className="font-semibold">טריגר להחלטה: </span>
                      {res.decision_trigger}
                    </p>
                  )}
                  {res.risks?.length > 0 && (
                    <ul className="space-y-1">
                      {res.risks.map((r: any, i: number) => (
                        <li key={i} className="flex items-center gap-2">
                          <Badge tone={r.severity === "high" ? "danger" : "warning"} icon>
                            {r.severity === "high" ? "גבוה" : "בינוני"}
                          </Badge>
                          {r.risk}
                        </li>
                      ))}
                    </ul>
                  )}
                  {res.limitations?.length > 0 && (
                    <details>
                      <summary className="cursor-pointer text-muted">מגבלות המודל</summary>
                      <ul className="mt-1 list-disc ps-5 text-muted">
                        {res.limitations.map((l: string, i: number) => (
                          <li key={i}>{l}</li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              </Card>
            </>
          )}

          <Card title="סימולציות שמורות">
            {!saved.data?.items.length ? (
              <Empty>אין סימולציות שמורות.</Empty>
            ) : (
              <ul className="divide-y divide-border/60 text-sm">
                {saved.data.items.map((s: any) => (
                  <li key={s.id} className="flex items-center justify-between py-2">
                    <button className="font-medium hover:text-primary" onClick={() => load(s.id)}>
                      {s.name}
                    </button>
                    <span className="text-xs text-muted">
                      מזומן סופי {ils(s.final_cash)} · {when(s.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
