import { CJK } from "../../lib/language";
import React from "react";
import { Img } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";
import { highlight } from "./highlight";
import type {
  AppSpec, BeforeAfterContent, BrowserContent, ChatContent, ControlContent, DashboardContent, EditorContent, Layout, Rect, RepoContent,
  TerminalContent, WindowsContent,
} from "./types";

/**
 * Each template is a pure layout function plus a renderer that draws exactly what the layout says. Positions are
 * computed, not measured, so the camera can look at any moment of the timeline.
 */

export const UI = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
export const MONO = "'JetBrains Mono', Menlo, Consolas, 'DejaVu Sans Mono', monospace";
const INK = "#1C2027";
const MUTED = "#626B7A";
const LINE = "#DFE3EA";
const WIN: Rect = { x: 130, y: 70, w: 1660, h: 940 };
const BAR = 60;

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => 1 - Math.pow(1 - clamp01(v), 3);
const box = (r: Rect): React.CSSProperties => ({ position: "absolute", left: r.x, top: r.y, width: r.w, height: r.h, boxSizing: "border-box" });

export function wrap(text: string, chars: number): string[] {
  const out: string[] = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (const word of para.split(" ")) {
      if (line && line.length + 1 + word.length > chars) {
        out.push(line);
        line = word;
      } else line = line ? `${line} ${word}` : word;
    }
    out.push(line);
  }
  return out;
}

const Window: React.FC<{ title?: string; r?: Rect; dark?: boolean; children: React.ReactNode }> = ({ title, r = WIN, dark, children }) => (
  <div style={{ ...box(r), borderRadius: 18, overflow: "hidden", background: dark ? "#14171F" : "#FFFFFF", boxShadow: "0 30px 80px rgba(18,24,38,0.32)" }}>
    <div style={{ height: BAR, display: "flex", alignItems: "center", gap: 10, padding: "0 22px", background: dark ? "#20242F" : "#F1F3F6", borderBottom: `1px solid ${dark ? "#2C3140" : LINE}` }}>
      {["#FF5F56", "#FFBD2E", "#27C93F"].map((c) => <div key={c} style={{ width: 15, height: 15, borderRadius: 8, background: c }} />)}
      <div style={{ flex: 1, textAlign: "center", marginRight: 65, fontFamily: UI, fontSize: 22, fontWeight: 600, color: dark ? "#AEB6C6" : MUTED }}>{title}</div>
    </div>
    {children}
  </div>
);

const Caret: React.FC<{ t: number; h: number; color?: string }> = ({ t, h, color = INK }) => (
  <span style={{ display: "inline-block", width: 3, height: h, marginLeft: 3, verticalAlign: "text-bottom", background: color, opacity: Math.floor(t * 2) % 2 ? 0.15 : 1 }} />
);

// ------------------------------------------------------------------ chat

const CH = { size: 32, lh: 47, chars: 62, pad: 24, gap: 30, w: 1120, composer: 104 };
const chatSeconds = (m: ChatContent["messages"][number]) => m.seconds ?? Math.min(4, m.text.length / 70);

function chatRows(c: ChatContent, t: number) {
  let y = WIN.y + BAR + 36;
  const rows = c.messages.map((m) => {
    const all = wrap(m.text, CH.chars);
    // A user message is typed in the composer first and lands whole; an assistant message streams in.
    const chars = m.role === "user" ? (t >= m.at ? m.text.length : 0) : Math.floor(clamp01((t - m.at) / chatSeconds(m)) * m.text.length);
    let left = chars;
    const shown = all.map((l) => { const s = l.slice(0, Math.max(0, left)); left -= l.length + 1; return s; });
    const lines = Math.max(1, shown.filter(Boolean).length);
    const open = ease((t - m.at) / 0.3);
    const w = m.role === "user" ? Math.min(CH.w, Math.max(...all.map((l) => l.length)) * CH.size * 0.56 + CH.pad * 2) : CH.w;
    const h = lines * CH.lh + CH.pad * 2;
    const row = { m, shown: shown.slice(0, lines), open, done: chars >= m.text.length, r: { x: m.role === "user" ? WIN.x + WIN.w - 70 - w : WIN.x + 70, y, w, h } };
    if (t >= m.at) y += (h + CH.gap) * open;
    return row;
  });
  const scroll = Math.max(0, y - (WIN.y + WIN.h - CH.composer - 30));
  rows.forEach((row) => { row.r.y -= scroll; });
  return rows.filter((row) => t >= row.m.at);
}

