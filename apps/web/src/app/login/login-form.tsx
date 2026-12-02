"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { post, setWorkspaceId } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { Button, ErrorBox, Field, Input } from "@/components/ui";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ email: "", password: "", name: "", workspace_name: "" });
  const { busy, error, run } = useAction();
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await run(() =>
      mode === "login"
        ? post("/auth/login", { email: form.email, password: form.password })
        : post("/auth/register", { email: form.email, password: form.password, name: form.name, workspace_name: form.workspace_name || "Instinct" }),
    );
    if (res) {
      setWorkspaceId(res.workspace_id ?? null);
      const next = params.get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    }
  };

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
      {mode === "register" && <p className="text-xs text-muted">המשתמש הראשון הופך לבעלים (Owner) של סביבת העבודה. ניתן להוסיף חברי צוות בהגדרות.</p>}
    </form>
  );
}
