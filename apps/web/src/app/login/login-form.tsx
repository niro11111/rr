"use client";

import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { post, setWorkspaceId } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { Button, ErrorBox, Field, Input } from "@/components/ui";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [mode, setMode] = useState<"login" | "register">(params.get("signup") ? "register" : "login");
  const resetToken = params.get("reset");
  const verifyToken = params.get("verify");
  const [verifyState, setVerifyState] = useState<"" | "ok" | "bad">("");
  const verifying = useRef(false);
  const [forgot, setForgot] = useState(false);
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ email: "", password: "", name: "", workspace_name: "" });
  const [challenge, setChallenge] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const { busy, error, run } = useAction();
  useEffect(() => {
    if (!verifyToken || verifying.current) return;
    verifying.current = true;
    post("/auth/email/verify", { token: verifyToken }).then(
      () => setVerifyState("ok"),
      () => setVerifyState("bad"),
    );
  }, [verifyToken]);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await run(() =>
      mode === "login"
        ? post("/auth/login", { email: form.email, password: form.password })
        : post("/auth/register", { email: form.email, password: form.password, name: form.name, workspace_name: form.workspace_name || "Instinct" }),
    );
    if (res?.mfa_required) {
      setChallenge(res.mfa_token);
      return;
    }
    if (res) done(res);
  };

  const done = (res: any) => {
    setWorkspaceId(res.workspace_id ?? null);
    const next = params.get("next");
    router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
  };

  const verify = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await run(() => post("/auth/mfa/verify", { mfa_token: challenge, code }));
    if (res) done(res);
  };

  const sendForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await run(() => post("/auth/password/forgot", { email: form.email }))) setNotice("אם הכתובת רשומה, נשלח אליה קישור לאיפוס (תקף 30 דקות).");
  };
  const doReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await run(() => post("/auth/password/reset", { token: resetToken, password: form.password }))) {
      setNotice("הסיסמה עודכנה. התחבר עם הסיסמה החדשה.");
      setForm((f) => ({ ...f, password: "" }));
      router.replace("/login");
    }
  };

  if (verifyToken)
    return (
      <div className="space-y-4 rounded-2xl border border-border bg-surface p-6 text-center">
        <h2 className="font-semibold">אימות כתובת מייל</h2>
        {!verifyState && <p className="text-sm text-muted">מאמת…</p>}
        {verifyState === "ok" && <p className="text-sm text-success">✓ כתובת המייל אומתה. אפשר להמשיך.</p>}
        {verifyState === "bad" && <p className="text-sm text-danger">הקישור אינו תקף או שפג תוקפו. התחבר ובקש קישור חדש מהבאנר בראש המסך.</p>}
        <Button variant="primary" className="w-full" onClick={() => router.replace("/")}>
          המשך למערכת
        </Button>
      </div>
    );

  if (resetToken)
    return (
      <form onSubmit={doReset} className="space-y-4 rounded-2xl border border-border bg-surface p-6">
        <h2 className="font-semibold">בחירת סיסמה חדשה</h2>
        <Field label="סיסמה חדשה" hint="לפחות 10 תווים">
          <Input type="password" required minLength={10} value={form.password} onChange={set("password")} autoComplete="new-password" className="ltr" />
        </Field>
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" busy={busy} className="w-full">
          עדכן סיסמה
        </Button>
      </form>
    );

  if (forgot)
    return (
      <form onSubmit={sendForgot} className="space-y-4 rounded-2xl border border-border bg-surface p-6">
        <h2 className="font-semibold">שכחתי סיסמה</h2>
        <Field label="אימייל">
          <Input type="email" required value={form.email} onChange={set("email")} autoComplete="email" className="ltr text-start" />
        </Field>
        <ErrorBox error={error} />
        {notice && <p className="text-sm text-success">{notice}</p>}
        <Button variant="primary" type="submit" busy={busy} className="w-full">
          שלח קישור לאיפוס
        </Button>
        <button type="button" className="w-full text-xs text-muted hover:text-text" onClick={() => { setForgot(false); setNotice(""); }}>
          חזרה להתחברות
        </button>
      </form>
    );

  if (challenge)
    return (
      <form onSubmit={verify} className="space-y-4 rounded-2xl border border-border bg-surface p-6">
        <h2 className="font-semibold">אימות דו-שלבי</h2>
        <p className="text-sm text-muted">הזן את הקוד בן 6 הספרות מאפליקציית האימות, או אחד מקודי השחזור.</p>
        <Field label="קוד אימות">
          <Input autoFocus required inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} className="ltr text-center font-mono tracking-widest" />
        </Field>
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" busy={busy} className="w-full">
          אמת והיכנס
        </Button>
        <button type="button" className="w-full text-xs text-muted hover:text-text" onClick={() => { setChallenge(null); setCode(""); }}>
          חזרה
        </button>
      </form>
    );

  return (
    <form onSubmit={submit} className="space-y-4 rounded-2xl border border-border bg-surface p-6">
      <div className="grid grid-cols-2 gap-1 rounded-xl bg-bg p-1 text-sm">
        {(["login", "register"] as const).map((m) => (
          <button type="button" key={m} onClick={() => setMode(m)} className={`rounded-lg py-1.5 ${mode === m ? "bg-surface2 text-primary" : "text-muted"}`}>
            {m === "login" ? "התחברות" : "הרשמה"}
          </button>
        ))}
      </div>
      {mode === "register" && (
        <>
          <Field label="שם">
            <Input value={form.name} onChange={set("name")} autoComplete="name" />
          </Field>
          <Field label="שם סביבת העבודה">
            <Input value={form.workspace_name} onChange={set("workspace_name")} placeholder="Instinct" />
          </Field>
        </>
      )}
      <Field label="אימייל">
        <Input type="email" required value={form.email} onChange={set("email")} autoComplete="email" className="ltr text-start" />
      </Field>
      <Field label="סיסמה" hint={mode === "register" ? "לפחות 10 תווים" : undefined}>
        <Input type="password" required minLength={mode === "register" ? 10 : 1} value={form.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} className="ltr" />
      </Field>
      <ErrorBox error={error} />
      <Button variant="primary" type="submit" busy={busy} className="w-full">
        {mode === "login" ? "כניסה" : "יצירת חשבון וסביבת עבודה"}
      </Button>
      {notice && <p className="text-sm text-success">{notice}</p>}
      {mode === "login" && (
        <button type="button" className="w-full text-xs text-muted hover:text-text" onClick={() => setForgot(true)}>
          שכחתי סיסמה
        </button>
      )}
      {mode === "register" && (
        <p className="text-xs text-muted">
          ביצירת חשבון אתה מסכים ל
          <Link href="/terms" className="text-primary hover:underline">
            תנאי השימוש
          </Link>{" "}
          ול
          <Link href="/privacy" className="text-primary hover:underline">
            מדיניות הפרטיות
          </Link>
          . המשתמש הראשון הופך לבעלים (Owner) של סביבת העבודה.
        </p>
      )}
    </form>
  );
}
