import { Suspense } from "react";
import { AppShell } from "@/components/shell";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center text-sm text-muted">טוען…</div>}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
