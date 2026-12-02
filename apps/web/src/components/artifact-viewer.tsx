"use client";

import { useState } from "react";
import { post } from "@/lib/api";
import { lineDiff } from "@/lib/diff";
import { useAction, useApi } from "@/lib/hooks";
import { CONF_HE, he, when } from "@/lib/i18n";
import { Markdown } from "./markdown";
import { useCan } from "./shell";
import { Badge, Button, ErrorBox, Loading, Modal, Notice, Textarea } from "./ui";

const GRADE_TONE: Record<string, "success" | "primary" | "warning" | "danger"> = { A: "success", B: "primary", C: "warning", D: "danger" };

export function ArtifactViewer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const [current, setCurrent] = useState<string | null>(null);
  const shown = current ?? id;
  const { data, error, loading, reload } = useApi<any>(shown ? `/artifacts/${shown}` : null);
  const [editing, setEditing] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [compareWith, setCompareWith] = useState<string | null>(null);
  const other = useApi<any>(compareWith ? `/artifacts/${compareWith}` : null);
  const can = useCan("operator");
  const act = useAction();

  const close = () => {
    setCurrent(null);
    setEditing(null);
    setSaved(false);
    setCompareWith(null);
    onClose();
  };

  return (
    <Modal open={!!id} onClose={close} title={data?.title ?? "תוצר"} wide>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBox error={error} />
      ) : data ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="secondary">{data.kind}</Badge>
            <Badge>גרסה {data.version}</Badge>
            {data.confidence && <Badge tone="primary">ביטחון {he(CONF_HE, data.confidence)}</Badge>}
            {data.demo && <Badge tone="warning" icon>תוצר הדגמה</Badge>}
            <span className="text-muted">
              {data.created_by} · {when(data.created_at)}
            </span>
            {data.versions?.length > 1 && (
              <span className="ms-auto flex items-center gap-1">
                <span className="text-muted">גרסאות:</span>
                {data.versions.map((v: any) => (
                  <button key={v.id} onClick={() => { setCurrent(v.id); setCompareWith(null); }} className={`rounded px-1.5 py-0.5 ${v.id === data.id ? "bg-primary/20 text-primary" : "text-muted hover:text-text"}`}>
                    v{v.version}
                  </button>
                ))}
                <select
                  aria-label="השווה לגרסה"
                  value={compareWith ?? ""}
                  onChange={(e) => setCompareWith(e.target.value || null)}
                  className="ms-2 rounded border border-border bg-surface2 px-1 py-0.5"
                >
                  <option value="">השווה ל…</option>
                  {data.versions
                    .filter((v: any) => v.id !== data.id)
                    .map((v: any) => (
                      <option key={v.id} value={v.id}>
                        v{v.version}
                      </option>
                    ))}
                </select>
              </span>
            )}
          </div>

          {compareWith && other.data && editing === null && (
            <div className="rounded-lg border border-border">
              <div className="flex items-center justify-between border-b border-border px-3 py-2 text-xs text-muted">
                <span>
                  השוואה: v{other.data.version} → v{data.version} · <span className="text-success">+ נוסף</span> · <span className="text-danger">− הוסר</span>
                </span>
                <button onClick={() => setCompareWith(null)} className="hover:text-text">
                  סגור השוואה
                </button>
              </div>
              <pre className="max-h-[45vh] overflow-auto p-3 text-xs leading-relaxed whitespace-pre-wrap" dir="auto">
                {lineDiff(other.data.version < data.version ? other.data.content : data.content, other.data.version < data.version ? data.content : other.data.content).map((l, i) => (
                  <div key={i} className={l.op === "add" ? "bg-success/15 text-success" : l.op === "del" ? "bg-danger/15 text-danger line-through" : "text-muted"}>
                    {l.op === "add" ? "+ " : l.op === "del" ? "− " : "  "}
                    {l.text}
                  </div>
                ))}
              </pre>
            </div>
          )}

          {editing !== null ? (
            <div className="space-y-2">
              <Textarea rows={18} value={editing} onChange={(e) => setEditing(e.target.value)} className="font-mono text-xs" />
              <div className="flex gap-2">
                <Button
                  variant="primary"
                  busy={act.busy}
                  onClick={async () => {
                    const v = await act.run(() => post(`/artifacts/${data.id}/versions`, { content: editing }));
                    if (v) {
                      setEditing(null);
                      setCurrent(v.id);
                    }
                  }}
                >
                  שמור כגרסה חדשה
                </Button>
                <Button onClick={() => setEditing(null)}>ביטול</Button>
              </div>
              <p className="text-xs text-muted">עריכה לעולם לא דורסת — נשמרת כגרסה חדשה באותה שושלת.</p>
            </div>
          ) : (
            <div className="max-h-[55vh] overflow-auto rounded-lg border border-border bg-bg/50 p-4">
              <Markdown text={data.content} />
            </div>
          )}

          {data.data?.findings?.length > 0 && (
            <details className="rounded-lg border border-border p-3 text-sm">
              <summary className="cursor-pointer text-muted">ממצאים ({data.data.findings.length}) — עובדה / הסקה / הנחה / ספקולציה</summary>
              <ul className="mt-2 space-y-1">
                {data.data.findings.map((f: any, i: number) => (
                  <li key={i} className="flex gap-2">
                    <Badge tone={f.kind === "fact" ? "success" : f.kind === "inference" ? "primary" : f.kind === "assumption" ? "warning" : "danger"}>
                      {{ fact: "עובדה", inference: "הסקה", assumption: "הנחה", speculation: "ספקולציה" }[f.kind as string] ?? f.kind}
                    </Badge>
                    <span>
                      {f.claim} {f.source_refs?.length > 0 && <span className="text-xs text-muted">[{f.source_refs.join(", ")}]</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {data.sources?.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">מקורות ({data.sources.length})</h3>
              <ul className="space-y-1.5 text-sm">
                {data.sources.map((s: any, i: number) => (
                  <li key={i} className="flex flex-wrap items-center gap-2">
                    <Badge tone={GRADE_TONE[s.grade] ?? "neutral"}>דירוג {s.grade}</Badge>
                    {s.ref && <span className="text-xs text-muted">[{s.ref}]</span>}
                    <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="text-primary hover:underline">
                      {s.title || s.url}
                    </a>
                    <span className="text-xs text-muted">
                      נגיש: {when(s.accessed_at)}
                      {s.page_age ? ` · פורסם: ${s.page_age}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {can && editing === null && (
            <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
              <Button onClick={() => setEditing(data.content)}>ערוך (גרסה חדשה)</Button>
              <Button
                busy={act.busy}
                onClick={async () => {
                  const r = await act.run(() => post(`/artifacts/${data.id}/save-to-vault`, { kind: "research_cache", sensitivity: "internal" }));
                  if (r) setSaved(true);
                }}
              >
                שמור לכספת הידע
              </Button>
              <Button variant="ghost" onClick={reload}>
                רענן
              </Button>
            </div>
          )}
          {saved && <Notice tone="success">✓ נשמר לכספת הידע עם מקורות ותאריכי גישה.</Notice>}
          <ErrorBox error={act.error} />
        </div>
      ) : null}
    </Modal>
  );
}
