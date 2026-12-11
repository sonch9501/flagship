// Minimal, safe Markdown renderer. Builds React elements (never innerHTML), so imported text cannot inject markup.
import { Fragment, type ReactNode } from "react";

function inline(s: string, key = 0): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|(\[[^\]]+\]\((https?:\/\/[^)\s]+)\))|(https?:\/\/[^\s<]+)/g;
  let last = 0, m: RegExpExecArray | null, k = key;
  while ((m = re.exec(s))) {
    if (m.index > last) out.push(s.slice(last, m.index));
    const t = m[0];
    if (m[1]) out.push(<code key={k++}>{t.slice(1, -1)}</code>);
    else if (m[2]) out.push(<strong key={k++}>{inline(t.slice(2, -2), k * 100)}</strong>);
    else if (m[3]) out.push(<em key={k++}>{t.slice(1, -1)}</em>);
    else if (m[4]) out.push(<a key={k++} href={m[5]} target="_blank" rel="noreferrer noopener">{t.slice(1, t.indexOf("]"))}</a>);
    else if (m[6]) out.push(<a key={k++} href={t} target="_blank" rel="noreferrer noopener">{t}</a>);
    last = m.index + t.length;
  }
  if (last < s.length) out.push(s.slice(last));
  return out;
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0, k = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) {
      const buf: string[] = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++; blocks.push(<pre key={k++}><code>{buf.join("\n")}</code></pre>); continue;
    }
    const h = l.match(/^(#{1,4})\s+(.*)$/);
    if (h) { const T = (`h${h[1].length + 1}`) as "h2"; blocks.push(<T key={k++}>{inline(h[2])}</T>); i++; continue; }
    if (/^\s*([-*+]|\d+\.)\s+/.test(l)) {
      const ordered = /^\s*\d+\./.test(l); const items: ReactNode[] = [];
      while (i < lines.length && /^\s*([-*+]|\d+\.)\s+/.test(lines[i])) {
        const raw = lines[i].replace(/^\s*([-*+]|\d+\.)\s+/, "");
        const task = raw.match(/^\[( |x)\]\s+(.*)$/i);
        items.push(<li key={i} className={task ? "task" : undefined}>{task && <input type="checkbox" checked={task[1] !== " "} readOnly />}{inline(task ? task[2] : raw)}</li>);
        i++;
      }
      blocks.push(ordered ? <ol key={k++}>{items}</ol> : <ul key={k++}>{items}</ul>); continue;
    }
    if (/^>\s?/.test(l)) {
      const buf: string[] = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ""));
      blocks.push(<blockquote key={k++}>{inline(buf.join(" "))}</blockquote>); continue;
    }
    if (/^(-{3,}|\*{3,})$/.test(l.trim())) { blocks.push(<hr key={k++} />); i++; continue; }
    if (!l.trim()) { i++; continue; }
    const buf: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|>|\s*([-*+]|\d+\.)\s)/.test(lines[i])) buf.push(lines[i++]);
    blocks.push(<p key={k++}>{buf.map((b, j) => <Fragment key={j}>{j > 0 && <br />}{inline(b)}</Fragment>)}</p>);
  }
  return <div className="md">{blocks}</div>;
}

/** Render \u0002…\u0003 highlight markers from the search API as <mark>. */
export function Highlight({ text }: { text: string }) {
  const parts = text.replace(/\u0003/g, "\u0002").split("\u0002");
  return <>{parts.map((p, i) => (i % 2 ? <mark key={i}>{p}</mark> : <Fragment key={i}>{p}</Fragment>))}</>;
}
