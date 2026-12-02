"use client";

import Link from "next/link";
import { useState } from "react";
import { post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { APPROVAL_KIND_HE, ENGINE_HE, he, RISK_HE, ROLE_HE, usd, when } from "@/lib/i18n";
import { useSession } from "./shell";
import { Badge, Button, ErrorBox, Mono, StatusBadge, Textarea } from "./ui";

const RANK: Record<string, number> = { viewer: 0, operator: 1, admin: 2, owner: 3 };

function PlanPreview({ p }: { p: any }) {
  const plan = p.plan ?? p;
  if (!plan?.tasks) return null;
  return (
    <div className="space-y-2 text-sm">
      {plan.summary && <p className="text-muted">{plan.summary}</p>}
      <ol className="space-y-1.5">
        {plan.tasks.map((t: any) => (
          <li key={t.key} className="rounded-lg border border-border/70 bg-bg/50 px-3 py-2">
            <div className="flex flex-wrap items-center gap-2">
              <Mono className="text-muted">{t.key}</Mono>
              <span className="font-medium">{t.title}</span>
              <Badge>{he(ENGINE_HE, t.engine)}</Badge>
              <span className="text-xs text-muted">{t.role}</span>
              {t.depends_on?.length > 0 && <span className="text-xs text-muted">← תלוי ב-{t.depends_on.join(", ")}</span>}
            </div>
            {t.deliverable && <div className="mt-1 text-xs text-muted">תוצר: {t.deliverable}</div>}
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-4 text-xs text-muted">
        {plan.estimated_cost_usd != null && <span>עלות משוערת: {usd(plan.estimated_cost_usd)}</span>}
        {p.budget_limit_usd != null && <span>תקרת תקציב: {usd(p.budget_limit_usd)}</span>}
        {plan.risk_level && <span>רמת סיכון: {he(RISK_HE, plan.risk_level)}</span>}
      </div>
      {plan.risks?.length > 0 && (
        <ul className="list-disc ps-5 text-xs text-muted">
          {plan.risks.map((r: string, i: number) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ApprovalCard({ a, onDone, showMission = true }: { a: any; onDone?: () => void; showMission?: boolean }) {
  const { me } = useSession();
  const [comment, setComment] = useState("");
  const [showPayload, setShowPayload] = useState(a.kind === "plan" && a.status === "pending");
  const { busy, error, run } = useAction();
  const allowed = (RANK[me.workspace.role] ?? 0) >= (RANK[a.min_role] ?? 1);
  const pending = a.status === "pending";

  const decide = async (approve: boolean) => {
    // The exact hash the reviewer saw is sent back; the server recomputes it from the stored payload.
    const r = await run(() => post(`/approvals/${a.id}/${approve ? "approve" : "reject"}`, { action_hash: a.action_hash, comment }));
    if (r) onDone?.();
  };

  const tone = a.risk === "high" || a.risk === "critical" ? "danger" : a.risk === "medium" ? "warning" : "neutral";

  return (
    <article className="rounded-xl border border-border bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="secondary">{he(APPROVAL_KIND_HE, a.kind)}</Badge>
            <Badge tone={tone} icon>
              סיכון {he(RISK_HE, a.risk)}
            </Badge>
            <Badge>L{a.autonomy_level}</Badge>
            <span className="text-muted">מאשר מינימלי: {he(ROLE_HE, a.min_role)}</span>
          </div>
          <h3 className="mt-2 font-semibold">{a.title}</h3>
          {a.impact && <p className="mt-1 text-sm text-muted">השפעה: {a.impact}</p>}
          {a.reason && <p className="mt-1 text-sm text-muted">סיבה: {a.reason}</p>}
        </div>
        <StatusBadge status={a.status} />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span>
          Hash: <Mono>{a.action_hash.slice(0, 16)}…</Mono>
        </span>
        <span>נוצר: {when(a.created_at)}</span>
        {a.expires_at && pending && <span>פג תוקף: {when(a.expires_at)}</span>}
        {a.requested_by && <span>ביקש: {a.requested_by}</span>}
        {showMission && a.mission_id && (
          <Link className="text-primary hover:underline" href={`/missions/${a.mission_id}`}>
            למשימה
          </Link>
        )}
        <button className="text-primary hover:underline" onClick={() => setShowPayload((s) => !s)}>
          {showPayload ? "הסתר פרטים" : "הצג בדיוק מה מאושר"}
        </button>
      </div>

      {showPayload && (
        <div className="mt-3 rounded-lg border border-border bg-bg/60 p-3">
          {a.kind === "plan" ? (
            <PlanPreview p={a.payload} />
          ) : (
            <pre className="ltr max-h-72 overflow-auto whitespace-pre-wrap text-xs text-muted">{JSON.stringify(a.payload, null, 2)}</pre>
          )}
          {a.kind === "external_action" && <p className="mt-2 text-xs text-warning">! אישור פעולה חיצונית רק רושם את ההחלטה. ביצוע דורש מחבר (connector) פעיל ונבדק — אין ביצוע אוטומטי.</p>}
        </div>
      )}

      {a.comment && !pending && <p className="mt-2 text-sm text-muted">הערת המאשר: {a.comment}</p>}

      {pending && (
        <div className="mt-3 space-y-2">
          <Textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder={a.kind === "plan" ? "הערה (בדחייה עם הערה — NEXUS יבנה תוכנית מתוקנת)" : "הערה (לא חובה)"} />
          <div className="flex items-center gap-2">
            <Button variant="primary" busy={busy} disabled={!allowed} onClick={() => decide(true)}>
              ✓ אשר
            </Button>
            <Button variant="danger" busy={busy} disabled={!allowed} onClick={() => decide(false)}>
              ✕ דחה
            </Button>
            {!allowed && <span className="text-xs text-warning">! נדרש תפקיד {he(ROLE_HE, a.min_role)} ומעלה</span>}
          </div>
          <ErrorBox error={error} />
        </div>
      )}
    </article>
  );
}
