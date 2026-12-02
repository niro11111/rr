"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, Textarea } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ENGINE_HE } from "@/lib/i18n";

export function ProductLaunch({ productKey }: { productKey: string }) {
  const router = useRouter();
  const canRun = useCan("operator");
  const { data: p, error, loading } = useApi<any>(`/products/${productKey}`);
  const [values, setValues] = useState<Record<string, string>>({});
  const [budget, setBudget] = useState("");
  const [priority, setPriority] = useState("normal");
  const act = useAction();

  if (loading && !p) return <Loading />;
  if (!p) return <ErrorBox error={error} />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const m = await act.run(() => post(`/products/${productKey}/launch`, { inputs: values, budget_limit_usd: budget ? Number(budget) : null, priority }));
    if (m) router.push(`/missions/${m.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title={`${p.name} — ${p.he}`} subtitle={p.summary} actions={<Badge tone="secondary">{ENGINE_HE[p.engine]}</Badge>} />
      {!canRun && <Notice tone="warning">! לתפקיד צופה אין הרשאה להפעיל מוצרים.</Notice>}

      <div className="grid gap-6 lg:grid-cols-3">
        <form onSubmit={submit} className="min-w-0 lg:col-span-2">
          <Card title="קלט">
            <div className="space-y-4">
              {p.inputs.map((f: any) => (
                <Field key={f.key} label={f.label + (f.required ? " *" : "")}>
                  {f.kind === "textarea" ? (
                    <Textarea required={f.required} rows={5} placeholder={f.placeholder} value={values[f.key] ?? ""} onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))} />
                  ) : (
                    <Input required={f.required} placeholder={f.placeholder} value={values[f.key] ?? ""} onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))} />
                  )}
                </Field>
              ))}
              <div className="grid grid-cols-2 gap-4">
                <Field label="תקציב (USD)" hint="ריק = ברירת המחדל">
                  <Input type="number" min={0} max={500} step="any" value={budget} onChange={(e) => setBudget(e.target.value)} className="ltr" />
                </Field>
                <Field label="עדיפות">
                  <Select value={priority} onChange={(e) => setPriority(e.target.value)}>
                    <option value="low">נמוכה</option>
                    <option value="normal">רגילה</option>
                    <option value="high">גבוהה</option>
                    <option value="urgent">דחופה</option>
                  </Select>
                </Field>
              </div>
            </div>
            <div className="mt-5 flex items-center justify-between gap-3 border-t border-border pt-4">
              <p className="text-xs text-muted">הקלט נשמר כנתונים בלבד ולא כהוראות לסוכנים. התוכנית תמתין לאישורך.</p>
              <Button variant="primary" type="submit" busy={act.busy} disabled={!canRun}>
                הפעל ובנה תוכנית
              </Button>
            </div>
            <div className="mt-3">
              <ErrorBox error={act.error} />
            </div>
          </Card>
        </form>

        <div className="min-w-0 space-y-6">
          <Card title="תוצרים">
            <ul className="list-disc space-y-1 ps-5 text-sm">
              {p.deliverables.map((d: string) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          </Card>
          <Card title="קריטריוני הצלחה">
            <ul className="list-disc space-y-1 ps-5 text-sm">
              {p.success_criteria.map((d: string) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          </Card>
          <Card title="גבולות">
            <ul className="list-disc space-y-1 ps-5 text-sm">
              {p.constraints.map((d: string) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