const composer = (): Rect => ({ x: WIN.x + 70, y: WIN.y + WIN.h - CH.composer, w: WIN.w - 140, h: CH.composer - 26 });

function chatLayout(c: ChatContent, t: number): Layout {
  const targets: Record<string, Rect> = { composer: composer(), window: WIN };
  const rows = chatRows(c, t);
  rows.forEach((row) => { targets[`message:${c.messages.indexOf(row.m) + 1}`] = row.r; });
  const typing = c.messages.find((m) => m.role === "user" && t >= m.at - chatSeconds(m) && t < m.at);
  const cr = targets.composer;
  // Keep the start of the line in view until the caret has moved past it.
  const caret = typing ? Math.min(cr.w, clamp01((t - typing.at + chatSeconds(typing)) / chatSeconds(typing)) * typing.text.length * 16) : 0;
  const last = rows[rows.length - 1];
  return { targets, follow: typing ? { ...cr, x: cr.x + Math.max(0, caret - 900), w: 1000 } : last && { x: last.r.x, y: last.r.y + Math.max(0, last.r.h - 200), w: last.r.w, h: Math.min(200, last.r.h) } };
}

const Chat: React.FC<{ c: ChatContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const typing = c.messages.find((m) => m.role === "user" && t >= m.at - chatSeconds(m) && t < m.at);
  const cr = composer();
  return (
    <>
      <Window title={c.title ?? "Chat"}><span /></Window>
      <div style={{ ...box({ x: WIN.x, y: WIN.y + BAR, w: WIN.w, h: WIN.h - BAR - CH.composer }), overflow: "hidden" }}>
        {chatRows(c, t).map(({ m, shown, open, done, r }, i) => (
          <div key={i} style={{ ...box({ ...r, x: r.x - WIN.x, y: r.y - WIN.y - BAR }), padding: CH.pad, borderRadius: 22, fontFamily: UI, fontSize: CH.size, lineHeight: `${CH.lh}px`, color: INK, background: m.role === "user" ? `${accent}2E` : "#F3F5F8", opacity: open, transform: `translateY(${(1 - open) * 24}px)`, whiteSpace: "pre" }}>
            {shown.map((l, k) => <div key={k}>{l}{!done && k === shown.length - 1 && <Caret t={0} h={30} color={accent} />}</div>)}
          </div>
        ))}
      </div>
      <div style={{ ...box(cr), borderRadius: 20, border: `2px solid ${typing ? accent : LINE}`, background: "#FFFFFF", padding: "0 28px", display: "flex", alignItems: "center", fontFamily: UI, fontSize: 30, color: typing ? INK : "#9AA2B1", whiteSpace: "pre", overflow: "hidden" }}>
        {typing ? <>{typing.text.slice(0, Math.floor(clamp01((t - typing.at + chatSeconds(typing)) / chatSeconds(typing)) * typing.text.length)).slice(-88)}<Caret t={t} h={34} /></> : "Write a message"}
      </div>
    </>
  );
};

// ------------------------------------------------------------------ editor

const ED = { side: 330, tab: 58, size: 29, lh: 45, gutter: 78, top: 20 };
const codeX = (c: EditorContent) => WIN.x + (c.files?.length ? ED.side : 0);
const codeY = WIN.y + BAR + ED.tab + ED.top;

