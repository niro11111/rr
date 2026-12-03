"use client";

import { useState } from "react";
import { Badge, Button, Card, ErrorBox, Field, Input, Notice, Select } from "@/components/ui";
import { api, patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ago, ENGINE_HE } from "@/lib/i18n";

/** Inbound webhooks: let external services (n8n, Make, Zapier, forms, monitors) push work into NEXUS. */
export function InboundHooks() {
  const { data, error, reload } = useApi<any>("/hooks");
  const act = useAction();
  const [form, setForm] = useState({ name: "", action: "mission", engine: "core" });
  const [secret, setSecret] = useState<{ id: string; token: string; path: string } | null>(null);
  const origin = typeof window !== "undefined" ? window.location.origin : "";

  const create = async () => {
    const r = await act.run(() => post("/hooks", form));
    if (r) {
      setSecret({ id: r.id, token: r.token, path: r.path });
      setForm({ ...form, name: "" });
      reload();
    }
  };
  const rotate = async (id: string) => {
    const r = await act.run(() => post(`/hooks/${id}/rotate`));
    if (r) setSecret({ id: r.id, token: r.token, path: r.path });
  };
  const toggle = async (h: any) => {
    if (await act.run(() => patch(`/hooks/${h.id}`, { enabled: !h.enabled }))) reload();
  };
  const remove = async (id: string) => {
    if ((await act.run(() => api(`/hooks/${id}`, { method: "DELETE" }))) !== undefined) reload();
  };

  return (
    <Card title="חיבורים נכנסים (Inbound Webhooks)">
      <div className="space-y-4 text-sm">
        <p className="text-muted">
          כתובת שאליה שירות חיצוני (n8n, Make, Zapier, טופס באתר, מערכת ניטור) שולח JSON — והמערכת פועלת: יוצרת משימה (התוכנית תמיד ממתינה לאישורך), שומרת טיוטת ידע, או מקפיצה התראה.
        </p>
        <ErrorBox error={error || act.error} />
        {secret && (
          <Notice tone="warning">
            <div className="mb-1 font-semibold">הטוקן מוצג פעם אחת בלבד — העתק אותו עכשיו.</div>
            <pre className="ltr overflow-x-auto whitespace-pre-wrap rounded-lg bg-bg p-2 text-start font-mono text-xs">{`curl -X POST ${origin}${secret.path} \\
  -H "Content-Type: application/json" \\
  -H "X-Nexus-Token: ${secret.token}" \\
  -d '{"title":"בקשה חדשה","text":"...","idempotency_key":"unique-id-123"}'`}</pre>
            <Button size="sm" className="mt-2" onClick={() => setSecret(null)}>
              העתקתי, הסתר
            </Button>
          </Notice>
        )}
        <div className="grid gap-3 md:grid-cols-[1fr_14rem_12rem_auto] md:items-end">
          <Field label="שם">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="למשל: טופס לידים באתר" />
          </Field>
          <Field label="מה לעשות עם מה שמגיע">
            <Select value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })}>
              {Object.entries(data?.actions ?? { mission: "יצירת משימה", knowledge: "טיוטת ידע", notify: "התראה" }).map(([k, v]: any) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="מנוע">
            <Select value={form.engine} onChange={(e) => setForm({ ...form, engine: e.target.value })}>
              {Object.entries(ENGINE_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Button variant="primary" onClick={create} busy={act.busy} disabled={form.name.trim().length < 2}>
            צור כתובת
          </Button>
        </div>
        <div className="space-y-2">
          {(data?.items ?? []).map((h: any) => (
            <div key={h.id} className="rounded-xl border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{h.name}</span>
                  <Badge tone={h.enabled ? "success" : "neutral"}>{h.enabled ? "פעיל" : "מושבת"}</Badge>
                  <Badge tone="secondary">{h.action_label}</Badge>
                  <span className="text-xs text-muted">
                    {h.uses} קריאות · אחרונה {h.last_used_at ? ago(h.last_used_at) : "—"} · עד {h.daily_limit} ביום
                  </span>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => toggle(h)}>
                    {h.enabled ? "השבת" : "הפעל"}
                  </Button>
                  <Button size="sm" onClick={() => rotate(h.id)}>
                    החלף טוקן
                  </Button>
                  <Button size="sm" variant="danger" onClick={() => remove(h.id)}>
                    מחק
                  </Button>
                </div>
              </div>
              <code className="ltr mt-1 block text-start font-mono text-xs text-muted">POST {h.path}</code>
              {h.recent?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1 text-xs">
                  {h.recent.slice(0, 8).map((r: any, n: number) => (
                    <Badge key={n} tone={r.result === "accepted" ? "success" : "warning"}>
                      {ago(r.at)} · {r.result === "accepted" ? "התקבל" : "נחסם (מכסה)"}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </Card>
  );
}
