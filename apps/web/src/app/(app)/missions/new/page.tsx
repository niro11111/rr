"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useCan } from "@/components/shell";
import { Button, Card, ErrorBox, Field, Input, Notice, PageHeader, Select, Textarea } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ENGINE_HE } from "@/lib/i18n";

const lines = (s: string) =>
  s
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean)
    .slice(0, 20);

export default function NewMission() {
  const router = useRouter();
  const canRun = useCan("operator");
  const { data: engines } = useApi<any>("/engines");
  const [f, setF] = useState({ title: "", objective: "", engine: "core", scope: "", constraints: "", success: "", deliverables: "", priority: "normal", budget: "", hours: "1" });
  const idem = useRef(crypto.randomUUID());
  const { busy, error, run } = useAction();
  const [cmd, setCmd] = useState("");
  const [intake, setIntake] = useState<any>(null);
  const parse = useAction();
  const analyze = async () => {
    const r = await parse.run(() => post("/intake", { text: cmd }));
    if (!r) return;
    setIntake(r);
    const d = r.draft;
    setF((x) => ({
      ...x,
      title: d.title,
      objective: d.objective,
      engine: d.engine,
      priority: d.priority,
      deliverables: d.deliverables.join("\n"),
      success: d.success_criteria.join("\n"),
      constraints: d.constraints.join("\n"),
    }));
  };
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF((x) => ({ ...x, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const body = {
      title: f.title.trim() || f.objective.trim().slice(0, 80),
      objective: f.objective.trim(),
      engine: f.engine,
      scope: f.scope,
      constraints: lines(f.constraints),
      success_criteria: lines(f.success),
      deliverables: lines(f.deliverables),
      priority: f.priority,
      budget_limit_usd: f.budget ? Number(f.budget) : null,
      time_limit_s: Math.round(Number(f.hours || 1) * 3600),
    };
    // Idempotency-Key makes a double-submit create exactly one mission.
    const m = await run(() => post("/missions", body, { "Idempotency-Key": idem.current }));
    if (m) router.push(`/missions/${m.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader title="משימה חדשה" subtitle="תאר את המטרה בשפה חופשית. NEXUS יבנה תוכנית עם משימות-משנה, סוכנים, עלות משוערת וסיכונים — ויבקש את אישורך לפני ביצוע." />
      {!canRun && <Notice tone="warning">! לתפקיד צופה אין הרשאה ליצור משימות.</Notice>}

      <Card title="פקודה חופשית" className="mb-6">
        <p className="mb-3 text-sm text-muted">כתוב מה אתה צריך במילים שלך. NEXUS ינתב למנוע המתאים וימלא טיוטה בטופס למטה — אתה עורך ומאשר.</p>
        <div className="flex flex-col gap-2 md:flex-row">
          <Textarea rows={2} value={cmd} onChange={(e) => setCmd(e.target.value)} placeholder="לדוגמה: תבדוק את החוזה עם הספק ותגיד לי מתי צריך לחדש ומה הסיכונים" />
          <Button onClick={analyze} busy={parse.busy} disabled={cmd.trim().length < 5 || !canRun} className="md:self-start">
            נתח ומלא טיוטה
          </Button>
        </div>
        <ErrorBox error={parse.error} />
        {intake && (
          <div className="mt-3 space-y-1 text-sm">
            <div>
              נותב ל<b>{ENGINE_HE[intake.draft.engine]}</b>
              {intake.routing.playbook && " · זוהתה פקודה מוכנה"}
            </div>
            {intake.notes.map((n: string) => (
              <div key={n} className="text-muted">
                {n}
              </div>
            ))}
            {intake.routing.product && (
              <Link href={`/products/${intake.routing.product}`} className="text-primary hover:underline">
                פתח את מנוע המוצר המתאים ←
              </Link>
            )}
          </div>
        )}
      </Card>

      {engines?.playbooks && (
        <Card title="פקודות מוכנות (Playbooks)" className="mb-6">
          <div className="grid gap-2 md:grid-cols-2">
            {engines.playbooks.map((p: any) => (
              <button
                key={p.key}
                type="button"
                onClick={() => setF((x) => ({ ...x, objective: p.command, engine: p.engine, title: p.command.split(/[.,:]/)[0].slice(0, 80) }))}
                className="rounded-lg border border-border p-3 text-start text-sm transition hover:border-primary/50 hover:bg-surface2"
              >
                <div className="mb-1 text-xs text-primary">{ENGINE_HE[p.engine]}</div>
                {p.command}
              </button>
            ))}
          </div>
        </Card>
      )}

      <form onSubmit={submit}>
        <Card title="הגדרת המשימה">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="md:col-span-2">
              <Field label="מטרה / פקודה *">
                <Textarea required minLength={5} value={f.objective} onChange={set("objective")} rows={4} placeholder="לדוגמה: חקור את שוק כלי האוטומציה לעסקים קטנים בישראל והצג 3 הזדמנויות עם ראיות." />
              </Field>
            </div>
            <Field label="כותרת" hint="ברירת מחדל: תחילת המטרה">
              <Input value={f.title} onChange={set("title")} maxLength={300} />
            </Field>
            <Field label="מנוע">
              <Select value={f.engine} onChange={set("engine")}>
                {Object.entries(ENGINE_HE).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="היקף (Scope)">
              <Textarea value={f.scope} onChange={set("scope")} rows={2} placeholder="מה בתוך המשימה ומה מחוץ לה" />
            </Field>
            <Field label="מגבלות" hint="שורה לכל מגבלה">
              <Textarea value={f.constraints} onChange={set("constraints")} rows={2} placeholder="מקורות ציבוריים בלבד" />
            </Field>
            <Field label="קריטריוני הצלחה" hint="שורה לכל קריטריון">
              <Textarea value={f.success} onChange={set("success")} rows={2} />
            </Field>
            <Field label="תוצרים נדרשים" hint="שורה לכל תוצר">
              <Textarea value={f.deliverables} onChange={set("deliverables")} rows={2} placeholder="דוח מחקר עם מקורות" />
            </Field>
            <Field label="עדיפות">
              <Select value={f.priority} onChange={set("priority")}>
                <option value="low">נמוכה</option>
                <option value="normal">רגילה</option>
                <option value="high">גבוהה</option>
                <option value="urgent">דחופה</option>
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="תקציב (USD)" hint="ריק = ברירת המחדל של הסביבה">
                <Input type="number" min={0} max={500} step="any" value={f.budget} onChange={set("budget")} className="ltr" />
              </Field>
              <Field label="מגבלת זמן (שעות)">
                <Input type="number" min={0.5} max={168} step={0.5} value={f.hours} onChange={set("hours")} className="ltr" />
              </Field>
            </div>
          </div>
          <div className="mt-5 flex items-center justify-between gap-3 border-t border-border pt-4">
            <p className="text-xs text-muted">תקרת תקציב קשיחה: הביצוע נעצר אוטומטית כשהעלות מגיעה לתקרה. פעולות חיצוניות לעולם לא מבוצעות ללא אישור.</p>
            <Button variant="primary" type="submit" busy={busy} disabled={!canRun}>
              צור משימה ובנה תוכנית
            </Button>
          </div>
          <div className="mt-3">
            <ErrorBox error={error} />
          </div>
        </Card>
      </form>
    </div>
  );
}