function typedChars(c: EditorContent, t: number) {
  const lines = c.code.split("\n");
  if (!c.type) return lines.map((l) => l.length);
  const { from, to, at, seconds } = c.type;
  let left = Math.floor(clamp01((t - at) / seconds) * lines.slice(from - 1, to).reduce((s, l) => s + l.length + 1, 0));
  return lines.map((l, i) => {
    if (i < from - 1 || i > to - 1) return l.length;
    const n = Math.min(l.length, Math.max(-1, left));
    left -= l.length + 1;
    return left + l.length + 1 <= 0 && n <= 0 ? (i === from - 1 && t >= at ? 0 : -1) : n;
  });
}

function editorLayout(c: EditorContent, t: number): Layout {
  const lines = c.code.split("\n");
  const x = codeX(c);
  const targets: Record<string, Rect> = { window: WIN };
  lines.forEach((l, i) => { targets[`line:${i + 1}`] = { x: x + ED.gutter - 10, y: codeY + i * ED.lh, w: Math.max(200, l.length * ED.size * 0.602 + 20), h: ED.lh }; });
  c.files?.forEach((f, i) => { targets[`file:${f}`] = { x: WIN.x + 12, y: codeY - 14 + i * 50, w: ED.side - 24, h: 46 }; });
  if (!c.type || t < c.type.at - 0.3 || t > c.type.at + c.type.seconds + 0.8) return { targets };
  const shown = typedChars(c, t);
  let row = c.type.from - 1;
  for (let i = row; i < c.type.to; i++) if (shown[i] >= 0) row = i;
  return { targets, follow: { x: x + ED.gutter + Math.max(0, shown[row]) * ED.size * 0.602 - 330, y: codeY + row * ED.lh - 120, w: 760, h: 300 } };
}

