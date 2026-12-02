"use client";

import { Fragment, type ReactNode } from "react";

/** Small, safe markdown renderer: builds React elements, never injects HTML. */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((https?:\/\/[^\s)]+)\))/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${keyBase}-${i++}`;
    if (tok.startsWith("**")) out.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={k}>{tok.slice(1, -1)}</code>);
    else {
      const label = tok.slice(1, tok.indexOf("]"));
      out.push(
        <a key={k} href={m[2]} target="_blank" rel="noopener noreferrer nofollow">
          {label}
        </a>,
      );
    }
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ text }: { text: string }) {
  const lines = (text || "").replace(/\r/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let table: string[][] | null = null;

  const flush = (k: number) => {
    if (list) {
      const items = list.items.map((it, j) => <li key={j}>{inline(it, `l${k}-${j}`)}</li>);
      blocks.push(list.ordered ? <ol key={`o${k}`}>{items}</ol> : <ul key={`u${k}`}>{items}</ul>);
      list = null;
    }
    if (table) {
      const [head, ...rows] = table.filter((r) => !r.every((c) => /^:?-{2,}:?$/.test(c.trim())));
      blocks.push(
        <div key={`t${k}`} className="overflow-x-auto">
          <table>
            <thead>
              <tr>{head.map((c, j) => <th key={j}>{inline(c, `th${k}-${j}`)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri}>{r.map((c, j) => <td key={j}>{inline(c, `td${k}-${ri}-${j}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      table = null;
    }
  };

  lines.forEach((raw, k) => {
    const line = raw.trimEnd();
    const ul = /^\s*[-*]\s+(.*)$/.exec(line);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (line.trim().startsWith("|")) {
      if (list) flush(k);
      table ??= [];
      table.push(line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
      return;
    }
    if (ul || ol) {
      if (table) flush(k);
      const ordered = !!ol;
      if (list && list.ordered !== ordered) flush(k);
      list ??= { ordered, items: [] };
      list.items.push((ul ?? ol)![1]);
      return;
    }
    flush(k);
    if (!line.trim()) return;
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) {
      const lvl = Math.min(h[1].length, 3);
      const content = inline(h[2], `h${k}`);
      blocks.push(lvl === 1 ? <h1 key={k}>{content}</h1> : lvl === 2 ? <h2 key={k}>{content}</h2> : <h3 key={k}>{content}</h3>);
      return;
    }
    if (/^>\s?/.test(line)) {
      blocks.push(
        <p key={k} className="border-s-2 border-warning/60 ps-3 text-muted">
          {inline(line.replace(/^>\s?/, ""), `q${k}`)}
        </p>,
      );
      return;
    }
    blocks.push(<p key={k}>{inline(line, `p${k}`)}</p>);
  });
  flush(lines.length);
  return <div className="prose-nexus text-sm">{blocks.map((b, i) => <Fragment key={i}>{b}</Fragment>)}</div>;
}
