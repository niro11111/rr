import { Suspense } from "react";
import { OpportunityDetail } from "./opportunity-detail";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="py-8 text-sm text-muted">טוען…</div>}>
      <OpportunityDetail params={params} />
    </Suspense>
  );
}
