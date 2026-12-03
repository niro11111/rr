"use client";

import Link from "next/link";
import { useState } from "react";
import { InboundHooks } from "@/components/inbound-hooks";
import { useCan, useSession } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Field, Input, Loading, Modal, Notice, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { when } from "@/lib/i18n";

const CAT_HE: Record<string, string> = {
  ai_models: "בינה מלאכותית",
  repositories: "קוד ומאגרים",
  automation: "אוטומציה",
  communication: "תקשורת",
  marketing: "שיווק",
  business: "עסקים וכספים",
  cyber: "אבטחה",
};
const SEV_HE: Record<string, string> = { info: "הכל (כולל מידע)", warning: "אזהרות ומעלה", danger: "רק תקלות קריטיות" };

export default function IntegrationsPage() {
  const { me } = useSession();
  const { data, error, loading, reload } = useApi<any>("/integrations");
  const canAdmin = useCan("admin");
  const act = useAction();
  const [open, setOpen] = useState<any | null>(null);

  const groups: Record<string, any[]> = {};
  for (const i of data?.items ?? []) (groups[i.category] ??= []).push(i);
  const channels = (data?.items ?? []).filter((i: any) => i.config?.notify && i.status === "connected");

  return (
    <div className="space-y-6">
      <PageHeader
        title="אינטגרציות"
        subtitle="אין חיבורים מזויפים: מחבר מסומן כמחובר רק אחרי בדיקה אמיתית. מפתחות נשמרים כמשתני סביבה בשרת ולעולם לא מוצגים בממשק. בדיקת תקינות רצה אוטומטית כל 6 שעות."
      />
      {me.ai.live ? (
        <Notice tone="success">
          ✓ Anthropic מחובר. מודל חזק: <span className="ltr font-mono">{me.ai.model_high}</span> · מודל חסכוני: <span className="ltr font-mono">{me.ai.model_low}</span> · חיפוש רשת: {me.ai.web_search ? "פעיל" : "כבוי"}
        </Notice>
      ) : (
        <Notice tone="warning">
          ! מנוע ה-AI במצב הדגמה. כדי להפעיל מחקר אמיתי: הגדר בשרת ה-API את המשתנה <span className="ltr font-mono">ANTHROPIC_API_KEY</span> והפעל מחדש. ראה docs/runbooks/integrations.md.
        </Notice>
      )}
      <Notice tone={channels.length ? "primary" : "warning"}>
        {channels.length
          ? `ערוצי התראה פעילים: ${channels.map((c: any) => c.adapter?.title ?? c.provider).join(", ")}. התראות נשלחות אליהם אוטומטית, והסיכום השבועי תמיד.`
          : "אין עדיין ערוץ התראות חיצוני. חבר Telegram / Slack / Email והפעל בו 'שלח התראות' כדי לקבל עדכונים גם מחוץ למערכת."}
      </Notice>
      <ErrorBox error={error || act.error} />
      {loading && !data ? (
        <Loading />
      ) : (
        Object.entries(groups).map(([cat, items]) => (
          <Card key={cat} title={CAT_HE[cat] ?? cat}>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {items.map((i) => (
                <div key={i.id} className="flex flex-col rounded-xl border border-border p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">{i.adapter?.title ?? i.provider.replaceAll("_", " ")}</span>
                    <StatusBadge status={i.status} />
                  </div>
                  {i.adapter?.description && <p className="mt-1 text-xs text-muted">{i.adapter.description}</p>}
                  <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
                    {i.adapter ? (
                      <Badge tone={i.has_credential ? "success" : "warning"}>
                        <span className="ltr font-mono">{i.adapter.secret_env}</span> {i.has_credential ? "מוגדר" : "חסר"}
                      </Badge>
                    ) : (
                      <Badge>{i.auth_type}</Badge>
                    )}
                    {i.config?.notify && <Badge tone="primary">ערוץ התראות</Badge>}
                    {Object.values(i.adapter?.actions ?? {}).map((a: any) => (
                      <Badge key={a} tone="secondary">
                        {a}
                      </Badge>
                    ))}
                  </div>
                  <div className="mt-2 text-xs text-muted">בדיקה אחרונה {when(i.last_test)}</div>
                  {i.last_error && <p className="mt-1 text-xs text-warning">{i.last_error}</p>}
                  <div className="mt-auto flex flex-wrap gap-2 pt-3">
                    {canAdmin && (
                      <Button
                        size="sm"
                        busy={act.busy}
                        onClick={async () => {
                          await act.run(() => post(`/integrations/${i.id}/test`));
                          reload();
                        }}
                      >
                        {i.adapter?.test_sends_message ? "בדוק (שולח הודעה)" : "בדוק חיבור"}
                      </Button>
                    )}
                    {i.adapter && (
                      <Button size="sm" variant="primary" onClick={() => setOpen(i)}>
                        הגדרות ופעולות
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        ))
      )}
      {canAdmin && <InboundHooks />}
      {open && (
        <ConnectorPanel
          key={open.id}
          i={open}
          onClose={() => setOpen(null)}
          onChanged={(fresh) => {
            reload();
            if (fresh) setOpen(fresh);
          }}
        />
      )}
    </div>
  );
}

function ConnectorPanel({ i, onClose, onChanged }: { i: any; onClose: () => void; onChanged: (fresh?: any) => void }) {
  const canAdmin = useCan("admin");
  const canOp = useCan("operator");
  const act = useAction();
  const a = i.adapter;
  const [cfg, setCfg] = useState<Record<string, any>>({ notify: false, min_severity: "warning", ...i.config });
  const actions = Object.entries(a.actions ?? {}) as [string, string][];
  const [action, setAction] = useState(actions[0]?.[0] ?? "");
  const [form, setForm] = useState({ title: "", text: "", subject: "", to: "", repo: "" });
  const [msg, setMsg] = useState<string | null>(null);

  const save = async () => {
    const r = await act.run(() => patch(`/integrations/${i.id}/config`, { values: cfg }));
    if (r) {
      setMsg("ההגדרות נשמרו. הרץ 'בדוק חיבור' כדי לוודא שהכל עובד.");
      onChanged(r);
    }
  };
  const testNotify = async () => {
    if (await act.run(() => post(`/integrations/${i.id}/test-notification`))) setMsg("הודעת בדיקה נשלחה לתור המשלוח. בדוק שהגיעה.");
  };
  const disconnect = async () => {
    if (await act.run(() => post(`/integrations/${i.id}/disconnect`))) {
      onChanged();
      onClose();
    }
  };
  const compose = async () => {
    const params: Record<string, string> = { text: form.text, title: form.title };
    if (action === "send_email") Object.assign(params, { subject: form.subject || form.title, to: form.to });
    if (action === "create_issue" && form.repo) params.repo = form.repo;
    const r = await act.run(() => post(`/integrations/${i.id}/actions`, { action, title: form.title, params }));
    if (r) {
      setForm({ title: "", text: "", subject: "", to: "", repo: "" });
      setMsg("הפעולה נוצרה וממתינה לאישור אנושי. היא תבוצע רק אחרי אישור במרכז האישורים.");
    }
  };

  return (
    <Modal open onClose={onClose} title={a.title} wide>
      <div className="space-y-5">
        <ErrorBox error={act.error} />
        {msg && (
          <Notice tone="success">
            ✓ {msg} {msg.includes("אישור") && <Link href="/approvals" className="text-primary underline">למרכז האישורים</Link>}
          </Notice>
        )}
        <section className="space-y-2 text-sm">
          <h3 className="font-semibold">1. מפתח גישה</h3>
          <p className="text-muted">
            הגדר בשרת ה-API ובשרת ה-worker את משתנה הסביבה <span className="ltr font-mono">{a.secret_env}</span> (בקובץ <span className="ltr font-mono">.env</span>) והפעל מחדש. מצב נוכחי:{" "}
            <b className={i.has_credential ? "text-success" : "text-warning"}>{i.has_credential ? "מוגדר" : "חסר"}</b>.
          </p>
          {a.test_sends_message && <p className="text-warning">! במחבר הזה אין דרך לבדוק בלי לשלוח — לחיצה על ״בדוק״ שולחת הודעת בדיקה, ולכן הבדיקה האוטומטית מדלגת עליו.</p>}
        </section>

        {(a.config_fields?.length > 0 || a.can_notify) && (
          <section className="space-y-3">
            <h3 className="text-sm font-semibold">2. הגדרות</h3>
            <div className="grid gap-3 md:grid-cols-2">
              {a.config_fields.map((f: any) => (
                <Field key={f.key} label={f.label + (f.required ? " *" : "")}>
                  <Input className="ltr" dir="ltr" value={cfg[f.key] ?? ""} placeholder={f.placeholder} disabled={!canAdmin} onChange={(e) => setCfg({ ...cfg, [f.key]: e.target.value })} />
                </Field>
              ))}
            </div>
            {a.can_notify && (
              <div className="flex flex-wrap items-end gap-4 rounded-xl border border-border p-3">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={!!cfg.notify} disabled={!canAdmin} onChange={(e) => setCfg({ ...cfg, notify: e.target.checked })} />
                  שלח התראות של המערכת לערוץ הזה
                </label>
                <Field label="אילו התראות">
                  <Select value={cfg.min_severity ?? "warning"} disabled={!canAdmin || !cfg.notify} onChange={(e) => setCfg({ ...cfg, min_severity: e.target.value })}>
                    {Object.entries(SEV_HE).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
            )}
            {canAdmin && (
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" onClick={save} busy={act.busy}>
                  שמור הגדרות
                </Button>
                {a.can_notify && i.status === "connected" && (
                  <Button onClick={testNotify} busy={act.busy}>
                    שלח התראת בדיקה
                  </Button>
                )}
                {i.status === "connected" && (
                  <Button variant="danger" onClick={disconnect} busy={act.busy}>
                    נתק
                  </Button>
                )}
              </div>
            )}
          </section>
        )}

        {actions.length > 0 && (
          <section className="space-y-3">
            <h3 className="text-sm font-semibold">3. פעולה יוצאת (דורשת אישור)</h3>
            {i.status !== "connected" ? (
              <p className="text-sm text-muted">כדי ליצור פעולה, המחבר צריך להיות מחובר (בדיקה מוצלחת).</p>
            ) : (
              <>
                <div className="grid gap-3 md:grid-cols-2">
                  <Field label="פעולה">
                    <Select value={action} onChange={(e) => setAction(e.target.value)}>
                      {actions.map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="כותרת">
                    <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
                  </Field>
                  {action === "send_email" && (
                    <>
                      <Field label="נמען (ריק = ברירת מחדל)">
                        <Input className="ltr" dir="ltr" value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} />
                      </Field>
                      <Field label="נושא">
                        <Input value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
                      </Field>
                    </>
                  )}
                  {action === "create_issue" && (
                    <Field label="ריפו (ריק = ברירת מחדל)">
                      <Input className="ltr" dir="ltr" value={form.repo} placeholder="owner/repo" onChange={(e) => setForm({ ...form, repo: e.target.value })} />
                    </Field>
                  )}
                </div>
                <Field label="תוכן">
                  <Textarea rows={4} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} />
                </Field>
                <Button variant="primary" onClick={compose} busy={act.busy} disabled={!canOp || form.title.trim().length < 3}>
                  צור טיוטה לאישור
                </Button>
              </>
            )}
          </section>
        )}
      </div>
    </Modal>
  );
}
