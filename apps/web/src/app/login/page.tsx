import Link from "next/link";
import { Suspense } from "react";
import { LogoMark } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LoginForm } from "./login-form";

export const metadata = { title: "התחברות" };

const POINTS = [
  ["מחקר עם מקורות", "כל טענה מגיעה עם מקור ורמת אמינות. בלי ניחושים."],
  ["אתה מאשר, המערכת מבצעת", "תוכנית, תקציב ופעולה חיצונית ממתינים לאישור שלך."],
  ["עלויות תחת שליטה", "תקרה למשימה ולחודש, ומתג חירום שעוצר הכול."],
];

export default function LoginPage() {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <div className="relative flex flex-col justify-center p-5 pt-[max(1.25rem,env(safe-area-inset-top))] sm:p-10">
        <div className="absolute end-4 top-4">
          <ThemeToggle />
        </div>
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 text-center lg:text-start">
            <Link href="/welcome" className="inline-flex items-center gap-3">
              <LogoMark size={44} />
              <span className="text-xl font-black tracking-wider">INSTINCT NEXUS</span>
            </Link>
            <p className="mt-4 text-[15px] leading-relaxed text-muted">סביבת עבודה מבוססת AI: משימות, מחקר, הזדמנויות ואוטומציה, תחת אישור ובקרה.</p>
          </div>
          <Suspense fallback={<div className="h-80 rounded-2xl border border-border bg-surface" />}>
            <LoginForm />
          </Suspense>
          <nav className="mt-6 flex justify-center gap-4 text-xs text-muted lg:justify-start">
            <Link href="/welcome" className="hover:text-text">
              מה זה NEXUS?
            </Link>
            <Link href="/terms" className="hover:text-text">
              תנאי שימוש
            </Link>
            <Link href="/privacy" className="hover:text-text">
              פרטיות
            </Link>
            <Link href="/accessibility" className="hover:text-text">
              נגישות
            </Link>
          </nav>
        </div>
      </div>

      <aside className="relative hidden overflow-hidden border-s border-border bg-surface lg:flex lg:flex-col lg:justify-center lg:p-14">
        <div className="pointer-events-none absolute -top-32 -end-32 h-96 w-96 rounded-full bg-primary/20 blur-3xl" aria-hidden />
        <div className="pointer-events-none absolute -bottom-40 -start-24 h-96 w-96 rounded-full bg-secondary/20 blur-3xl" aria-hidden />
        <div className="relative max-w-lg">
          <p className="mb-3 text-sm font-semibold text-primary">צוות AI שעובד בשבילך</p>
          <h2 className="text-4xl font-black leading-tight tracking-tight">ממשימה בשפה חופשית לדוח מוכן, בלי לאבד שליטה.</h2>
          <ul className="mt-10 space-y-6">
            {POINTS.map(([t, d], i) => (
              <li key={t} className="flex gap-4">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-sm font-bold text-primary">{i + 1}</span>
                <div>
                  <div className="font-semibold">{t}</div>
                  <div className="mt-0.5 text-[15px] text-muted">{d}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}
