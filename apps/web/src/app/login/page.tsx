import Link from "next/link";
import { Suspense } from "react";
import { LoginForm } from "./login-form";

export const metadata = { title: "התחברות" };

export default function LoginPage() {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-secondary text-2xl font-black text-bg">N</div>
          <h1 className="text-2xl font-black tracking-wider">INSTINCT NEXUS</h1>
          <p className="mt-2 text-sm text-muted">סביבת עבודה מבוססת AI — משימות, מחקר, הזדמנויות ואוטומציה, תחת אישור ובקרה.</p>
        </div>
        <Suspense fallback={<div className="h-80 rounded-2xl border border-border bg-surface" />}>
          <LoginForm />
        </Suspense>
        <nav className="mt-6 flex justify-center gap-4 text-xs text-muted">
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
  );
}
