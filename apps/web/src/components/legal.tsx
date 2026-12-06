import Link from "next/link";
import type { ReactNode } from "react";

// Legal pages are templates: the operator fills in the company details and has them reviewed by a lawyer.
const COMPANY = process.env.NEXT_PUBLIC_COMPANY_NAME || "[שם החברה המפעילה]";
const CONTACT = process.env.NEXT_PUBLIC_CONTACT_EMAIL || "[כתובת מייל לפניות]";

export function LegalPage({ title, updated, note, children }: { title: string; updated: string; note?: string; children: (c: { company: string; contact: string }) => ReactNode }) {
  return (
    <div className="mx-auto max-w-3xl px-5 py-12">
      <Link href="/login" className="text-sm text-muted hover:text-text">
        → INSTINCT NEXUS
      </Link>
      <h1 className="mt-4 text-3xl font-black">{title}</h1>
      <p className="mt-1 text-xs text-muted">עודכן לאחרונה: {updated}</p>
      {(!process.env.NEXT_PUBLIC_COMPANY_NAME || !process.env.NEXT_PUBLIC_CONTACT_EMAIL) && (
        <p className="mt-4 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm text-warning">
          טיוטת תבנית: יש להשלים את פרטי המפעיל (NEXT_PUBLIC_COMPANY_NAME, NEXT_PUBLIC_CONTACT_EMAIL) ולקבל בדיקה משפטית לפני השקה.{note ? ` ${note}` : ""}
        </p>
      )}
      <article className="legal mt-8 space-y-6 text-[15px] leading-7 [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-bold [&_li]:ms-5 [&_li]:list-disc">
        {children({ company: COMPANY, contact: CONTACT })}
      </article>
    </div>
  );
}
