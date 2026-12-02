"use client";

import { useState } from "react";
import { post } from "@/lib/api";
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
  const can = useCan("operator");
  const act = useAction();

  const close = () => {
    setCurrent(null);
    setEditing(null);
    setSaved(false);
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
                  <button key={v.id} onClick={() => setCurrent(v.id)} className={`rounded px-1.5 py-0.5 ${v.id === data.id ? "bg-primary/20 text-primary" : "text-muted hover:text-text"}`}>
                    v{v.version}
                  </button>
                ))}
              </span>
            )}
          </div>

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
