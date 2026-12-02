"use client";

import Link from "next/link";
import { Badge, Card, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { ENGINE_HE } from "@/lib/i18n";

export default function Products() {
  const { data, error, loading } = useApi<any>("/products");
  return (
    <div className="space-y-6">
      <PageHeader
        title="מנועי המוצר"
        subtitle="עשרה מוצרים ייעודיים על גבי התשתית המשותפת: אותם ידע, משימות, אישורים, תקציב ותיעוד. כל הפעלה יוצרת משימה עם תוכנית שממתינה לאישורך."
      />
      {loading && !data && <Loading />}
      <ErrorBox error={error} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data?.items.map((p: any) => (
          <Link key={p.key} href={`/products/${p.key}`} className="group block min-w-0">
            <Card className="h-full transition group-hover:border-primary/50">
              <div className="mb-2 flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="ltr text-start font-mono text-xs text-muted">{String(p.number).padStart(2, "0")}</div>
                  <h2 className="text-lg font-semibold">{p.name}</h2>
                  <div className="text-sm text-muted">{p.he}</div>
                </div>
                <Badge tone="secondary">{ENGINE_HE[p.engine]}</Badge>
              </div>
              <p className="mb-3 text-sm leading-relaxed">{p.summary}</p>
              <div className="text-xs text-muted">
                <span className="font-medium text-text">תוצרים: </span>
                {p.deliverables.join(" · ")}
              </div>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
