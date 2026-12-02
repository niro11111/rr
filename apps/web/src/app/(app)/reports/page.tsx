"use client";

import { useState } from "react";
import { ArtifactViewer } from "@/components/artifact-viewer";
import { Markdown } from "@/components/markdown";
import { useCan } from "@/components/shell";
import { Button, Card, ErrorBox, Kpi, Loading, PageHeader } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { usd } from "@/lib/i18n";

export default function WeeklyReport() {
  const canRun = useCan("operator");
  const [days, setDays] = useState(7);
  const { data, error, loading } = useApi<any>(`/reports/weekly?days=${days}`);
  const act = useAction();
  const [savedId, setSavedId] = useState<string | null>(null);

  const save = async () => {
    const a = await act.run(() => post(`/reports/weekly/save?days=${days}`));
    if (a) setSavedId(a.id);
  };
  const download = () => {
    const blob = new Blob([data.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const el = document.createElement("a");
    el.href = url;
    el.download = `nexus-weekly-${data.generated_at.slice(0, 10)}.md`;
    el.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="סיכום תפעולי"
        subtitle="מה הושלם, מה נתקע, מה למדנו, מה העלות ומה מומלץ — נבנה מהנתונים במערכת, ללא עלות AI."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {[7, 14, 30].map((d) => (
              <Button key={d} size="sm" variant={d === days ? "primary" : "secondary"} onClick={() => setDays(d)}>
                {d} ימים
              </Button>
            ))}
            {data && <Button size="sm" onClick={download}>הורד Markdown</Button>}
            <Button size="sm" variant="primary" onClick={save} busy={act.busy} disabled={!canRun || !data}>
              שמור כתוצר
            </Button>
          </div>
        }
      />
      <ErrorBox error={act.error} />
      {loading && !data && <Loading />}
      {!data && <ErrorBox error={error} />}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <Kpi label="הושלמו" value={data.completed.length} tone="success" />
            <Kpi label="בתהליך" value={data.in_progress.length} tone="primary" />
            <Kpi label="חסומות / נכשלו" value={data.blocked.length} tone={data.blocked.length ? "danger" : "neutral"} href="/pulse" />
            <Kpi label="אישורים ממתינים" value={data.approvals_needed.length} tone={data.approvals_needed.length ? "warning" : "neutral"} href="/approvals" />
            <Kpi label="עלות בתקופה" value={usd(data.cost_usd)} sub={`החודש ${usd(data.month_spend_usd)} / ${usd(data.monthly_budget_usd, 0)}`} />
          </div>
          <Card>
            <Markdown text={data.markdown} />
          </Card>
        </>
      )}
      <ArtifactViewer id={savedId} onClose={() => setSavedId(null)} />
    </div>
  );
}
