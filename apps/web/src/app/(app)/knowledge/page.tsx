"use client";

import { useRef, useState } from "react";
import { Markdown } from "@/components/markdown";
import { useCan } from "@/components/shell";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Loading, Modal, Notice, PageHeader, Select, Table, Tabs, Textarea } from "@/components/ui";
import { api, patch, post } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { CONF_HE, he, KNOWLEDGE_KIND_HE, SENSITIVITY_HE, STATUS_HE, when } from "@/lib/i18n";

type T = "items" | "search" | "documents";

export default function KnowledgePage() {
  const can = useCan("operator");
  const [tab, setTab] = useState<T>("items");
  const [kind, setKind] = useState("");
  const items = useApi<any>(tab === "items" ? `/knowledge/items${kind ? `?kind=${kind}` : ""}` : null);
  const docs = useApi<any>(tab === "documents" ? "/knowledge/documents" : null);
  const [q, setQ] = useState("");
  const [results, setResults] = useState<any[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [upload, setUpload] = useState(false);
  const [note, setNote] = useState(false);
  const act = useAction();

  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await act.run(() => api(`/knowledge/search?q=${encodeURIComponent(q)}`));
    if (r) setResults(r.items);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="כספת הידע"
        subtitle="זיכרון ארגוני עם מקור, גרסה, רמת רגישות ותאריך רענון. רק מה שנשמר במפורש הופך לזיכרון; ידע מיושן מסומן ומוזהר."
        actions={
          can && (
            <>
              <Button onClick={() => setNote(true)}>+ פריט ידע</Button>
              <Button variant="primary" onClick={() => setUpload(true)}>
                ⇧ העלאת מסמך
              </Button>
            </>
          )
        }
      />
      <Tabs<T>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "items", label: "פריטי ידע" },
          { key: "search", label: "חיפוש" },
          { key: "documents", label: "מסמכים" },
        ]}
      />

      {tab === "items" && (
        <Card
          pad={false}
          title={
            <span className="flex items-center gap-2">
              פריטים
              {items.data?.stale_in_page > 0 && (
                <Badge tone="warning" icon>
                  {items.data.stale_in_page} מיושנים
                </Badge>
              )}
            </span>
          }
          actions={
            <Select value={kind} onChange={(e) => setKind(e.target.value)} className="w-44" aria-label="סוג">
              <option value="">כל הסוגים</option>
              {Object.entries(KNOWLEDGE_KIND_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v} {items.data?.counts?.[k] ? `(${items.data.counts[k]})` : ""}
                </option>
              ))}
            </Select>
          }
        >
          <div className="p-3">
            <ErrorBox error={items.error} />
            {items.loading && !items.data ? (
              <Loading />
            ) : !items.data?.items.length ? (
              <Empty>הכספת ריקה. העלה מסמך או שמור תוצר ממשימה.</Empty>
            ) : (
              <Table head={["כותרת", "סוג", "סטטוס", "רגישות", "ביטחון", "מקור", "רענון עד"]}>
                {items.data.items.map((i: any) => (
                  <tr key={i.id} className="cursor-pointer hover:bg-surface2/40" onClick={() => setOpen(i.id)}>
                    <td className="max-w-sm px-3 py-2.5">
                      <div className="font-medium">{i.title}</div>
                      <div className="truncate text-xs text-muted">{i.preview}</div>
                    </td>
                    <td className="px-3 py-2.5 text-muted">{he(KNOWLEDGE_KIND_HE, i.kind)}</td>
                    <td className="px-3 py-2.5">{i.stale ? <Badge tone="warning" icon>מיושן</Badge> : <Badge tone={i.status === "verified" ? "success" : "neutral"} icon>{he(STATUS_HE, i.status)}</Badge>}</td>
                    <td className="px-3 py-2.5 text-muted">{he(SENSITIVITY_HE, i.sensitivity)}</td>
                    <td className="px-3 py-2.5 text-muted">{he(CONF_HE, i.confidence)}</td>
                    <td className="px-3 py-2.5 text-xs text-muted">{i.provenance?.source ?? "—"}</td>
                    <td className="px-3 py-2.5 text-xs text-muted">{when(i.refresh_by)}</td>
                  </tr>
                ))}
              </Table>
            )}
          </div>
        </Card>
      )}

      {tab === "search" && (
        <Card>
          <form onSubmit={search} className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="חפש בכספת (עברית או אנגלית)…" required minLength={2} />
            <Button variant="primary" type="submit" busy={act.busy}>
              חפש
            </Button>
          </form>
          <div className="mt-4 space-y-3">
            <ErrorBox error={act.error} />
            {results && results.length === 0 && <Empty>לא נמצאו תוצאות.</Empty>}
            {results?.map((r) => (
              <button key={r.id} onClick={() => setOpen(r.id)} className="block w-full rounded-xl border border-border p-3 text-start hover:border-primary/50">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{r.title}</span>
                  {r.stale && (
                    <Badge tone="warning" icon>
                      מיושן — לאמת לפני שימוש
                    </Badge>
                  )}
                  <Badge>{he(KNOWLEDGE_KIND_HE, r.kind)}</Badge>
                  <span className="ms-auto text-xs tabular-nums text-muted">רלוונטיות {r.score}</span>
                </div>
                <p className="mt-1 text-sm text-muted">{r.snippet}</p>
              </button>
            ))}
          </div>
        </Card>
      )}

      {tab === "documents" && (
        <Card pad={false}>
          <div className="p-3">
            {docs.loading && !docs.data ? (
              <Loading />
            ) : !docs.data?.items.length ? (
              <Empty>אין מסמכים.</Empty>
            ) : (
              <Table head={["מסמך", "סוג", "גודל", "גרסה", "סיווג", "מקור", "Checksum", "נוצר"]}>
                {docs.data.items.map((d: any) => (
                  <tr key={d.id}>
                    <td className="px-3 py-2.5 font-medium">{d.title}</td>
                    <td className="px-3 py-2.5 text-xs text-muted ltr text-start">{d.mime}</td>
                    <td className="px-3 py-2.5 text-xs tabular-nums text-muted">{(d.size / 1024).toFixed(1)} KB</td>
                    <td className="px-3 py-2.5 tabular-nums">v{d.version}</td>
                    <td className="px-3 py-2.5 text-muted">{he(SENSITIVITY_HE, d.classification)}</td>
                    <td className="px-3 py-2.5 text-xs text-muted">{d.source}</td>
                    <td className="px-3 py-2.5 font-mono text-xs text-muted ltr text-start">{d.checksum?.slice(0, 12)}</td>
                    <td className="px-3 py-2.5 text-xs text-muted">{when(d.created_at)}</td>
                  </tr>
                ))}
              </Table>
            )}
          </div>
        </Card>
      )}

      <ItemModal id={open} onClose={() => setOpen(null)} onChanged={items.reload} />
      <UploadModal open={upload} onClose={() => setUpload(false)} onDone={() => { setUpload(false); setTab("items"); items.reload(); }} />
      <NoteModal open={note} onClose={() => setNote(false)} onDone={() => { setNote(false); setTab("items"); items.reload(); }} />
    </div>
  );
}

