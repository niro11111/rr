"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApprovalCard } from "@/components/approval-card";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, LinkButton, Loading, Notice, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ago, usd } from "@/lib/i18n";

const QUICK: Record<string, { label: string; placeholder: string }> = {
  intelligence: { label: "שאלת מחקר", placeholder: "לדוגמה: מה מצב שוק סוכני ה-AI לשירות לקוחות בישראל, מי השחקנים ומה המחירים?" },
  business: { label: "משימה עסקית", placeholder: "לדוגמה: בנה תוכנית תמחור לשירות ייעוץ חודשי עם שלוש חבילות." },
  software: { label: "דרישת מוצר / פיצ׳ר", placeholder: "לדוגמה: נתח את הדרישה למערכת זימון תורים, כתוב PRD ותוכנית MVP." },
  cyber: { label: "משימת הגנה (נכסים מורשים בלבד)", placeholder: "לדוגמה: בנה checklist הקשחה לאפליקציית ווב עם Postgres ו-Next.js." },
  core: { label: "פקודה", placeholder: "לדוגמה: תן לי סיכום שבועי של כל המשימות." },
  simulation: { label: "שאלת סימולציה", placeholder: "לדוגמה: מה יקרה לתזרים אם ה-CAC יעלה ב-30%?" },
  opportunity: { label: "תחום", placeholder: "לדוגמה: שירותים לעסקים קטנים בתחום הבנייה." },
};

