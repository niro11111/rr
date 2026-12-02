"use client";

import Link from "next/link";
import { useState } from "react";
import { Card, Empty, ErrorBox, Input, LinkButton, Loading, PageHeader, Select, StatusBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { ago, ENGINE_HE, he, PRIORITY_HE, STATUS_HE, usd } from "@/lib/i18n";

const GROUPS: Record<string, string> = {
  "": "הכל",
  "received,planning,delegated,running,validation": "פעילות",
  "awaiting_approval,review": "ממתינות לי",
  "blocked,failed,paused,expired": "דורשות טיפול",
  completed: "הושלמו",
  cancelled: "בוטלו",
};

export default function MissionsPage() {
  const [status, setStatus] = useState("");
  const [engine, setEngine] = useState("");
  const [q, setQ] = useState("");
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (engine) params.set("engine", engine);
  if (q.trim().length >= 2) params.set("q", q.trim());
  const { data, error, loading } = useApi<any>(`/missions?${params}`, { poll: 6000 });

  return (
    <div>
      <PageHeader
        title="משימות"
        subtitle="כל משימה עוברת תכנון, אישור, ביצוע מבוקר-תקציב, אימות איכות ודוח סופי."
        actions={<LinkButton href="/missions/new" variant="primary">+ משימה חדשה</LinkButton>}
      />
      <Card pad={false}>
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <div className="flex flex-wrap gap-1">
            {Object.entries(GROUPS).map(([k, label]) => (
              <button key={k} onClick={() => setStatus(k)} className={`rounded-lg px-3 py-1.5 text-sm ${status === k ? "bg-surface2 text-primary" : "text-muted hover:text-text"}`}>
                {label}
              </button>
            ))}
          </div>
          <div className="ms-auto flex gap-2">
            <Select value={engine} onChange={(e) => setEngine(e.target.value)} className="w-44" aria-label="מנוע">
              <option value="">כל המנועים</option>
              {Object.entries(ENGINE_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
            <Input placeholder="חיפוש…" value={q} onChange={(e) => setQ(e.target.value)} className="w-52" aria-label="חיפוש" />
          </div>
        </div>
        <div className="p-3">
          <ErrorBox error={error} />
          {loading && !data ? (
            <Loading />
          ) : !data?.items.length ? (
            <Empty action={<LinkButton href="/missions/new" variant="primary">צור משימה</LinkButton>}>לא נמצאו משימות.</Empty>
          ) : (
            <Table head={["#", "משימה", "מנוע", "סטטוס", "עדיפות", "צעדים", "עלות / תקציב", "עודכן"]}>
              {data.items.map((m: any) => (
                <tr key={m.id} className="hover:bg-surface2/40">
                  <td className="px-3 py-2.5 text-muted tabular-nums">{m.number}</td>
                  <td className="max-w-md px-3 py-2.5">
                    <Link href={`/missions/${m.id}`} className="font-medium hover:text-primary">
                      {m.title}
                    </Link>
                    {m.status_reason && ["blocked", "failed", "paused"].includes(m.status) && <div className="truncate text-xs text-muted">{m.status_reason}</div>}
                  </td>
                  <td className="px-3 py-2.5 text-muted">{he(ENGINE_HE, m.engine)}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={m.status} />
                  </td>
                  <td className="px-3 py-2.5 text-muted">{he(PRIORITY_HE, m.priority)}</td>
                  <td className="px-3 py-2.5 tabular-nums text-muted">
                    {m.steps_used}/{m.max_steps}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums">
                    {usd(m.spent_usd)} <span className="text-muted">/ {usd(m.budget_limit_usd)}</span>
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted">{ago(m.updated_at)}</td>
                </tr>
              ))}
            </Table>
          )}
          {data && <div className="px-3 pt-2 text-xs text-muted">סה״כ {data.total} משימות{status ? ` · ${GROUPS[status] ?? STATUS_HE[status]}` : ""}</div>}
        </div>
      </Card>
    </div>
  );
}
