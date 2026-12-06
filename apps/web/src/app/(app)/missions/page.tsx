"use client";

import Link from "next/link";
import { useState } from "react";
import {
  Card,
  Empty,
  ErrorBox,
  Input,
  LinkButton,
  Loading,
  PageHeader,
  Select,
  StatusBadge,
  Table,
} from "@/components/ui";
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
  const { data, error, loading } = useApi<any>(`/missions?${params}`, {
    poll: 6000,
  });

  return (
    <div>
      <PageHeader
        title="משימות"
        subtitle="כל משימה עוברת תכנון, אישור, ביצוע מבוקר-תקציב, אימות איכות ודוח סופי."
        actions={
          <LinkButton href="/missions/new" variant="primary">
            + משימה חדשה
          </LinkButton>
        }
      />
      <Card pad={false}>
        <div className="space-y-3 border-b border-border p-3 lg:flex lg:flex-wrap lg:items-center lg:gap-2 lg:space-y-0">
          <div
            role="tablist"
            aria-label="סינון לפי מצב"
            className="no-scrollbar -mx-3 flex gap-1.5 overflow-x-auto px-3 lg:mx-0 lg:flex-wrap lg:gap-1 lg:px-0"
          >
            {Object.entries(GROUPS).map(([k, label]) => (
              <button
                key={k}
                role="tab"
                aria-selected={status === k}
                onClick={() => setStatus(k)}
                className={`shrink-0 whitespace-nowrap rounded-full border px-4 py-2 text-sm transition lg:rounded-lg lg:border-0 lg:px-3 lg:py-1.5 ${status === k ? "border-primary/40 bg-primary/10 font-medium text-primary lg:bg-surface2" : "border-border text-muted hover:text-text"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 lg:ms-auto lg:flex">
            <Select
              value={engine}
              onChange={(e) => setEngine(e.target.value)}
              className="lg:w-44"
              aria-label="מנוע"
            >
              <option value="">כל המנועים</option>
              {Object.entries(ENGINE_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
            <Input
              placeholder="חיפוש…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              type="search"
              className="lg:w-52"
              aria-label="חיפוש"
            />
          </div>
        </div>
        <div className="p-3">
          <ErrorBox error={error} />
          {loading && !data ? (
            <Loading />
          ) : !data?.items.length ? (
            <Empty
              action={
                <LinkButton href="/missions/new" variant="primary">
                  צור משימה
                </LinkButton>
              }
            >
              לא נמצאו משימות.
            </Empty>
          ) : (
            <>
              <ul className="space-y-2.5 sm:hidden">
                {data.items.map((m: any) => (
                  <li key={m.id}>
                    <Link
                      href={`/missions/${m.id}`}
                      className="block rounded-2xl border border-border bg-surface p-4 transition active:scale-[0.99] active:bg-surface2"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="text-xs text-muted">
                            #{m.number} · {he(ENGINE_HE, m.engine)}
                          </div>
                          <div className="mt-0.5 font-semibold leading-snug">
                            {m.title}
                          </div>
                        </div>
                        <StatusBadge status={m.status} />
                      </div>
                      {m.status_reason &&
                        ["blocked", "failed", "paused"].includes(m.status) && (
                          <div className="mt-1.5 line-clamp-2 text-xs text-muted">
                            {m.status_reason}
                          </div>
                        )}
                      <div className="mt-3 flex items-center justify-between text-xs text-muted">
                        <span className="tabular-nums">
                          {usd(m.spent_usd)} / {usd(m.budget_limit_usd)} ·{" "}
                          {m.steps_used}/{m.max_steps} צעדים
                        </span>
                        <span>{ago(m.updated_at)}</span>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
              <div className="hidden sm:block">
                <Table
                  head={[
                    "#",
                    "משימה",
                    "מנוע",
                    "סטטוס",
                    "עדיפות",
                    "צעדים",
                    "עלות / תקציב",
                    "עודכן",
                  ]}
                >
                  {data.items.map((m: any) => (
                    <tr key={m.id} className="hover:bg-surface2/40">
                      <td className="px-3 py-2.5 text-muted tabular-nums">
                        {m.number}
                      </td>
                      <td className="max-w-md px-3 py-2.5">
                        <Link
                          href={`/missions/${m.id}`}
                          className="font-medium hover:text-primary"
                        >
                          {m.title}
                        </Link>
                        {m.status_reason &&
                          ["blocked", "failed", "paused"].includes(
                            m.status,
                          ) && (
                            <div className="truncate text-xs text-muted">
                              {m.status_reason}
                            </div>
                          )}
                      </td>
                      <td className="px-3 py-2.5 text-muted">
                        {he(ENGINE_HE, m.engine)}
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={m.status} />
                      </td>
                      <td className="px-3 py-2.5 text-muted">
                        {he(PRIORITY_HE, m.priority)}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums text-muted">
                        {m.steps_used}/{m.max_steps}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums">
                        {usd(m.spent_usd)}{" "}
                        <span className="text-muted">
                          / {usd(m.budget_limit_usd)}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-xs text-muted">
                        {ago(m.updated_at)}
                      </td>
                    </tr>
                  ))}
                </Table>
              </div>
            </>
          )}
          {data && (
            <div className="px-3 pt-2 text-xs text-muted">
              סה״כ {data.total} משימות
              {status ? ` · ${GROUPS[status] ?? STATUS_HE[status]}` : ""}
            </div>
          )}
        </div>
      </Card>
    </div>
  );
}