function ItemModal({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const { data, loading, setData } = useApi<any>(id ? `/knowledge/items/${id}` : null);
  const can = useCan("operator");
  const act = useAction();
  const upd = async (body: any) => {
    const r = await act.run(() => patch(`/knowledge/items/${id}`, body));
    if (r) {
      setData(r);
      onChanged();
    }
  };
  return (
    <Modal open={!!id} onClose={onClose} title={data?.title ?? "פריט ידע"} wide>
      {loading || !data ? (
        <Loading />
      ) : (
        <div className="space-y-4">
          {data.stale && <Notice tone="warning">! הפריט עבר את תאריך הרענון. יש לאמת מחדש לפני שימוש בהחלטות.</Notice>}
          <div className="flex flex-wrap gap-2 text-xs">
            <Badge>{he(KNOWLEDGE_KIND_HE, data.kind)}</Badge>
            <Badge tone="secondary">{he(SENSITIVITY_HE, data.sensitivity)}</Badge>
            <Badge>v{data.version}</Badge>
            <span className="text-muted">
              מקור: {data.provenance?.source ?? "—"} · עודכן {when(data.updated_at)} · רענון עד {when(data.refresh_by)}
            </span>
          </div>
          <div className="max-h-[50vh] overflow-auto rounded-lg border border-border bg-bg/50 p-4">
            <Markdown text={data.content ?? data.preview} />
          </div>
          {can && (
            <div className="flex flex-wrap gap-2 border-t border-border pt-3">
              <Button onClick={() => upd({ status: "verified", refresh_days: 90 })} busy={act.busy}>
                ✓ אמת ורענן ל-90 יום
              </Button>
              <Button onClick={() => upd({ status: "archived" })} busy={act.busy}>
                העבר לארכיון
              </Button>
              <Select className="w-40" value={data.confidence} onChange={(e) => upd({ confidence: e.target.value })} aria-label="ביטחון">
                {Object.entries(CONF_HE).map(([k, v]) => (
                  <option key={k} value={k}>
                    ביטחון {v}
                  </option>
                ))}
              </Select>
            </div>
          )}
          <ErrorBox error={act.error} />
        </div>
      )}
    </Modal>
  );
}

function UploadModal({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const file = useRef<HTMLInputElement>(null);
  const [meta, setMeta] = useState({ title: "", kind: "verified", sensitivity: "internal", tags: "" });
  const act = useAction();
  return (
    <Modal open={open} onClose={onClose} title="העלאת מסמך">
      <form
        className="space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = file.current?.files?.[0];
          if (!f) return;
          const fd = new FormData();
          fd.append("file", f);
          Object.entries(meta).forEach(([k, v]) => fd.append(k, v));
          const r = await act.run(() => api("/knowledge/upload", { method: "POST", form: fd }));
          if (r) onDone();
        }}
      >
        <Field label="קובץ" hint="PDF, TXT, MD, CSV, JSON, HTML · עד 15MB · התוכן מטופל כמידע לא-אמין (הגנת prompt injection)">
          <input ref={file} type="file" required accept=".pdf,.txt,.md,.markdown,.csv,.json,.html,.htm" className="block w-full text-sm text-muted file:me-3 file:rounded-lg file:border-0 file:bg-surface2 file:px-3 file:py-2 file:text-text" />
        </Field>
        <Field label="כותרת">
          <Input value={meta.title} onChange={(e) => setMeta({ ...meta, title: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="סוג">
            <Select value={meta.kind} onChange={(e) => setMeta({ ...meta, kind: e.target.value })}>
              {Object.entries(KNOWLEDGE_KIND_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="רגישות">
            <Select value={meta.sensitivity} onChange={(e) => setMeta({ ...meta, sensitivity: e.target.value })}>
              {Object.entries(SENSITIVITY_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="תגיות" hint="מופרדות בפסיק">
          <Input value={meta.tags} onChange={(e) => setMeta({ ...meta, tags: e.target.value })} />
        </Field>
        <ErrorBox error={act.error} />
        <Button variant="primary" type="submit" busy={act.busy}>
          העלה ועבד
        </Button>
      </form>
    </Modal>
  );
}

function NoteModal({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ title: "", content: "", kind: "decision", sensitivity: "internal", refresh_days: "" });
  const act = useAction();
  return (
    <Modal open={open} onClose={onClose} title="פריט ידע חדש">
      <form
        className="space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          const r = await act.run(() => post("/knowledge/items", { ...f, refresh_days: f.refresh_days ? Number(f.refresh_days) : null }));
          if (r) onDone();
        }}
      >
        <Field label="כותרת">
          <Input required minLength={2} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        </Field>
        <Field label="תוכן (Markdown)">
          <Textarea required minLength={2} rows={8} value={f.content} onChange={(e) => setF({ ...f, content: e.target.value })} />
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="סוג">
            <Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
              {Object.entries(KNOWLEDGE_KIND_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="רגישות">
            <Select value={f.sensitivity} onChange={(e) => setF({ ...f, sensitivity: e.target.value })}>
              {Object.entries(SENSITIVITY_HE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="רענון (ימים)">
            <Input type="number" min={1} value={f.refresh_days} onChange={(e) => setF({ ...f, refresh_days: e.target.value })} className="ltr" />
          </Field>
        </div>
        <ErrorBox error={act.error} />
        <Button variant="primary" type="submit" busy={act.busy}>
          שמור
        </Button>
      </form>
    </Modal>
  );
}
