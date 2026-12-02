"use client";

import { useState } from "react";
import { BarChart } from "@/components/charts";
import { useCan } from "@/components/shell";
import { Button, Card, Empty, ErrorBox, Input, Kpi, Loading, Meter, PageHeader, Select, Table, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ACTION_HE, ENGINE_HE, he, num, usd, when } from "@/lib/i18n";

type T = "costs" | "audit";

export default function AuditPage() {
  const [tab, setTab] = useState<T>("costs");
  return (
    <div>
      <PageHeader title="ביקורת ועלויות" subtitle="כל שימוש במודל נמדד ומשויך למשימה, לסוכן ולמנוע. יומן הביקורת הוא append-only — לא ניתן לערוך או למחוק רשומות." />
      <Tabs<T>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "costs", label: "עלויות ושימוש" },
          { key: "audit", label: "יומן ביקורת" },
        ]}
      />
      {tab === "costs" ? <Costs /> : <AuditLog />}
    </div>
  );
}

function Costs() {
  const [days, setDays] = useState(30);
  const { data, error, loading } = useApi<any>(`/usage/costs?days=${days}`);
  if (loading && !data) return <Loading />;
  if (error && !data) return <ErrorBox error={error} />;
  const d = data;
  const daily = Object.entries(d.by_day as Record<string, number>).map(([day, v]) => ({ label: day.slice(5).split("-").reverse().join("/"), value: v }));
  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Select value={days} onChange={(e) => setDays(Number(e.target.value))} className="w-40" aria-label="טווח">
          <option value={7}>7 ימים</option>
          <option value={30}>30 ימים</option>
          <option value={90}>90 ימים</option>
        </Select>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label={`עלות ב-${days} ימים`} value={usd(d.total_usd, 4)} />
        <Kpi label="קריאות למודל" value={num(d.calls)} />
        <Kpi label="הוצאה החודש" value={usd(d.month_spend_usd, 4)} sub={`תקרה ${usd(d.monthly_budget_usd, 0)}`} />
        <Card>
          <Meter value={d.month_spend_usd} max={d.monthly_budget_usd} label="ניצול תקציב חודשי" />
        </Card>
      </div>
      <Card title="עלות יומית (USD)">{daily.length ? <BarChart data={daily} valueLabel="USD" format={(v) => usd(v, 2)} /> : <Empty>אין שימוש בטווח.</Empty>}</Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="לפי מודל">
          <Table head={["מודל", "קריאות", "טוקנים in/out", "עלות"]}>
            {Object.entries(d.by_model).map(([m, v]: any) => (
              <tr key={m}>
                <td className="px-3 py-2 font-mono text-xs ltr text-start">{m}</td>
                <td className="px-3 py-2 tabular-nums">{v.calls}</td>
                <td className="px-3 py-2 text-xs tabular-nums text-muted">
                  {num(v.input_tokens)}/{num(v.output_tokens)}
                </td>
                <td className="px-3 py-2 tabular-nums">{usd(v.cost_usd, 4)}</td>
              </tr>
            ))}
          </Table>
        </Card>
        <Card title="לפי מנוע">
          <ul className="space-y-2 text-sm">
            {Object.entries(d.by_engine as Record<string, number>)
              .sort((a, b) => b[1] - a[1])
              .map(([k, v]) => (
                <li key={k} className="flex justify-between">
                  <span>{he(ENGINE_HE, k)}</span>
                  <span className="tabular-nums">{usd(v, 4)}</span>
                </li>
              ))}
          </ul>
        </Card>
        <Card title="משימות יקרות">
          <ul className="space-y-2 text-sm">
            {d.by_mission.map((m: any) => (
              <li key={m.mission_id} className="flex justify-between gap-2">
                <a href={`/missions/${m.mission_id}`} className="truncate hover:text-primary">
                  {m.title}
                </a>
                <span className="shrink-0 tabular-nums">{usd(m.cost_usd, 4)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function AuditLog() {
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [offset, setOffset] = useState(0);
  const p = new URLSearchParams({ limit: "50", offset: String(offset) });
  if (action) p.set("action", action);
  if (actor) p.set("actor", actor);
  const { data, error, loading } = useApi<any>(`/audit/events?${p}`);
  const canExport = useCan("admin");
  const act = useAction();

  const exportCsv = () =>
    act.run(async () => {
      const csv = await api<string>("/audit/export");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      a.download = "nexus-audit.csv";
      a.click();
      URL.revokeObjectURL(a.href);
    });

  return (
    <Card
      pad={false}
      actions={
        canExport && (
          <Button size="sm" onClick={exportCsv} busy={act.busy}>
            ⇩ ייצוא CSV
          </Button>
        )
      }
      title={data ? `${data.total} אירועים` : "אירועים"}
    >
      <div className="flex flex-wrap gap-2 border-b border-border p-3">
        <Select
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setOffset(0);
          }}
          className="w-56"
          aria-label="פעולה"
        >
          <option value="">כל הפעולות</option>
          {Object.entries(ACTION_HE).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
        <Input
          placeholder="סינון לפי מבצע (user:… / agent:…)"
          value={actor}
          onChange={(e) => {
            setActor(e.target.value);
            setOffset(0);
          }}
          className="w-72"
        />
      </div>
      <div className="p-3">
        <ErrorBox error={error || act.error} />
        {loading && !data ? (
          <Loading />
        ) : !data?.items.length ? (
          <Empty>אין אירועים.</Empty>
        ) : (
          <Table head={["זמן", "פעולה", "מבצע", "אובייקט", "פרטים", "Trace"]}>
            {data.items.map((e: any) => (
              <tr key={e.id}>
                <td className="whitespace-nowrap px-3 py-2 text-xs text-muted">{when(e.timestamp)}</td>
                <td className="px-3 py-2">{ACTION_HE[e.action] ?? e.action}</td>
                <td className="px-3 py-2 font-mono text-xs ltr text-start">{e.actor}</td>
                <td className="px-3 py-2 text-xs text-muted">
                  {e.object_type}
                  {e.object_id && <span className="font-mono"> {e.object_id.slice(0, 8)}</span>}
                </td>
                <td className="max-w-md px-3 py-2 font-mono text-xs text-muted ltr text-start">
                  <div className="truncate">{e.metadata && Object.keys(e.metadata).length ? JSON.stringify(e.metadata) : ""}</div>
                </td>
                <td className="px-3 py-2 font-mono text-xs text-muted">{e.trace_id?.slice(0, 8)}</td>
              </tr>
            ))}
          </Table>
        )}
        {data && data.total > 50 && (
          <div className="mt-3 flex items-center justify-between text-xs text-muted">
            <Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>
              הקודם
            </Button>
            <span>
              {offset + 1}–{Math.min(offset + 50, data.total)} מתוך {data.total}
            </span>
            <Button size="sm" disabled={offset + 50 >= data.total} onClick={() => setOffset(offset + 50)}>
              הבא
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}
