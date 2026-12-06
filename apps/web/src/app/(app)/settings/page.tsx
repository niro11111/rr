"use client";

import { useState } from "react";
import { AccountDangerZone } from "@/components/account-danger";
import { SecurityCard } from "@/components/security-card";
import { useCan, useSession } from "@/components/shell";
import { Button, Card, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, Table, useConfirm } from "@/components/ui";
import { api, patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { he, ROLE_HE } from "@/lib/i18n";

export default function SettingsPage() {
  const { me, reload: reloadSession } = useSession();
  const { data, error, loading, setData, reload } = useApi<any>("/settings");
  const isAdmin = useCan("admin");
  const isOwner = useCan("owner");
  const [localF, setF] = useState<any>(null);
  const [member, setMember] = useState({ email: "", role: "operator" });
  const [ok, setOk] = useState("");
  const act = useAction();
  const [confirmDialog, ask] = useConfirm();

  const f =
    localF ??
    (data
      ? {
          name: data.workspace.name,
          monthly_budget_usd: data.workspace.monthly_budget_usd,
          retention_days: data.workspace.retention_days,
          default_mission_budget_usd: data.workspace.settings?.default_mission_budget_usd ?? 2,
          auto_approve_internal_plans: !!data.workspace.settings?.auto_approve_internal_plans,
          require_mfa: !!data.workspace.settings?.require_mfa,
        }
      : null);

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErrorBox error={error} />;

  const save = async () => {
    const body: any = { name: f.name, default_mission_budget_usd: Number(f.default_mission_budget_usd), auto_approve_internal_plans: f.auto_approve_internal_plans };
    if (isOwner) {
      body.monthly_budget_usd = Number(f.monthly_budget_usd);
      body.retention_days = Number(f.retention_days);
      body.require_mfa = f.require_mfa;
    }
    const r = await act.run(() => patch("/settings", body));
    if (r) {
      setData(r);
      setOk("ההגדרות נשמרו");
      reloadSession();
    }
  };

  return (
    <div className="space-y-6">
      {confirmDialog}
      <PageHeader title="הגדרות" subtitle="סביבת עבודה, תקציב, מדיניות אישורים וחברי צוות." />
      {ok && <Notice tone="success">✓ {ok}</Notice>}
      <ErrorBox error={act.error} />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="סביבת עבודה ותקציב">
          {f && (
            <div className="space-y-4">
              <Field label="שם">
                <Input disabled={!isAdmin} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 gap-4">
                <Field label="תקרת תקציב חודשית (USD)" hint="בעלים בלבד · עצירה קשיחה בהגעה לתקרה">
                  <Input disabled={!isOwner} type="number" min={0} className="ltr" value={f.monthly_budget_usd} onChange={(e) => setF({ ...f, monthly_budget_usd: e.target.value })} />
                </Field>
                <Field label="תקציב ברירת מחדל למשימה (USD)">
                  <Input disabled={!isAdmin} type="number" min={0.01} step="any" className="ltr" value={f.default_mission_budget_usd} onChange={(e) => setF({ ...f, default_mission_budget_usd: e.target.value })} />
                </Field>
                <Field label="שמירת נתונים (ימים)" hint="בעלים בלבד">
                  <Input disabled={!isOwner} type="number" min={7} className="ltr" value={f.retention_days} onChange={(e) => setF({ ...f, retention_days: e.target.value })} />
                </Field>
              </div>
              <label className="flex items-start gap-3 rounded-lg border border-border p-3 text-sm">
                <input type="checkbox" disabled={!isAdmin} checked={f.auto_approve_internal_plans} onChange={(e) => setF({ ...f, auto_approve_internal_plans: e.target.checked })} className="mt-1 accent-[var(--color-primary)]" />
                <span>
                  <span className="font-medium">אישור אוטומטי לתוכניות פנימיות בסיכון נמוך</span>
                  <span className="block text-xs text-muted">תוכניות בסיכון גבוה, פעולות חיצוניות, שחרורים והוצאות תמיד דורשים אישור אנושי — ללא קשר להגדרה זו.</span>
                </span>
              </label>
              <label className="flex items-start gap-3 rounded-lg border border-border p-3 text-sm">
                <input type="checkbox" disabled={!isOwner} checked={f.require_mfa} onChange={(e) => setF({ ...f, require_mfa: e.target.checked })} className="mt-1 accent-[var(--color-primary)]" />
                <span>
                  <span className="font-medium">חובת אימות דו-שלבי לכל חברי הצוות</span>
                  <span className="block text-xs text-muted">בעלים בלבד. מי שעוד לא הפעיל יתבקש להפעיל לפני שימוש במערכת. כדי להפעיל, הפעל קודם אימות דו-שלבי לחשבון שלך.</span>
                </span>
              </label>
              {isAdmin && (
                <Button variant="primary" onClick={save} busy={act.busy}>
                  שמור
                </Button>
              )}
            </div>
          )}
        </Card>

        <Card title="חברי צוות והרשאות">
          <Table head={["שם", "אימייל", "תפקיד", ""]}>
            {data.members.map((m: any) => {
              const self = m.id === me.user.id;
              const editable = isAdmin && !self && (m.role !== "owner" || isOwner) && (m.role !== "admin" || isOwner);
              return (
                <tr key={m.id}>
                  <td className="px-3 py-2">{m.name || "—"}</td>
                  <td className="px-3 py-2 text-xs ltr text-start">{m.email}</td>
                  <td className="px-3 py-2">
                    {editable && m.role !== "owner" ? (
                      <Select
                        aria-label={`תפקיד של ${m.email}`}
                        value={m.role}
                        className="w-32"
                        onChange={async (e) => {
                          const role = e.target.value;
                          if (role === "owner" && !(await ask({ title: "להעביר את הבעלות?", body: `${m.email} יהפוך לבעלים של סביבת העבודה, ואתה תהפוך למנהל. רק הבעלים החדש יוכל להחזיר את הבעלות.`, confirmLabel: "העבר בעלות" }))) return;
                          if (await act.run(() => patch(`/settings/members/${m.id}`, { role }))) {
                            setOk(role === "owner" ? "הבעלות הועברה" : "התפקיד עודכן");
                            reload();
                            reloadSession();
                          }
                        }}
                      >
                        {isOwner && <option value="owner">בעלים</option>}
                        <option value="admin">מנהל</option>
                        <option value="operator">מפעיל</option>
                        <option value="viewer">צופה</option>
                      </Select>
                    ) : (
                      he(ROLE_HE, m.role)
                    )}
                  </td>
                  <td className="px-3 py-2 text-end">
                    {editable && m.role !== "owner" && (
                      <button
                        className="text-xs text-danger hover:underline"
                        onClick={async () => {
                          if (!(await ask({ title: "להסיר את חבר הצוות?", body: `${m.email} יאבד גישה לסביבת העבודה מיד. אפשר להוסיף אותו שוב בהמשך.`, confirmLabel: "הסר" }))) return;
                          if ((await act.run(() => api(`/settings/members/${m.id}`, { method: "DELETE" }))) !== undefined) {
                            setOk(`${m.email} הוסר`);
                            reload();
                          }
                        }}
                      >
                        הסר
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </Table>
          {isAdmin && (
            <form
              className="mt-4 flex flex-wrap gap-2 border-t border-border pt-4"
              onSubmit={async (e) => {
                e.preventDefault();
                const r = await act.run(() => post("/settings/members", member));
                if (r) {
                  setOk(`${member.email} נוסף לסביבה`);
                  setMember({ email: "", role: "operator" });
                  reload();
                }
              }}
            >
              <Input type="email" required placeholder="email@example.com" value={member.email} onChange={(e) => setMember({ ...member, email: e.target.value })} className="ltr w-64" />
              <Select value={member.role} onChange={(e) => setMember({ ...member, role: e.target.value })} className="w-36">
                <option value="admin">מנהל</option>
                <option value="operator">מפעיל</option>
                <option value="viewer">צופה</option>
              </Select>
              <Button type="submit" busy={act.busy}>
                הוסף חבר
              </Button>
              <p className="w-full text-xs text-muted">המשתמש צריך להירשם קודם. בעלים: הכל · מנהל: אישורים חיצוניים, סוכנים, אינטגרציות · מפעיל: משימות ותוכניות · צופה: קריאה בלבד.</p>
            </form>
          )}
        </Card>

        <SecurityCard />

        <AccountDangerZone isOwner={isOwner} mfa={!!me.user.mfa} />

        <Card title="מדיניות אוטונומיה">
          <ul className="space-y-2 text-sm">
            {Object.entries(data.policies).map(([k, v]: any) => (
              <li key={k}>
                <span className="font-semibold">{v.name}</span> — <span className="text-muted">{v.actions}</span> <span className="text-xs text-muted/80">({v.limit})</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="מנוע AI">
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-muted">ספק</dt>
              <dd>{data.ai.live ? "Anthropic" : "מצב הדגמה (offline)"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted">מודל לניתוח מורכב</dt>
              <dd className="font-mono text-xs ltr">{data.ai.model_high}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted">מודל חסכוני</dt>
              <dd className="font-mono text-xs ltr">{data.ai.model_low}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted">חיפוש רשת</dt>
              <dd>{data.ai.web_search ? "פעיל" : "כבוי"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted">סוכנים פעילים</dt>
              <dd className="tabular-nums">{data.agents_enabled}</dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  );
}
