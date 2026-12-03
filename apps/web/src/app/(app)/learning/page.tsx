"use client";

import Link from "next/link";
import { useState } from "react";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Kpi, Loading, Notice, PageHeader, Select, Tabs, Textarea } from "@/components/ui";
import { api, patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ago, ENGINE_HE } from "@/lib/i18n";

type Tab = "draft" | "verified" | "archived";
const SOURCE_HE: Record<string, string> = { quality_gate: "בדיקת איכות", human_feedback: "משוב אנושי" };

export default function Learning() {
  const [tab, setTab] = useState<Tab>("draft");
  const { data, error, loading, reload } = useApi<any>("/learning");
  const canOp = useCan("operator");
  const canAdmin = useCan("admin");
  const act = useAction();
  const [rule, setRule] = useState("");
  const [engine, setEngine] = useState("all");

  const items = (data?.items ?? []).filter((x: any) => x.status === tab);
  const s = data?.stats;
  const decide = async (id: string, status: string) => {
    if (await act.run(() => patch(`/learning/${id}`, { status }))) reload();
  };
  const teach = async () => {
    if (await act.run(() => post("/learning", { engine, rule }))) {
      setRule("");
      setTab("verified");
      reload();
    }
  };
  const toggleAuto = async () => {
    if (await act.run(() => api("/learning/settings", { method: "PUT", body: { auto_verify_lessons: !s.auto_verify } }))) reload();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="למידה מתמשכת"
        subtitle="המערכת לומדת מבדיקות איכות, מתוכניות שדחית ומהמשוב שלך, ומיישמת את הלקחים בכל משימה הבאה של אותו מנוע. היא לא משנה לעצמה מדיניות, הרשאות או תקציב."
      />
      {loading && !data && <Loading />}
      <ErrorBox error={error || act.error} />
      {s && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
          <Kpi label="לקחים פעילים" value={s.by_status.verified ?? 0} tone="success" />
          <Kpi label="ממתינים לאישור" value={s.by_status.draft ?? 0} tone={s.by_status.draft ? "warning" : "neutral"} />
          <Kpi label="מתוך משוב אנושי" value={s.human} />
          <Kpi label="יושמו במשימות" value={s.applied} sub="פעמים שלקח הוכנס לתכנון/ביצוע" />
          <div className="rounded-2xl border border-border bg-surface p-4 text-sm">
            <div className="mb-2 text-muted">אישור אוטומטי ללקחי מכונה</div>
            <Button size="sm" variant={s.auto_verify ? "primary" : "secondary"} onClick={toggleAuto} disabled={!canAdmin} busy={act.busy}>
              {s.auto_verify ? "פעיל — כבה" : "כבוי — הפעל"}
            </Button>
          </div>
        </div>
      )}
      {s?.auto_verify && <Notice tone="warning">! לקחים שהמערכת מפיקה בעצמה מופעלים בלי בדיקה אנושית. אפשר לארכב כל לקח בכל רגע.</Notice>}

      <Card title="למד את המערכת כלל חדש">
        <div className="grid gap-3 md:grid-cols-[12rem_1fr_auto] md:items-end">
          <Field label="מנוע">
            <Select value={engine} onChange={(e) => setEngine(e.target.value)}>
              <option value="all">כל המנועים</option>
              {Object.entries(ENGINE_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="הכלל">
            <Textarea rows={2} value={rule} onChange={(e) => setRule(e.target.value)} placeholder="לדוגמה: כל סכום יוצג בשקלים ובדולרים, עם תאריך שער" />
          </Field>
          <Button variant="primary" onClick={teach} busy={act.busy} disabled={!canOp || rule.trim().length < 5}>
            הוסף
          </Button>
        </div>
      </Card>

      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "draft", label: "ממתינים לאישור", count: s?.by_status.draft ?? 0 },
          { key: "verified", label: "פעילים", count: s?.by_status.verified ?? 0 },
          { key: "archived", label: "בארכיון", count: s?.by_status.archived ?? 0 },
        ]}
      />
      {data && !items.length && <Empty>{tab === "draft" ? "אין לקחים שממתינים. לקחים חדשים נוצרים אחרי כל בדיקת איכות." : "אין לקחים כאן עדיין."}</Empty>}
      <div className="space-y-3">
        {items.map((x: any) => (
          <Card key={x.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
                  <Badge tone="secondary">{x.engine === "all" ? "כל המנועים" : (ENGINE_HE[x.engine] ?? x.engine)}</Badge>
                  <Badge tone={x.source === "human_feedback" ? "success" : "primary"}>{SOURCE_HE[x.source] ?? x.source}</Badge>
                  {x.occurrences > 1 && <Badge tone="warning">חזר {x.occurrences} פעמים</Badge>}
                  {x.applied > 0 && <span className="text-muted">יושם {x.applied} פעמים</span>}
                  <span className="text-muted">{ago(x.created_at)}</span>
                  {x.mission_id && (
                    <Link href={`/missions/${x.mission_id}`} className="text-primary hover:underline">
                      משימת מקור
                    </Link>
                  )}
                </div>
                <div className="font-medium">{x.title}</div>
                <p className="ltr mt-1 text-start text-sm text-muted" dir="auto">
                  {x.rule}
                </p>
              </div>
              {canOp && (
                <div className="flex gap-2">
                  {x.status !== "verified" && (
                    <Button size="sm" variant="primary" onClick={() => decide(x.id, "verified")}>
                      אשר והפעל
                    </Button>
                  )}
                  {x.status !== "archived" && (
                    <Button size="sm" onClick={() => decide(x.id, "archived")}>
                      ארכב
                    </Button>
                  )}
                </div>
              )}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