const Editor: React.FC<{ c: EditorContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const tokens = highlight(c.code, c.language);
  const shown = typedChars(c, t);
  const typing = c.type && t >= c.type.at && t < c.type.at + c.type.seconds;
  let caretRow = -1;
  if (typing) shown.forEach((n, i) => { if (i >= c.type!.from - 1 && i < c.type!.to && n >= 0) caretRow = i; });
  return (
    <>
      <Window title={c.file}><span /></Window>
      {c.files && c.files.length > 0 && (
        <div style={{ ...box({ x: WIN.x, y: WIN.y + BAR, w: ED.side, h: WIN.h - BAR }), background: "#F6F7F9", borderRight: `1px solid ${LINE}`, borderBottomLeftRadius: 18 }} />
      )}
      {c.files?.map((f, i) => (
        <div key={f} style={{ ...box({ x: WIN.x + 12, y: codeY - 14 + i * 50, w: ED.side - 24, h: 46 }), borderRadius: 10, padding: "0 16px", lineHeight: "46px", fontFamily: UI, fontSize: 24, fontWeight: f === c.file ? 700 : 500, color: INK, background: f === c.file ? `${accent}2B` : "transparent", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{f}</div>
      ))}
      <div style={{ ...box({ x: codeX(c), y: WIN.y + BAR, w: 420, h: ED.tab }), borderBottom: `4px solid ${accent}`, lineHeight: `${ED.tab}px`, paddingLeft: 28, fontFamily: UI, fontSize: 24, fontWeight: 600, color: INK, whiteSpace: "nowrap", overflow: "hidden" }}>{c.file}</div>
      {tokens.map((line, i) => {
        let left = shown[i];
        if (left < 0) return null;
        return (
          <div key={i} style={{ ...box({ x: codeX(c), y: codeY + i * ED.lh, w: WIN.x + WIN.w - codeX(c), h: ED.lh }), lineHeight: `${ED.lh}px`, fontFamily: MONO, fontSize: ED.size, whiteSpace: "pre", overflow: "hidden", background: i === caretRow ? "#F3F6FB" : "transparent" }}>
            <span style={{ display: "inline-block", width: ED.gutter - 24, marginRight: 24, textAlign: "right", color: "#A7AFBD" }}>{i + 1}</span>
            {line.map((tok, k) => { const s = tok.content.slice(0, Math.max(0, left)); left -= tok.content.length; return <span key={k} style={{ color: tok.color ?? INK }}>{s}</span>; })}
            {i === caretRow && <Caret t={0} h={34} color={accent} />}
          </div>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ terminal

const TM = { size: 32, lh: 50, pad: 40 };
const lineSeconds = (l: TerminalContent["lines"][number]) => l.seconds ?? (l.kind === "cmd" ? l.text.length * 0.045 : 0.15);
const termPrompt = (c: TerminalContent) => `${c.prompt ?? "$"} `;

function terminalRows(c: TerminalContent, t: number) {
  const started = c.lines.filter((l) => t >= l.at);
  const fit = Math.floor((WIN.h - BAR - TM.pad * 2) / TM.lh);
  const over = started.length - fit;
  const newest = started[started.length - 1];
  const scroll = over > 0 ? (over - 1 + ease((t - newest.at) / 0.2)) * TM.lh : 0;
  return started.map((l, i) => ({ l, n: c.lines.indexOf(l) + 1, y: WIN.y + BAR + TM.pad + i * TM.lh - scroll, chars: l.kind === "cmd" ? Math.floor(clamp01((t - l.at) / lineSeconds(l)) * l.text.length) : l.text.length }));
}

function terminalLayout(c: TerminalContent, t: number): Layout {
  const targets: Record<string, Rect> = { window: WIN };
  const rows = terminalRows(c, t);
  rows.forEach(({ l, n, y }) => { targets[`line:${n}`] = { x: WIN.x + TM.pad - 12, y, w: (l.text.length + (l.kind === "cmd" ? termPrompt(c).length : 0)) * TM.size * 0.602 + 28, h: TM.lh }; });
  const last = rows[rows.length - 1];
  if (!last) return { targets };
  const cx = WIN.x + TM.pad + (last.l.kind === "cmd" ? last.chars : 12) * TM.size * 0.602;
  return { targets, follow: { x: Math.max(WIN.x, cx - 380), y: last.y - 190, w: 860, h: 300 } };
}

const Terminal: React.FC<{ c: TerminalContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const rows = terminalRows(c, t);
  const newest = rows[rows.length - 1];
  return (
    <>
      <Window title={c.title ?? "Terminal"} dark><span /></Window>
      <div style={{ ...box({ x: WIN.x, y: WIN.y + BAR, w: WIN.w, h: WIN.h - BAR }), overflow: "hidden" }}>
        {rows.map(({ l, n, y, chars }) => (
          <div key={n} style={{ position: "absolute", left: TM.pad, top: y - WIN.y - BAR, height: TM.lh, lineHeight: `${TM.lh}px`, fontFamily: MONO, fontSize: TM.size, whiteSpace: "pre", color: l.kind === "cmd" ? "#FFFFFF" : "#B4BDCC", opacity: l.kind === "cmd" ? 1 : ease((t - l.at) / 0.15) }}>
            {l.kind === "cmd" && <span style={{ color: accent, fontWeight: 700 }}>{termPrompt(c)}</span>}
            {l.text.slice(0, chars)}
            {newest.n === n && <Caret t={l.kind === "cmd" && chars < l.text.length ? 0 : t} h={36} color="#FFFFFF" />}
          </div>
        ))}
      </div>
    </>
  );
};

// ------------------------------------------------------------------ browser

const ADDR: Rect = { x: WIN.x + 300, y: WIN.y + 62, w: 1060, h: 54 };
const PAGE: Rect = { x: WIN.x, y: WIN.y + 126, w: WIN.w, h: WIN.h - 126 };

function browserLayout(c: BrowserContent, t: number): Layout {
  const targets: Record<string, Rect> = { window: WIN, address: ADDR, page: PAGE };
  Object.entries(c.regions ?? {}).forEach(([k, r]) => { targets[k] = { x: PAGE.x + r.x * PAGE.w, y: PAGE.y + r.y * PAGE.h, w: r.w * PAGE.w, h: r.h * PAGE.h }; });
  return { targets, follow: c.typeAt !== undefined && t >= c.typeAt && t < c.typeAt + 1.2 ? ADDR : undefined };
}

const Browser: React.FC<{ c: BrowserContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const p = c.typeAt === undefined ? 1 : clamp01((t - c.typeAt) / 1.1);
  const loaded = c.typeAt === undefined ? 1 : ease((t - c.typeAt - 1.3) / 0.35);
  return (
    <>
      <Window title={c.title ?? ""}><span /></Window>
      <div style={{ ...box({ x: WIN.x, y: WIN.y + BAR, w: WIN.w, h: 66 }), background: "#F1F3F6", borderBottom: `1px solid ${LINE}` }} />
      <div style={{ ...box(ADDR), borderRadius: 27, border: `2px solid ${p < 1 ? accent : LINE}`, background: "#FFFFFF", padding: "0 26px", lineHeight: "50px", fontFamily: UI, fontSize: 25, color: INK, whiteSpace: "pre", overflow: "hidden", textOverflow: "ellipsis" }}>
        {c.url.slice(0, Math.ceil(p * c.url.length))}{p < 1 && <Caret t={0} h={30} />}
      </div>
      <div style={{ ...box(PAGE), overflow: "hidden", borderRadius: "0 0 18px 18px", background: "#FFFFFF" }}>
        <Img src={resolveAsset(c.image)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: "top", opacity: loaded }} />
      </div>
    </>
  );
};

// ------------------------------------------------------------------ repository page

const RP = { x: WIN.x + 60, w: 1060, top: WIN.y + BAR + 236, row: 56 };
const rowsShown = (c: RepoContent) => c.files.slice(0, c.readme?.length ? 6 : 11);
const readmeRect = (c: RepoContent): Rect => { const y = RP.top + 58 + rowsShown(c).length * RP.row + 28; return { x: RP.x, y, w: RP.w, h: WIN.y + WIN.h - 28 - y }; };

function repoLayout(c: RepoContent): Layout {
  const targets: Record<string, Rect> = {
    window: WIN,
    repo: { x: RP.x - 10, y: WIN.y + BAR + 28, w: (c.owner.length + c.repo.length + 3) * 22 + 30, h: 60 },
    description: { x: RP.x - 10, y: WIN.y + BAR + 92, w: 1200, h: 50 },
    stars: { x: WIN.x + WIN.w - 270, y: WIN.y + BAR + 30, w: 210, h: 56 },
    code_button: { x: RP.x + RP.w - 150, y: WIN.y + BAR + 164, w: 150, h: 54 },
    files: { x: RP.x, y: RP.top, w: RP.w, h: 58 + rowsShown(c).length * RP.row },
  };
  rowsShown(c).forEach((f, i) => { targets[`file:${f.name}`] = { x: RP.x, y: RP.top + 58 + i * RP.row, w: RP.w, h: RP.row }; });
  if (c.readme?.length) targets.readme = readmeRect(c);
  return { targets };
}

const Repo: React.FC<{ c: RepoContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const { targets: g } = repoLayout(c);
  const text: React.CSSProperties = { fontFamily: UI, color: INK, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" };
  return (
    <>
      <Window title={`${c.owner}/${c.repo}`}><span /></Window>
      <div style={{ ...box(g.repo), ...text, overflow: "visible", fontSize: 40, lineHeight: "60px", padding: "0 10px" }}><span style={{ color: MUTED }}>{c.owner} / </span><b>{c.repo}</b></div>
      <div style={{ ...box(g.description), ...text, fontSize: 27, lineHeight: "50px", padding: "0 10px", color: MUTED }}>{c.description}</div>
      {c.stars && <div style={{ ...box(g.stars), ...text, borderRadius: 12, border: `2px solid ${LINE}`, textAlign: "center", fontSize: 26, fontWeight: 700, lineHeight: "52px" }}>★ {c.stars}</div>}
      <div style={{ ...box({ x: RP.x, y: WIN.y + BAR + 164, w: 180, h: 54 }), ...text, borderRadius: 12, border: `2px solid ${LINE}`, textAlign: "center", fontSize: 25, fontWeight: 600, lineHeight: "50px" }}>{c.branch ?? "main"}</div>
      <div style={{ ...box(g.code_button), ...text, borderRadius: 12, background: accent, color: "#FFFFFF", textAlign: "center", fontSize: 26, fontWeight: 700, lineHeight: "54px" }}>Code</div>
      <div style={{ ...box(g.files), borderRadius: 14, border: `2px solid ${LINE}`, overflow: "hidden" }}><div style={{ height: 58, background: "#F6F7F9", borderBottom: `2px solid ${LINE}` }} /></div>
      {rowsShown(c).map((f, i) => {
        const open = ease((t - i * 0.07) / 0.25);
        return (
          <div key={f.name} style={{ ...box(g[`file:${f.name}`]), ...text, display: "flex", alignItems: "center", gap: 20, padding: "0 24px", fontSize: 27, opacity: open, borderBottom: i < rowsShown(c).length - 1 ? `1px solid ${LINE}` : undefined }}>
            <div style={{ width: 28, height: f.dir ? 22 : 28, borderRadius: 4, background: f.dir ? accent : "transparent", border: f.dir ? "none" : `3px solid ${MUTED}`, boxSizing: "border-box" }} />
            <span style={{ width: 380, fontWeight: 600 }}>{f.name}</span><span style={{ color: MUTED }}>{f.note}</span>
          </div>
        );
      })}
      {g.readme && (
        <div style={{ ...box(g.readme), borderRadius: 14, border: `2px solid ${LINE}`, padding: "22px 32px", overflow: "hidden", fontFamily: UI, color: INK, fontSize: 27, lineHeight: 1.5 }}>
          {c.readme!.map((l, i) => <div key={i} style={i === 0 ? { fontSize: 36, fontWeight: 800 } : undefined}>{l}</div>)}
        </div>
      )}
      <div style={{ ...box({ x: RP.x + RP.w + 50, y: RP.top, w: 380, h: 200 }), ...text, whiteSpace: "normal", fontSize: 25, lineHeight: 1.45, color: MUTED }}><b style={{ color: INK }}>About</b><br />{c.description}</div>
    </>
  );
};

// ------------------------------------------------------------------ dashboard

function dashboardLayout(c: DashboardContent): Layout {
  const targets: Record<string, Rect> = { window: WIN };
  const n = c.tiles.length;
  const w = (WIN.w - 120 - (n - 1) * 28) / n;
  c.tiles.forEach((_, i) => { targets[`tile:${i + 1}`] = { x: WIN.x + 60 + i * (w + 28), y: WIN.y + BAR + 110, w, h: 210 }; });
  if (c.bars?.length) {
    const r = { x: WIN.x + 60, y: WIN.y + BAR + 350, w: WIN.w - 120, h: WIN.h - BAR - 390 };
    targets.bars = r;
    const step = (r.w - 80) / c.bars.length;
    const max = Math.max(...c.bars.map((b) => b.value)) || 1;
    c.bars.forEach((b, i) => { const h = (b.value / max) * (r.h - 190); targets[`bar:${i + 1}`] = { x: r.x + 40 + i * step + step * 0.18, y: r.y + r.h - 60 - h, w: step * 0.64, h: Math.max(4, h) }; });
  }
  return { targets };
}

const Dashboard: React.FC<{ c: DashboardContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const { targets: g } = dashboardLayout(c);
  return (
    <>
      <Window title={c.title}><span /></Window>
      <div style={{ ...box({ x: WIN.x + 60, y: WIN.y + BAR + 30, w: 1200, h: 60 }), fontFamily: UI, fontSize: 42, fontWeight: 800, color: INK }}>{c.title}</div>
      {c.tiles.map((tile, i) => {
        const open = ease((t - (tile.at ?? i * 0.25 - 0.4)) / 0.4);
        return (
          <div key={i} style={{ ...box(g[`tile:${i + 1}`]), borderRadius: 18, background: "#F3F5F8", padding: "28px 32px", fontFamily: UI, opacity: open, transform: `translateY(${(1 - open) * 30}px)` }}>
            <div style={{ fontSize: 27, color: MUTED, fontWeight: 600 }}>{tile.label}</div>
            <div style={{ fontSize: 72, fontWeight: 800, color: INK, marginTop: 14, whiteSpace: "nowrap" }}>{tile.value}</div>
          </div>
        );
      })}
      {g.bars && <div style={{ ...box(g.bars), borderRadius: 18, border: `2px solid ${LINE}`, padding: "20px 32px", fontFamily: UI, fontSize: 28, fontWeight: 700, color: INK }}>{c.barsTitle}</div>}
      {c.bars?.map((b, i) => {
        const r = g[`bar:${i + 1}`];
        const p = ease((t - (b.at ?? 0.3 + i * 0.2)) / 0.6);
        return (
          <React.Fragment key={i}>
            <div style={{ ...box({ ...r, y: r.y + r.h * (1 - p), h: r.h * p }), background: accent, borderRadius: "10px 10px 0 0" }} />
            <div style={{ ...box({ x: r.x - 60, y: r.y + r.h * (1 - p) - 44, w: r.w + 120, h: 40 }), textAlign: "center", fontFamily: UI, fontSize: 28, fontWeight: 700, color: INK, opacity: p }}>{b.value}</div>
            <div style={{ ...box({ x: r.x - 60, y: r.y + r.h + 10, w: r.w + 120, h: 40 }), textAlign: "center", fontFamily: UI, fontSize: 25, color: MUTED }}>{b.label}</div>
          </React.Fragment>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ floating windows, single control, before and after

const windowRect = (w: WindowsContent["windows"][number]): Rect => ({ x: w.x * 1920, y: w.y * 1080, w: w.w * 1920, h: w.h * 1080 });

function windowsLayout(c: WindowsContent): Layout {
  return { targets: Object.fromEntries(c.windows.map((w, i) => [`window:${i + 1}`, windowRect(w)])) };
}

const Windows: React.FC<{ c: WindowsContent; t: number }> = ({ c, t }) => (
  <>
    {c.windows.map((w, i) => {
      const open = ease((t - w.at) / 0.45);
      if (t < w.at) return null;
      return (
        <div key={i} style={{ position: "absolute", inset: 0, opacity: open, transform: `translateY(${(1 - open) * 70 + Math.sin(t * 0.9 + i) * 5}px)` }}>
          <Window title={w.title} r={windowRect(w)}>
            {w.image ? <Img src={resolveAsset(w.image)} style={{ width: "100%", height: `calc(100% - ${BAR}px)`, objectFit: "cover", objectPosition: "top" }} />
              : <div style={{ padding: 32, fontFamily: UI, fontSize: 32, lineHeight: 1.45, color: INK }}>{w.lines?.map((l, k) => <div key={k}>{l}</div>)}</div>}
          </Window>
        </div>
      );
    })}
  </>
);

const CONTROL: Rect = { x: 560, y: 430, w: 800, h: 220 };
const TOGGLE: Rect = { x: 1060, y: 492, w: 176, h: 96 }; // the label ends to its left

const Control: React.FC<{ c: ControlContent; t: number; accent: string }> = ({ c, t, accent }) => {
  const on = ease((t - c.at) / 0.25);
  const typed = (c.value ?? "").slice(0, Math.floor(clamp01((t - c.at) / Math.max(0.4, (c.value ?? "").length * 0.06)) * (c.value ?? "").length));
  return (
    <div style={{ ...box(CONTROL), display: "flex", alignItems: "center", justifyContent: "center", gap: 48, fontFamily: UI, color: "#FFFFFF", fontSize: 54, fontWeight: 700, whiteSpace: "nowrap" }}>
      {c.control === "toggle" && (
        <><div style={{ position: "absolute", right: CONTROL.x + CONTROL.w - TOGGLE.x + 48, top: 0, lineHeight: `${CONTROL.h}px` }}>{c.label}</div><div style={{ position: "absolute", left: TOGGLE.x - CONTROL.x, top: TOGGLE.y - CONTROL.y, width: TOGGLE.w, height: TOGGLE.h, borderRadius: 48, background: on > 0.5 ? accent : "#4A5060" }}><div style={{ position: "absolute", top: 10, left: 10 + on * 80, width: 76, height: 76, borderRadius: 38, background: "#FFFFFF" }} /></div></>
      )}
      {c.control === "button" && <div style={{ padding: "36px 90px", borderRadius: 28, background: accent, transform: `scale(${1 - 0.06 * Math.sin(Math.PI * clamp01((t - c.at) / 0.3))})` }}>{c.label}</div>}
      {c.control === "field" && (
        <div style={{ width: "100%" }}><div style={{ fontSize: 34, color: "#AEB6C6", marginBottom: 18 }}>{c.label}</div><div style={{ height: 116, borderRadius: 22, border: `4px solid ${t >= c.at ? accent : "#4A5060"}`, padding: "0 36px", lineHeight: "106px", whiteSpace: "pre", overflow: "hidden" }}>{typed}{t >= c.at && <Caret t={t} h={56} color="#FFFFFF" />}</div></div>
      )}
    </div>
  );
};

const FULL: Rect = { x: 0, y: 0, w: 1920, h: 1080 };

const BeforeAfter: React.FC<{ c: BeforeAfterContent; t: number }> = ({ c, t }) => {
  const x = 100 - 50 * ease((t - c.at) / (c.seconds ?? 1.2));
  const tag = (text: string, side: "left" | "right") => <div style={{ position: "absolute", top: 50, [side]: 50, padding: "14px 30px", borderRadius: 12, background: "rgba(16,18,23,0.86)", color: "#FFFFFF", fontFamily: UI, fontSize: 38, fontWeight: 800 }}>{text}</div>;
  const img: React.CSSProperties = { position: "absolute", width: 1920, height: 1080, objectFit: "cover", left: 0, top: 0 };
  return (
    <div style={{ ...box(FULL), overflow: "hidden" }}>
      <Img src={resolveAsset(c.before)} style={img} />
      {tag(c.beforeLabel ?? "Before", "left")}
      <div style={{ position: "absolute", inset: 0, clipPath: `inset(0 0 0 ${x}%)` }}><Img src={resolveAsset(c.after)} style={img} />{tag(c.afterLabel ?? "After", "right")}</div>
      <div style={{ position: "absolute", top: 0, bottom: 0, left: `${x}%`, width: 8, marginLeft: -4, background: "#FFFFFF", boxShadow: "0 0 20px rgba(0,0,0,0.4)" }} />
    </div>
  );
};

// ------------------------------------------------------------------ dispatch

export function layoutOf(app: AppSpec, t: number): Layout {
  switch (app.template) {
    case "chat": return chatLayout(app.content, t);
    case "editor": return editorLayout(app.content, t);
    case "terminal": return terminalLayout(app.content, t);
    case "browser": return browserLayout(app.content, t);
    case "repo": return repoLayout(app.content);
    case "dashboard": return dashboardLayout(app.content);
    case "windows": return windowsLayout(app.content);
    case "control": return { targets: { control: app.content.control === "toggle" ? TOGGLE : CONTROL } };
    case "before_after": return { targets: { before: { ...FULL, w: 960 }, after: { ...FULL, x: 960, w: 960 } } };
  }
}

export const Template: React.FC<{ app: AppSpec; t: number; accent: string }> = ({ app, t, accent }) => {
  switch (app.template) {
    case "chat": return <Chat c={app.content} t={t} accent={accent} />;
    case "editor": return <Editor c={app.content} t={t} accent={accent} />;
    case "terminal": return <Terminal c={app.content} t={t} accent={accent} />;
    case "browser": return <Browser c={app.content} t={t} accent={accent} />;
    case "repo": return <Repo c={app.content} t={t} accent={accent} />;
    case "dashboard": return <Dashboard c={app.content} t={t} accent={accent} />;
    case "windows": return <Windows c={app.content} t={t} />;
    case "control": return <Control c={app.content} t={t} accent={accent} />;
    case "before_after": return <BeforeAfter c={app.content} t={t} />;
  }
};
