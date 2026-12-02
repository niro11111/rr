"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Kpi, Loading, Modal, PageHeader, Select, Textarea } from "@/components/ui";
import { post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { CONF_HE, CRITERIA_HE, he, STAGE_HE } from "@/lib/i18n";
import { RatingSliders, scoreClass } from "@/components/opportunity";

export default function OpportunitiesPage() {
  const router = useRouter();
  const can = useCan("operator");
  const [stage, setStage] = useState("");
  const [minScore, setMinScore] = useState(0);
  const { data, error, loading } = useApi<any>(`/opportunities?min_score=${minScore}${stage ? `&stage=${stage}` : ""}`, { poll: 15000 });
  const [discover, setDiscover] = useState(false);
  const [manual, setManual] = useState(false);
  const [topic, setTopic] = useState("");
  const [budget, setBudget] = useState("1.5");
  const act = useAction();

  return (
    <div className="space-y-6">
      <PageHeader
        title="רדאר הזדמנויות"
        subtitle="Evidence-first: הזדמנות לא מתקדמת אחרי אימות הבעיה בלי ראיות. דירוג משוקלל: ביקוש 20 · רווח 20 · קלות 15 · בידול 15 · אוטומציה 15 · סיכון 15."
        actions={
          can && (
            <>
              <Button onClick={() => setManual(true)}>+ הזדמנות ידנית</Button>
              <Button variant="primary" onClick={() => setDiscover(true)}>
                ◈ הפעל צייד הזדמנויות
              </Button>
            </>
          )
        }
      />
      {data && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Kpi label="הזדמנויות" value={data.items.length} />
          <Kpi label="פוטנציאל גבוה" value={data.radar.high_potential} tone="success" />
          <Kpi label="דורשות אימות" value={data.radar.needs_validation} tone="warning" />
          <Kpi label="בבדיקה פעילה" value={data.radar.active_tests} tone="primary" />
        </div>
      )}

      <Card pad={false}>
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <Select value={stage} onChange={(e) => setStage(e.target.value)} className="w-48" aria-label="שלב">
            <option value="">כל השלבים</option>
            {(data?.pipeline ?? []).map((s: string) => (
              <option key={s} value={s}>
                {he(STAGE_HE, s)}
              </option>
            ))}
          </Select>
          <Select value={minScore} onChange={(e) => setMinScore(Number(e.target.value))} className="w-40" aria-label="ציון מינימלי">
            <option value={0}>כל הציונים</option>
            <option value={55}>55+</option>
            <option value={75}>75+ (גבוה)</option>
          </Select>
        </div>
        <div className="p-4">
          <ErrorBox error={error} />
          {loading && !data ? (
            <Loading />
          ) : !data?.items.length ? (
            <Empty action={can && <Button variant="primary" onClick={() => setDiscover(true)}>הפעל צייד הזדמנויות</Button>}>
              אין הזדמנויות עדיין. הצייד מריץ משימת מחקר עם ראיות, ובסיומה מחלץ הזדמנויות מדורגות לרדאר.
            </Empty>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {data.items.map((o: any) => (
                <Link key={o.id} href={`/opportunities/${o.id}`} className="rounded-xl border border-border p-4 transition hover:border-primary/50">
                  <div className="flex items-start justify-between gap-3">
                    <div className="font-semibold">{o.title}</div>
                    <div className={`shrink-0 text-2xl font-black tabular-nums ${scoreClass(o.total_score)}`}>{Math.round(o.total_score)}</div>
                  </div>
                  <p className="mt-1 line-clamp-2 text-sm text-muted">{o.problem}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    <Badge tone="secondary">{he(STAGE_HE, o.stage)}</Badge>
                    <Badge tone={o.confidence === "high" ? "success" : o.confidence === "medium" ? "primary" : "warning"}>ביטחון {he(CONF_HE, o.confidence)}</Badge>
                    <Badge>{o.evidence?.length ?? 0} ראיות</Badge>
                  </div>
                  <div className="mt-3 grid grid-cols-6 gap-1" aria-label="פירוק ציון">
                    {Object.keys(CRITERIA_HE).map((k) => {
                      const s = o.scores?.[k];
                      const pct = s ? (s.rating / 10) * 100 : 0;
                      return (
                        <div key={k} title={`${CRITERIA_HE[k]}: ${s?.rating ?? 0}/10`}>
                          <div className="h-1.5 rounded-full bg-surface2">
                            <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
                          </div>
                          <div className="mt-1 truncate text-[10px] text-muted">{CRITERIA_HE[k]}</div>
                        </div>
                      );
                    })}
                  </div>
                  {o.recommendation && <div className="mt-2 text-xs text-primary">{o.recommendation}</div>}
                </Link>
              ))}
            </div>
          )}
        </div>
      </Card>

      <Modal open={discover} onClose={() => setDiscover(false)} title="צייד הזדמנויות">
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            const m = await act.run(() => post("/opportunities/discover", { topic, budget_limit_usd: Number(budget) }));
            if (m) router.push(`/missions/${m.id}`);
          }}
        >
          <Field label="תחום / שוק לחקירה">
            <Textarea required minLength={3} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="לדוגמה: אוטומציה לעסקים קטנים בתחום השירותים בישראל" />
          </Field>
          <Field label="תקציב (USD)">
            <Input type="number" min={0.05} max={50} step="any" value={budget} onChange={(e) => setBudget(e.target.value)} className="ltr" />
          </Field>
          <p className="text-xs text-muted">ייווצר משימת מחקר: ביקוש, תחרות, מודל הכנסה, עלויות ומבחן תשלום קטן לכל הזדמנות. התוכנית תוצג לאישורך לפני ביצוע.</p>
          <ErrorBox error={act.error} />
          <Button variant="primary" type="submit" busy={act.busy}>
            צור משימת ציד
          </Button>
        </form>
      </Modal>

      <ManualOpportunity open={manual} onClose={() => setManual(false)} onCreated={(id) => router.push(`/opportunities/${id}`)} />
    </div>
  );
}

function ManualOpportunity({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (id: string) => void }) {
  const [f, setF] = useState({ title: "", problem: "", persona: "", smallest_test: "" });
  const [ratings, setRatings] = useState<Record<string, number>>({ demand: 5, profit: 5, ease: 5, differentiation: 5, automation: 5, risk: 5 });
  const act = useAction();
  return (
    <Modal open={open} onClose={onClose} title="הזדמנות חדשה (ידנית)">
      <form
        className="space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          const o = await act.run(() => post("/opportunities", { ...f, ratings }));
          if (o) onCreated(o.id);
        }}
      >
        <Field label="כותרת">
          <Input required minLength={3} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        </Field>
        <Field label="הבעיה">
          <Textarea value={f.problem} onChange={(e) => setF({ ...f, problem: e.target.value })} rows={2} />
        </Field>
        <Field label="פרסונת לקוח">
          <Input value={f.persona} onChange={(e) => setF({ ...f, persona: e.target.value })} />
        </Field>
        <Field label="מבחן התשלום הקטן ביותר">
          <Input value={f.smallest_test} onChange={(e) => setF({ ...f, smallest_test: e.target.value })} />
        </Field>
        <RatingSliders ratings={ratings} onChange={setRatings} />
        <ErrorBox error={act.error} />
        <Button variant="primary" type="submit" busy={act.busy}>
          צור
        </Button>
      </form>
    </Modal>
  );
}

