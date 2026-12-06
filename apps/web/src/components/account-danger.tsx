"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, post, setWorkspaceId } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { Button, Card, ErrorBox, Field, Input } from "./ui";

/** Data portability + right to erasure. */
export function AccountDangerZone({ isOwner, mfa }: { isOwner: boolean; mfa: boolean }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ password: "", code: "", confirm: "" });
  const act = useAction();

  const exportAll = async () => {
    const data = await act.run(() => api("/settings/export"));
    if (!data) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `nexus-export-${new Date().toISOString().slice(0, 10)}.json` });
    a.click();
    URL.revokeObjectURL(url);
  };

  const remove = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await act.run(() => post("/auth/account/delete", { password: f.password, code: f.code || null, confirm: f.confirm }));
    if (r) {
      setWorkspaceId(null);
      router.replace("/login");
    }
  };

  return (
    <Card title="הנתונים שלך">
      <div className="space-y-5 text-sm">
        {isOwner && (
          <div>
            <div className="font-medium">ייצוא כל הנתונים</div>
            <p className="mb-2 text-xs text-muted">קובץ JSON עם כל התוכן של סביבת העבודה: משימות, ידע, תוצרים, הגדרות ויומנים. סיסמאות וטוקנים לא נכללים.</p>
            <Button onClick={exportAll} busy={act.busy && !open}>
              ⤓ הורד ייצוא
            </Button>
          </div>
        )}
        <div className="border-t border-border pt-4">
          <div className="font-medium text-danger">מחיקת החשבון</div>
          <p className="mb-2 text-xs text-muted">
            פעולה בלתי הפיכה. סביבות עבודה שבבעלותך הבלעדית נמחקות עם כל התוכן שלהן. אם יש בסביבה חברי צוות נוספים, העבר קודם את הבעלות. יומן הביקורת נשמר.
          </p>
          {!open ? (
            <Button variant="danger" onClick={() => setOpen(true)}>
              מחק את החשבון שלי
            </Button>
          ) : (
            <form onSubmit={remove} className="space-y-3 rounded-lg border border-danger/40 p-3">
              <Field label="סיסמה">
                <Input type="password" required value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="current-password" className="ltr" />
              </Field>
              {mfa && (
                <Field label="קוד אימות דו-שלבי">
                  <Input required inputMode="numeric" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} className="ltr font-mono" />
                </Field>
              )}
              <Field label='הקלד DELETE לאישור'>
                <Input required value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} className="ltr font-mono" />
              </Field>
              <ErrorBox error={act.error} />
              <div className="flex gap-2">
                <Button variant="danger" type="submit" busy={act.busy} disabled={f.confirm !== "DELETE"}>
                  מחק לצמיתות
                </Button>
                <Button type="button" onClick={() => setOpen(false)}>
                  ביטול
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </Card>
  );
}
