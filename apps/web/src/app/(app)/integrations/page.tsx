"use client";

import { useCan, useSession } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Loading, Notice, PageHeader, StatusBadge } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { when } from "@/lib/i18n";

const CAT_HE: Record<string, string> = {
  ai: "בינה מלאכותית",
  code: "קוד ופיתוח",
  communication: "תקשורת",
  productivity: "פרודוקטיביות",
  storage: "אחסון",
  crm: "CRM ומכירות",
  finance: "כספים",
  analytics: "אנליטיקה",
  security: "אבטחה",
  marketing: "שיווק",
};

export default function IntegrationsPage() {
  const { me } = useSession();
  const { data, error, loading, reload } = useApi<any>("/integrations");
  const canTest = useCan("admin");
  const act = useAction();

  const groups: Record<string, any[]> = {};
  for (const i of data?.items ?? []) (groups[i.category] ??= []).push(i);

  return (
    <div className="space-y-6">
      <PageHeader title="אינטגרציות" subtitle="אין חיבורים מזויפים: מחבר מסומן כמחובר רק אחרי בדיקה אמיתית. סודות נשמרים בצד השרת ולעולם לא מוצגים בממשק." />
      {me.ai.live ? (
        <Notice tone="success">
          ✓ Anthropic מחובר. מודל חזק: <span className="ltr font-mono">{me.ai.model_high}</span> · מודל חסכוני: <span className="ltr font-mono">{me.ai.model_low}</span> · חיפוש רשת: {me.ai.web_search ? "פעיל" : "כבוי"}
        </Notice>
      ) : (
        <Notice tone="warning">
          ! מנוע ה-AI במצב הדגמה. כדי להפעיל מחקר אמיתי: הגדר בשרת ה-API את המשתנה <span className="ltr font-mono">ANTHROPIC_API_KEY</span> והפעל מחדש. ראה docs/runbooks/integrations.md.
        </Notice>
      )}
      <ErrorBox error={error || act.error} />
      {loading && !data ? (
        <Loading />
      ) : (
        Object.entries(groups).map(([cat, items]) => (
          <Card key={cat} title={CAT_HE[cat] ?? cat}>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {items.map((i) => (
                <div key={i.id} className="rounded-xl border border-border p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold capitalize">{i.provider.replaceAll("_", " ")}</span>
                    <StatusBadge status={i.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
                    <Badge>{i.auth_type}</Badge>
                    {(i.requested_scopes ?? []).map((s: string) => (
                      <Badge key={s} tone="secondary">
                        {s}
                      </Badge>
                    ))}
                  </div>
                  <div className="mt-2 text-xs text-muted">
                    בדיקה אחרונה {when(i.last_test)}
                    {i.has_credential && " · אישור שמור"}
                  </div>
                  {i.last_error && <p className="mt-1 text-xs text-warning">{i.last_error}</p>}
                  {canTest && (
                    <Button
                      size="sm"
                      className="mt-3"
                      busy={act.busy}
                      onClick={async () => {
                        await act.run(() => post(`/integrations/${i.id}/test`));
                        reload();
                      }}
                    >
                      בדוק חיבור
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </Card>
        ))
      )}
    </div>
  );
}
