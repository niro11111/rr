import { Suspense } from "react";
import { MissionDetail } from "./mission-detail";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="py-8 text-sm text-muted">טוען משימה…</div>}>
      <MissionDetail params={params} />
    </Suspense>
  );
}
