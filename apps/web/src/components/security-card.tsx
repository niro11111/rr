"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, Field, Input, Notice } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";

/** Two-factor authentication (TOTP) for the signed-in user. */
export function SecurityCard({ onChange }: { onChange?: () => void }) {
  const { data, reload } = useApi<any>("/auth/mfa");
  const act = useAction();
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [qr, setQr] = useState<string>("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);

  useEffect(() => {
    if (setup) QRCode.toDataURL(setup.otpauth_uri, { margin: 1, width: 180 }).then(setQr).catch(() => setQr(""));
  }, [setup]);

  const start = async () => {
    const r = await act.run(() => post("/auth/mfa/setup"));
    if (r) setSetup(r);
  };
  const enable = async () => {
    const r = await act.run(() => post("/auth/mfa/enable", { code }));
    if (r) {
      setCodes(r.recovery_codes);
      setSetup(null);
      setCode("");
      reload();
    }
  };
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [pwOk, setPwOk] = useState(false);
  const changePw = async () => {
    if (await act.run(() => post("/auth/password/change", pw))) {
      setPw({ current_password: "", new_password: "" });
      setPwOk(true);
    }
  };
  const disable = async () => {
    if (await act.run(() => post("/auth/mfa/disable", { password, code }))) {
      setPassword("");
      setCode("");
      reload();
    }
  };

  return (
    <Card title="אבטחת החשבון — אימות דו-שלבי">
      <div className="space-y-3 text-sm">
        <div className="flex items-center gap-2">
          מצב: {data?.enabled ? <Badge tone="success">פעיל</Badge> : <Badge tone="warning">כבוי</Badge>}
          {data?.enabled && <span className="text-xs text-muted">{data.recovery_left} קודי שחזור נותרו</span>}
        </div>
        <ErrorBox error={act.error} />
        {codes && (
          <Notice tone="warning">
            <div className="mb-2 font-semibold">שמור את קודי השחזור במקום בטוח. הם מוצגים פעם אחת בלבד, וכל קוד עובד פעם אחת.</div>
            <div className="ltr grid grid-cols-2 gap-1 font-mono">
              {codes.map((c) => (
                <span key={c}>{c}</span>
              ))}
            </div>
            {onChange && (
              <Button size="sm" className="mt-2" onClick={onChange}>
                שמרתי — המשך
              </Button>
            )}
          </Notice>
        )}
        {!data?.enabled && !setup && (
          <>
            <p className="text-muted">מומלץ מאוד: אחרי הסיסמה תתבקש גם לקוד מאפליקציית אימות (Google Authenticator, 1Password, Authy…).</p>
            <Button variant="primary" onClick={start} busy={act.busy}>
              הפעל אימות דו-שלבי
            </Button>
          </>
        )}
        {setup && (
          <div className="space-y-3">
            <p className="text-muted">1. סרוק את הקוד באפליקציית האימות, או הזן ידנית את המפתח.</p>
            <div className="flex flex-wrap items-center gap-4">
              {/* eslint-disable-next-line @next/next/no-img-element -- local data: URL, nothing to optimize */}
              {qr && <img src={qr} alt="QR לאפליקציית אימות" width={180} height={180} className="rounded-lg bg-white p-1" />}
              <code className="ltr break-all rounded-lg bg-surface2 px-2 py-1 font-mono text-xs">{setup.secret}</code>
            </div>
            <p className="text-muted">2. הזן את הקוד שהאפליקציה מציגה.</p>
            <div className="flex items-end gap-2">
              <Field label="קוד">
                <Input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} className="ltr w-36 text-center font-mono" />
              </Field>
              <Button variant="primary" onClick={enable} busy={act.busy} disabled={code.length < 6}>
                אמת והפעל
              </Button>
            </div>
          </div>
        )}
        {data?.enabled && (
          <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
            <Field label="סיסמה">
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="ltr w-44" autoComplete="current-password" />
            </Field>
            <Field label="קוד / קוד שחזור">
              <Input value={code} onChange={(e) => setCode(e.target.value)} className="ltr w-36 text-center font-mono" />
            </Field>
            <Button variant="danger" onClick={disable} busy={act.busy} disabled={!password || code.length < 6}>
              כבה
            </Button>
          </div>
        )}
        {!onChange && (
          <div className="space-y-2 border-t border-border pt-3">
            <div className="font-semibold">החלפת סיסמה</div>
            <div className="flex flex-wrap items-end gap-2">
              <Field label="סיסמה נוכחית">
                <Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} className="ltr w-44" />
              </Field>
              <Field label="סיסמה חדשה (10+ תווים)">
                <Input type="password" autoComplete="new-password" minLength={10} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} className="ltr w-44" />
              </Field>
              <Button onClick={changePw} busy={act.busy} disabled={!pw.current_password || pw.new_password.length < 10}>
                החלף
              </Button>
            </div>
            {pwOk && <Notice tone="success">✓ הסיסמה הוחלפה</Notice>}
          </div>
        )}
      </div>
    </Card>
  );
}
