"use client";

import { useState } from "react";
import { ApprovalCard } from "@/components/approval-card";
import { Card, Empty, ErrorBox, Loading, PageHeader, Tabs } from "@/components/ui";
import { useApi } from "@/lib/hooks";

type T = "pending" | "approved,rejected" | "expired,cancelled";

export default function ApprovalsPage() {
  const [tab, setTab] = useState<T>("pending");
  const { data, error, loading, reload } = useApi<any>(`/approvals?status=${tab}`, { poll: 8000 });

  return (
    <div>
      <PageHeader
        title="מרכז אישורים"
        subtitle="כל פעולה בעלת השפעה — תוכנית, פעולה חיצונית, שחרור גרסה או הוצאה — ממתינה כאן. האישור קשור ל-hash של התוכן המדויק: אם משהו השתנה אחרי שראית אותו, האישור נכשל."
      />
      <Tabs<T>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "pending", label: "ממתינים" },
          { key: "approved,rejected", label: "הוחלט" },
          { key: "expired,cancelled", label: "פג תוקף / בוטל" },
        ]}
      />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-3 xl:col-span-2">
          <ErrorBox error={error} />
          {loading && !data ? (
            <Loading />
          ) : !data?.items.length ? (
            <Empty>{tab === "pending" ? "אין פעולות שממתינות לאישור." : "אין רשומות."}</Empty>
          ) : (
            data.items.map((a: any) => <ApprovalCard key={a.id} a={a} onDone={reload} />)
          )}
        </div>
        <Card title="רמות אוטונומיה">
          <ul className="space-y-3 text-sm">
            {data &&
              Object.entries(data.levels).map(([k, v]: any) => (
                <li key={k}>
                  <div className="font-semibold">{v.name}</div>
                  <div className="text-muted">{v.actions}</div>
                  <div className="text-xs text-muted/80">{v.limit}</div>
                </li>
              ))}
          </ul>
          <p className="mt-4 border-t border-border pt-3 text-xs text-muted">
            תוכנית: מפעיל ומעלה · פעולה חיצונית ושחרור לייצור: מנהל ומעלה · הוצאה כספית: בעלים בלבד. אישורים פגים אוטומטית.
          </p>
        </Card>
      </div>
    </div>
  );
}
