"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Markdown } from "@/components/markdown";
import { useCan, useSession } from "@/components/shell";
import { Badge, Button, Card, ErrorBox, Notice, PageHeader } from "@/components/ui";
import { api, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ago, CONF_HE, ENGINE_HE, usd } from "@/lib/i18n";

const EXAMPLES = ["מה למדנו עד עכשיו על המתחרים שלנו?", "סכם את המשימות שהושלמו החודש ואת ההמלצות שלהן", "אילו פריטי ידע בכספת מיושנים וכדאי לרענן?"];

export default function AssistantPage() {
  const { me } = useSession();
  const canOp = useCan("operator");
  const router = useRouter();
  const threads = useApi<any>("/assistant/threads");
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [web, setWeb] = useState(false);
  const [deep, setDeep] = useState(false);
  const act = useAction();
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  const open = async (id: string) => {
    const t = await act.run(() => api(`/assistant/threads/${id}`));
    if (t) {
      setThreadId(id);
      setMessages(t.messages);
    }
  };
  const send = async (text?: string) => {
    const question = (text ?? q).trim();
    if (question.length < 2) return;
    setMessages((m) => [...m, { role: "user", content: question }]);
    setQ("");
    const r = await act.run(() => post("/assistant/ask", { question, thread_id: threadId, web, deep }));
    if (r) {
      setThreadId(r.thread.id);
      setMessages((m) => [...m, r.reply]);
      threads.reload();
    } else setMessages((m) => m.slice(0, -1));
  };
  const launch = async (index: number) => {
    const m = await act.run(() => post(`/assistant/threads/${threadId}/launch`, { message_index: index }));
    if (m) router.push(`/missions/${m.id}`);
  };
  const remove = async (id: string) => {
    if ((await act.run(() => api(`/assistant/threads/${id}`, { method: "DELETE" }))) !== undefined) {
      if (id === threadId) {
        setThreadId(null);
        setMessages([]);
      }
      threads.reload();
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Ask NEXUS"
        subtitle="שאל כל שאלה על העסק: התשובה מבוססת על כספת הידע ודוחות המשימות שלך, עם ציטוט לכל טענה. העוזר לא מבצע פעולות — הוא יכול להציע משימה, והתוכנית שלה עדיין ממתינה לאישורך."
      />
      {!me.ai.live && <Notice tone="warning">! מצב הדגמה: התשובות הן תבנית בלבד עד שמוגדר ANTHROPIC_API_KEY בשרת (ואז נבדק באינטגרציות → Anthropic).</Notice>}
      <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
        <Card title="שיחות" pad={false}>
          <div className="max-h-[60vh] overflow-y-auto p-2 text-sm">
            <button className="mb-1 w-full rounded-lg px-3 py-2 text-start text-primary hover:bg-surface2" onClick={() => { setThreadId(null); setMessages([]); }}>
              + שיחה חדשה
            </button>
            {(threads.data?.items ?? []).map((t: any) => (
              <div key={t.id} className={`group flex items-center gap-1 rounded-lg px-3 py-2 hover:bg-surface2 ${t.id === threadId ? "bg-surface2" : ""}`}>
                <button className="min-w-0 flex-1 text-start" onClick={() => open(t.id)}>
                  <div className="truncate">{t.title || "שיחה"}</div>
                  <div className="text-xs text-muted">{ago(t.updated_at)} · {usd(t.cost_usd, 4)}</div>
                </button>
                <button aria-label="מחק שיחה" className="hidden text-xs text-muted hover:text-danger group-hover:block" onClick={() => remove(t.id)}>
                  ✕
                </button>
              </div>
            ))}
          </div>
        </Card>
        <Card pad={false}>
          <div className="flex h-[65vh] flex-col">
            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {!messages.length && (
                <div className="space-y-2 py-8 text-center text-sm text-muted">
                  <div className="text-lg text-text">במה אפשר לעזור?</div>
                  <div className="flex flex-wrap justify-center gap-2">
                    {EXAMPLES.map((e) => (
                      <button key={e} disabled={!canOp} onClick={() => send(e)} className="rounded-full border border-border px-3 py-1.5 hover:border-primary/60 hover:text-text">
                        {e}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <div key={i} className="mr-auto max-w-[80%] rounded-2xl bg-primary/15 px-4 py-2 text-sm">
                    {m.content}
                  </div>
                ) : (
                  <div key={i} className="max-w-[92%] space-y-2 rounded-2xl border border-border bg-surface2/50 px-4 py-3 text-sm">
                    <Markdown text={m.content} />
                    {m.sources?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 border-t border-border pt-2 text-xs">
                        {m.sources.map((s: any) =>
                          s.type === "web" ? (
                            <a key={s.ref} href={s.url} target="_blank" rel="noreferrer noopener" className="rounded-md bg-surface px-2 py-0.5 text-primary hover:underline">
                              [{s.ref}] {s.title}
                            </a>
                          ) : (
                            <Link key={s.ref} href={s.type === "mission" ? `/missions/${s.id}` : "/knowledge"} className="rounded-md bg-surface px-2 py-0.5 text-primary hover:underline">
                              [{s.ref}] {s.title}
                              {s.stale && " ⚠"}
                            </Link>
                          ),
                        )}
                      </div>
                    )}
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <Badge tone={m.confidence === "high" ? "success" : m.confidence === "medium" ? "primary" : "warning"}>ביטחון {CONF_HE[m.confidence] ?? m.confidence}</Badge>
                      {m.demo && <Badge tone="warning">דמו</Badge>}
                      {m.cost_usd != null && <span>{usd(m.cost_usd, 4)}</span>}
                    </div>
                    {m.suggested_mission && (
                      <div className="rounded-xl border border-primary/40 p-3">
                        <div className="text-xs text-muted">הצעה למשימה · {ENGINE_HE[m.suggested_mission.engine] ?? m.suggested_mission.engine}</div>
                        <div className="font-semibold">{m.suggested_mission.title}</div>
                        {canOp && threadId && (
                          <Button size="sm" variant="primary" className="mt-2" onClick={() => launch(i)} busy={act.busy}>
                            צור משימה (תוכנית לאישור)
                          </Button>
                        )}
                      </div>
                    )}
                    {m.follow_ups?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {m.follow_ups.map((f: string) => (
                          <button key={f} onClick={() => send(f)} disabled={!canOp || act.busy} className="rounded-full border border-border px-2.5 py-1 text-xs hover:border-primary/60">
                            {f}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ),
              )}
              {act.busy && <div className="text-sm text-muted">חושב…</div>}
              <div ref={end} />
            </div>
            <div className="space-y-2 border-t border-border p-3">
              <ErrorBox error={act.error} />
              <div className="flex gap-2">
                <textarea
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send();
                    }
                  }}
                  rows={2}
                  disabled={!canOp}
                  placeholder={canOp ? "שאל שאלה… (Enter לשליחה, Shift+Enter לשורה חדשה)" : "לצופים אין הרשאה לשאול (עלות AI)"}
                  className="flex-1 resize-none rounded-xl border border-border bg-bg p-2 text-sm"
                />
                <Button variant="primary" onClick={() => send()} busy={act.busy} disabled={!canOp || q.trim().length < 2}>
                  שלח
                </Button>
              </div>
              <div className="flex flex-wrap gap-4 text-xs text-muted">
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} /> חיפוש ברשת (מקורות עדכניים, עלות גבוהה יותר)
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={deep} onChange={(e) => setDeep(e.target.checked)} /> ניתוח עמוק (מודל חזק)
                </label>
              </div>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
