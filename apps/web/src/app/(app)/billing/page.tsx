"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Loading, Meter, Notice, PageHeader } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";

type Plan = { key: string; name: string; ai_cap_usd: number; max_members: number; purchasable: boolean };
type Billing = {
  enabled: boolean;
  plan: Plan | null;
  status: string;
  current_period_end: number | null;
  cancel_at_period_end: boolean;
  has_customer: boolean;
  plans: Plan[];
  usage: { ai_spend_usd: number; ai_cap_usd: number; workspace_budget_usd: number };
};

const STATUS_HE: Record<string, [string, "success" | "warning" | "danger" | "neutral"]> = {
  active: ["פעיל", "success"],
  trialing: ["תקופת ניסיון", "success"],
  past_due: ["תשלום נכשל", "danger"],
  canceled: ["בוטל", "warning"],
  self_hosted: ["התקנה עצמית", "neutral"],
};

function CheckoutResult() {
  const status = useSearchParams().get("status");
  if (status === "success") return <Notice tone="success">✓ התשלום התקבל. התוכנית תתעדכן תוך מספר שניות.</Notice>;
  if (status === "cancelled") return <Notice tone="warning">התשלום בוטל. לא חויבת.</Notice>;
  return null;
}

export default function BillingPage() {
  const { data, error, loading } = useApi<Billing>("/billing");
  const isOwner = useCan("owner");
  const act = useAction();

  const go = async (fn: () => Promise<{ url: string }>) => {
    const r = await act.run(fn);
    if (r?.url) window.location.assign(r.url);
  };

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErrorBox error={error} />;
  if (!data) return null;
  const [statusLabel, statusTone] = STATUS_HE[data.status] ?? [data.status, "neutral"];
  const usd = (n: number) => `$${n.toFixed(2)}`;

  return (
    <div className="space-y-6">
      <PageHeader title="חיוב ומנוי" subtitle="התוכנית של סביבת העבודה, שימוש ה-AI החודשי וניהול התשלום." />
      <Suspense fallback={null}>
        <CheckoutResult />
      </Suspense>
      <ErrorBox error={act.error} />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="המצב הנוכחי">
          <dl className="space-y-3 text-sm">
            <div className="flex items-center justify-between">
              <dt className="text-muted">תוכנית</dt>
              <dd className="font-semibold">{data.plan ? data.plan.name : "ללא הגבלת תוכנית"}</dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-muted">סטטוס</dt>
              <dd>
                <Badge tone={statusTone} icon>
                  {statusLabel}
                </Badge>
              </dd>
            </div>
            {data.current_period_end && (
              <div className="flex items-center justify-between">
                <dt className="text-muted">{data.cancel_at_period_end ? "מסתיים ב" : "חידוש הבא"}</dt>
                <dd>{new Date(data.current_period_end * 1000).toLocaleDateString("he-IL")}</dd>
              </div>
            )}
          </dl>
          <div className="mt-5">
            <Meter value={data.usage.ai_spend_usd} max={data.usage.ai_cap_usd} label={`שימוש AI החודש · ${usd(data.usage.ai_spend_usd)} מתוך ${usd(data.usage.ai_cap_usd)}`} />
            <p className="mt-2 text-xs text-muted">
              התקרה בפועל היא הנמוכה מבין מגבלת התוכנית לבין תקציב ה-AI החודשי שהבעלים קבע בהגדרות ({usd(data.usage.workspace_budget_usd)}).
            </p>
          </div>
          {data.status === "past_due" && (
            <div className="mt-4">
              <Notice tone="danger">התשלום האחרון נכשל. עדכן אמצעי תשלום כדי לא לאבד את התוכנית.</Notice>
            </div>
          )}
          {isOwner && data.has_customer && (
            <Button className="mt-4" onClick={() => go(() => post("/billing/portal"))} busy={act.busy}>
              ניהול מנוי, חשבוניות ואמצעי תשלום
            </Button>
          )}
        </Card>

        {!data.enabled && (
          <Card title="חיוב כבוי">
            <p className="text-sm text-muted">
              המערכת רצה במצב התקנה עצמית, ללא תוכניות ותשלומים. התקרה היחידה היא תקציב ה-AI החודשי בהגדרות. להפעלת מנויים הגדר בשרת את{" "}
              <code className="ltr font-mono text-xs">STRIPE_SECRET_KEY</code>, <code className="ltr font-mono text-xs">STRIPE_WEBHOOK_SECRET</code> ומזהי המחיר{" "}
              <code className="ltr font-mono text-xs">STRIPE_PRICE_PRO</code> ו-<code className="ltr font-mono text-xs">STRIPE_PRICE_BUSINESS</code>.
            </p>
          </Card>
        )}
      </div>

      {data.enabled && (
        <div className="grid gap-4 md:grid-cols-3">
          {data.plans.map((p) => {
            const current = data.plan?.key === p.key;
            return (
              <Card key={p.key} title={p.name} actions={current ? <Badge tone="success">התוכנית שלך</Badge> : undefined}>
                <ul className="space-y-1.5 text-sm">
                  <li>שימוש AI עד {usd(p.ai_cap_usd)} בחודש</li>
                  <li>עד {p.max_members} חברי צוות</li>
                  <li>כל המנועים, אישורים, ביקורת ואינטגרציות</li>
                </ul>
                {!current && p.key !== "free" && isOwner && (
                  <Button variant="primary" className="mt-4 w-full" disabled={!p.purchasable} busy={act.busy} onClick={() => go(() => post("/billing/checkout", { plan: p.key }))}>
                    {p.purchasable ? `שדרג ל-${p.name}` : "לא זמין לרכישה"}
                  </Button>
                )}
                {!isOwner && !current && p.key !== "free" && <p className="mt-4 text-xs text-muted">רק בעל סביבת העבודה יכול לשנות תוכנית.</p>}
              </Card>
            );
          })}
        </div>
      )}
      <p className="text-xs text-muted">התשלום מתבצע בדף המאובטח של Stripe. פרטי כרטיס האשראי לא נשמרים ב-NEXUS.</p>
    </div>
  );
}