export function EngineView({ engineKey }: { engineKey: string }) {
  const router = useRouter();
  const { data } = useApi<any>("/engines");
  const missions = useApi<any>(`/missions?engine=${engineKey}&limit=10`, { poll: 10000 });
  const can = useCan("operator");
  const [text, setText] = useState("");
  const act = useAction();
  const e = data?.items.find((x: any) => x.key === engineKey);

  const start = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const m = await act.run(() => post("/missions", { title: text.trim().slice(0, 120), objective: text.trim(), engine: engineKey }));
    if (m) router.push(`/missions/${m.id}`);
  };

  if (!data) return <Loading />;
  if (!e) return <Empty>מנוע לא נמצא</Empty>;

  return (
    <div className="space-y-6">
      <PageHeader
        title={e.he}
        subtitle={e.desc}
        actions={
          engineKey === "simulation" ? (
            <LinkButton href="/simulations" variant="primary">
              למעבדת הסימולציות
            </LinkButton>
          ) : engineKey === "opportunity" ? (
            <LinkButton href="/opportunities" variant="primary">
              לרדאר ההזדמנויות
            </LinkButton>
          ) : null
        }
      />
      {engineKey === "cyber" && <Notice tone="warning">! מנוע ההגנה פועל רק על נכסים שבבעלותך ובהרשאה מפורשת. אין סריקות, ניצול חולשות או פעולות התקפיות על צד שלישי.</Notice>}

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {can && (
            <Card title="משימה חדשה במנוע">
              <form onSubmit={start} className="space-y-3">
                <Field label={QUICK[engineKey]?.label ?? "משימה"}>
                  <Textarea required minLength={5} rows={3} value={text} onChange={(x) => setText(x.target.value)} placeholder={QUICK[engineKey]?.placeholder} />
                </Field>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="min-w-0 flex-1 text-xs text-muted">NEXUS יבנה תוכנית ויבקש אישור לפני ביצוע. לאפשרויות מלאות (תקציב, מגבלות) — <Link href="/missions/new" className="text-primary hover:underline">טופס מלא</Link>.</span>
                  <Button variant="primary" type="submit" busy={act.busy}>
                    התחל
                  </Button>
                </div>
                <ErrorBox error={act.error} />
              </form>
            </Card>
          )}

          {engineKey === "software" && <ReleaseGate />}
          {engineKey === "cyber" && <RiskCalculator />}

          <Card title={`משימות אחרונות במנוע (${e.missions})`}>
            {!missions.data?.items.length ? (
              <Empty>אין משימות במנוע זה עדיין.</Empty>
            ) : (
              <ul className="divide-y divide-border/60">
                {missions.data.items.map((m: any) => (
                  <li key={m.id}>
                    <Link href={`/missions/${m.id}`} className="flex items-center justify-between gap-3 py-2.5 hover:text-primary">
                      <span className="min-w-0 truncate text-sm">
                        <span className="text-muted">#{m.number}</span> {m.title}
                      </span>
                      <span className="flex shrink-0 items-center gap-2 text-xs text-muted">
                        {usd(m.spent_usd)} · {ago(m.updated_at)} <StatusBadge status={m.status} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <Card title={`צוות הסוכנים (${e.roles.length})`}>
          <ul className="space-y-3">
            {e.roles.map((r: any) => (
              <li key={r.key} className="text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{r.name}</span>
                  <Badge tone={r.model_tier === "high" ? "secondary" : "neutral"}>{r.model_tier === "high" ? "חזק" : "חסכוני"}</Badge>
                </div>
                <div className="text-xs text-muted">{r.mission}</div>
                {r.tool_scope?.length > 0 && <div className="mt-1 text-[11px] text-muted">כלים: {r.tool_scope.join(", ")}</div>}
              </li>
            ))}
          </ul>
          <Link href="/agents" className="mt-4 inline-block text-xs text-primary hover:underline">
            ניהול סוכנים
          </Link>
        </Card>
      </div>
    </div>
  );
}

function ReleaseGate() {
  const can = useCan("operator");
  const [f, setF] = useState({ version: "", environment: "staging", notes: "", rollback_plan: "" });
  const [created, setCreated] = useState<any>(null);
  const act = useAction();
  return (
    <Card title="שער שחרור גרסה (Release Gate)">
      <p className="mb-4 text-sm text-muted">אין deployment בלי אישור. שחרור ל-staging מאושר ע״י מפעיל; שחרור לייצור דורש מנהל ומעלה ותוכנית rollback. אישור לא מבצע פריסה בעצמו — הוא נרשם ומשמש כשער ל-CI/CD.</p>
      {created ? (
        <div className="space-y-3">
          <ApprovalCard a={created} onDone={() => setCreated(null)} />
          <Button size="sm" variant="ghost" onClick={() => setCreated(null)}>
            בקשה חדשה
          </Button>
        </div>
      ) : (
        <form
          className="grid gap-3 md:grid-cols-2"
          onSubmit={async (e) => {
            e.preventDefault();
            const r = await act.run(() => post("/software/releases", f));
            if (r) setCreated(r);
          }}
        >
          <Field label="גרסה">
            <Input required value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })} placeholder="1.4.0" className="ltr" />
          </Field>
          <Field label="סביבה">
            <Select value={f.environment} onChange={(e) => setF({ ...f, environment: e.target.value })}>
              <option value="staging">Staging</option>
              <option value="production">Production (ייצור)</option>
            </Select>
          </Field>
          <div className="md:col-span-2">
            <Field label="תוכנית Rollback *">
              <Textarea required minLength={5} rows={2} value={f.rollback_plan} onChange={(e) => setF({ ...f, rollback_plan: e.target.value })} placeholder="איך חוזרים לגרסה הקודמת תוך דקות" />
            </Field>
          </div>
          <div className="md:col-span-2">
            <Field label="Release notes">
              <Textarea rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
            </Field>
          </div>
          <div className="md:col-span-2">
            <ErrorBox error={act.error} />
            <Button variant="primary" type="submit" busy={act.busy} disabled={!can} className="mt-2">
              בקש אישור שחרור
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}

const RISK_FIELDS: [string, string][] = [
  ["impact", "השפעה"],
  ["likelihood", "סבירות"],
  ["exposure", "חשיפה"],
  ["asset_criticality", "קריטיות הנכס"],
  ["confidence", "ודאות בממצא"],
  ["mitigations", "בקרות מפחיתות (0–5)"],
];

function RiskCalculator() {
  const [f, setF] = useState<Record<string, any>>({ title: "", impact: 3, likelihood: 3, exposure: 3, asset_criticality: 3, confidence: 3, mitigations: 0 });
  const [res, setRes] = useState<any>(null);
  const act = useAction();
  const tone = res?.severity === "critical" || res?.severity === "high" ? "danger" : res?.severity === "medium" ? "warning" : "success";
  const SEV: Record<string, string> = { critical: "קריטי", high: "גבוה", medium: "בינוני", low: "נמוך" };
  return (
    <Card title="מחשבון תיעדוף סיכון">
      <p className="mb-4 text-sm text-muted">ציון סיכון לפי השפעה, סבירות, חשיפה, קריטיות נכס, ודאות ובקרות — ולא לפי דירוג סורק יחיד.</p>
      <form
        className="space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          const r = await act.run(() => post("/cyber/risk-score", f));
          if (r) setRes(r);
        }}
      >
        <Field label="ממצא">
          <Input required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="לדוגמה: TLS ישן בשרת ה-API הפנימי" />
        </Field>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
          {RISK_FIELDS.map(([k, label]) => (
            <label key={k} className="text-xs text-muted">
              <div className="flex justify-between">
                <span>{label}</span>
                <span className="tabular-nums text-text">{f[k]}</span>
              </div>
              <input type="range" min={k === "mitigations" ? 0 : 1} max={5} value={f[k]} onChange={(e) => setF({ ...f, [k]: Number(e.target.value) })} className="w-full accent-[var(--color-primary)]" />
            </label>
          ))}
        </div>
        <Button type="submit" busy={act.busy}>
          חשב
        </Button>
        <ErrorBox error={act.error} />
      </form>
      {res && (
        <div className="mt-4 flex items-center gap-4 rounded-lg border border-border p-4">
          <div className="text-3xl font-black tabular-nums">{res.score}</div>
          <div>
            <Badge tone={tone} icon>
              {SEV[res.severity]}
            </Badge>
            <div className="mt-1 text-xs text-muted">{res.note}</div>
          </div>
        </div>
      )}
    </Card>
  );
}
