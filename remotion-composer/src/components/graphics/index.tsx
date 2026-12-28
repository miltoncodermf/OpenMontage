import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { emWidth, useWords } from "../../lib/language";
import { SourceLabel } from "../evidence";
import type { BarChartContent, BigNumberContent, CauseChainContent, ChapterContent, ClaimContent, ClaimStatus, GraphicSpec, LineChartContent, RoadmapContent, ScaleContent, StatusBoardContent } from "./types";
import { Agenda } from "./Agenda";
import { Brain } from "./Brain";
import { Cards } from "./Cards";
import { Credits } from "./Credits";
import { Endings } from "./Endings";
import { Feed } from "./Feed";
import { Globe } from "./Globe";
import { OceanSection } from "./OceanSection";
import { BODY, INK, MUTED, Paper, type Skin, Title, useScene } from "./scene";
import { Print } from "./Print";
import { Stairs } from "./Stairs";
import { StarScene } from "./StarSignal";
import { Voices } from "./Voices";
import { Wall } from "./Wall";
import { WordTest } from "./WordTest";
import { toneColour, WorldMap } from "./WorldMap";

export type { GraphicSpec } from "./types";

const LineChart: React.FC<Skin & { content: LineChartContent }> = ({ content: c, accent, heading }) => {
  const { u, W, H, tall, go, drift } = useScene();
  const [L, R, T, B] = tall ? [140 * u, W - 235 * u, 440 * u, H - 600 * u] : [190 * u, W - 330 * u, 230 * u, H - 290 * u];
  const xs = c.series.flatMap((s) => s.points.map((p) => p[0]));
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  const X = (x: number) => L + ((x - x0) / (x1 - x0)) * (R - L);
  const Y = (y: number) => B - ((y - c.yMin) / (c.yMax - c.yMin)) * (B - T);
  // Names of lines that end close together are moved apart.
  const nudge: Record<string, number> = {};
  const ends = c.series.map((s) => ({ name: s.name, x: X(s.points[s.points.length - 1][0]), y: Y(s.points[s.points.length - 1][1]) })).sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => {
    const above = ends.slice(0, i).filter((o) => Math.abs(o.x - e.x) < 150 * u).map((o) => o.y + nudge[o.name] + 42 * u);
    nudge[e.name] = Math.max(0, ...above.map((y) => y - e.y));
  });
  const halo = { stroke: "#F3EFE6", strokeWidth: 10 * u, paintOrder: "stroke" } as const;
  const text = { fontFamily: BODY, fontSize: 30 * u, fill: MUTED } as const;
  return (
    <Paper accent={accent}>
      <Title text={c.title} heading={heading} />
      <svg width={W} height={H} style={{ position: "absolute", inset: 0, transform: `scale(${drift})`, transformOrigin: "50% 60%" }}>
        {c.yTicks.map((y) => (
          <g key={y}>
            <line x1={L} x2={R} y1={Y(y)} y2={Y(y)} stroke={INK} strokeOpacity={y === 0 ? 0.55 : 0.13} strokeWidth={(y === 0 ? 3 : 2) * u} />
            <text x={L - 22 * u} y={Y(y) + 11 * u} textAnchor="end" {...text}>{`${y > 0 && c.yMin < 0 ? "+" : ""}${y}${c.unit || ""}`}</text>
          </g>
        ))}
        {c.xTicks.map(([x, name]) => <text key={x} x={X(x)} y={B + 52 * u} textAnchor="middle" {...text}>{name}</text>)}
        {c.series.map((s) => {
          const p = interpolate(go(s.at, s.seconds), [0, 1], [0, 1]);
          const end = x0 + (Math.max(...s.points.map((q) => q[0])) - x0) * p;
          const pts: [number, number][] = [];
          for (let i = 0; i < s.points.length; i++) {
            const [x, y] = s.points[i];
            if (x <= end) pts.push([x, y]);
            else {
              if (i > 0) {
                const [a, b] = s.points[i - 1];
                pts.push([end, b + ((y - b) * (end - a)) / (x - a)]);
              }
              break;
            }
          }
          if (!pts.length || p === 0) return null;
          const colour = s.quiet ? "#8C93A0" : toneColour(s.tone, accent);
          const [hx, hy] = pts[pts.length - 1];
          return (
            <g key={s.name}>
              <polyline points={pts.map(([x, y]) => `${X(x)},${Y(y)}`).join(" ")} fill="none" stroke={colour} strokeWidth={(s.quiet ? 6 : 11) * u} strokeLinejoin="round" strokeLinecap="round" />
              <circle cx={X(hx)} cy={Y(hy)} r={(s.quiet ? 9 : 15) * u} fill={colour} />
              <text x={X(hx) + 28 * u} y={Y(hy) + 12 * u + nudge[s.name] * p} fontFamily={BODY} fontWeight={800} fontSize={36 * u} fill={s.quiet ? MUTED : INK}>{s.name}</text>
            </g>
          );
        })}
        {c.threshold && (
          <g opacity={go(c.threshold.at, 0.4)}>
            <line x1={L} x2={L + (R - L) * go(c.threshold.at, 0.8)} y1={Y(c.threshold.y)} y2={Y(c.threshold.y)} stroke={INK} strokeWidth={4 * u} strokeDasharray={`${16 * u} ${12 * u}`} />
            <text x={R - 14 * u} y={Y(c.threshold.y) + 42 * u} textAnchor="end" {...text} {...halo} fill={INK} fontWeight={700}>{c.threshold.label}</text>
          </g>
        )}
        {(c.marks || []).map((m) => (
          <g key={m.label} opacity={go(m.at, 0.3)}>
            <circle cx={X(m.x)} cy={Y(m.y)} r={(16 + 14 * (1 - go(m.at, 0.6))) * u} fill="none" stroke={INK} strokeWidth={5 * u} />
            <text x={X(m.x)} y={Y(m.y) - 38 * u} textAnchor="middle" fontFamily={BODY} fontWeight={800} fontSize={40 * u} fill={INK} {...halo}>{m.label}</text>
          </g>
        ))}
      </svg>
    </Paper>
  );
};

const BarChart: React.FC<Skin & { content: BarChartContent }> = ({ content: c, accent, heading }) => {
  const { u, H, W, tall, go, drift } = useScene();
  const top = Math.max(...c.bars.map((b) => b.value));
  const n = c.bars.length;
  const few = !tall && n <= 3; // two or three bars get larger type and stand in the middle
  const row = tall ? Math.min(210 * u, (H - 930 * u) / n) : Math.min((few ? 190 : 150) * u, (H - 450 * u) / n);
  const bar = tall ? row * 0.42 : row * 0.62;
  const names = few ? Math.min(620, Math.max(300, 44 + 26.5 * Math.max(...c.bars.map((b) => b.label.length)))) : 400;
  const values = few ? 480 : 460;
  return (
    <Paper accent={accent}>
      <Title text={c.title} heading={heading} />
      <div style={{ position: "absolute", left: (tall ? 70 : 100) * u, right: (tall ? 40 : 100) * u, top: tall ? 420 * u : few ? 0.47 * H - (n * row) / 2 : 230 * u, transform: `scale(${drift})`, transformOrigin: "0 30%" }}>
        {c.bars.map((b) => {
          const p = go(b.at, 0.9);
          return (
            <div key={b.label} style={{ height: row, display: "flex", flexWrap: tall ? "wrap" : "nowrap", alignContent: "center", alignItems: "center", fontFamily: BODY, color: INK }}>
              <div style={{ width: tall ? "100%" : names * u, flexShrink: 0, paddingRight: tall ? 0 : 24 * u, boxSizing: "border-box", fontSize: (tall ? 42 : few ? 48 : 38) * u, marginBottom: tall ? 8 * u : 0, fontWeight: 600, lineHeight: 1.1, opacity: 0.35 + 0.65 * go(b.at, 0.3) }}>{b.label}</div>
              <div style={{ height: bar, width: ((W - (tall ? 370 : names + values) * u) * b.value * p) / top, background: toneColour(b.tone, accent), borderRadius: 8 * u }} />
              <div style={{ marginLeft: 22 * u, whiteSpace: "nowrap", fontSize: (few ? 58 : 46) * u, fontWeight: 800, fontVariantNumeric: "tabular-nums", opacity: go(b.at, 0.3) }}>{(b.value * p).toFixed(c.decimals ?? 0)}{c.unit}</div>
            </div>
          );
        })}
      </div>
    </Paper>
  );
};

const BigNumber: React.FC<Skin & { content: BigNumberContent }> = ({ content: c, accent, heading }) => {
  const { u, W, tall, go, count, drift } = useScene();
  const side = (tall ? 70 : 120) * u;
  const write = (n: number) => `${c.prefix || ""}${n.toLocaleString("en-US", { minimumFractionDigits: c.decimals ?? 0, maximumFractionDigits: c.decimals ?? 0 })}${c.suffix || ""}`;
  const [start, end] = [c.from ?? 0, c.value].map(write);
  const widest = emWidth(start) > emWidth(end) ? start : end; // a number that counts down is widest at its start
  return (
    <AbsoluteFill style={{ background: accent, overflow: "hidden" }}>
      <AbsoluteFill style={{ background: "linear-gradient(115deg, rgba(10,14,24,0.18), rgba(10,14,24,0.5))" }} />
      <AbsoluteFill style={{ justifyContent: "center", padding: `0 ${side}px ${(tall ? 330 : 70) * u}px`, transform: `scale(${drift})`, transformOrigin: "0 50%", color: "#FFFFFF" }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: tall ? Math.min(430 * u, ((W - 2 * side) * 0.95) / emWidth(widest)) : Math.min(430, 3000 / widest.length) * u, lineHeight: 0.95, letterSpacing: "-0.03em", whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums", opacity: go(c.at, 0.12) }}>
          {write(interpolate(count(c.at, c.seconds ?? 1.4), [0, 1], [c.from ?? 0, c.value]))}
        </div>
        <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 58 * u, lineHeight: 1.2, marginTop: 34 * u, maxWidth: 1500 * u, textWrap: "balance" }}>{c.label}</div>
        {c.compare && <div style={{ fontFamily: BODY, fontWeight: 600, fontSize: 46 * u, marginTop: 30 * u, opacity: go(c.compare.at), transform: `translateX(${(1 - go(c.compare.at)) * -40 * u}px)` }}>{c.compare.text}</div>}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Circles whose areas are in true proportion. */
const Scale: React.FC<Skin & { content: ScaleContent }> = ({ content: c, accent, heading }) => {
  const { u, pop, go, drift, W, tall } = useScene();
  const root = c.items.map((i) => Math.sqrt(i.value));
  const gap = 90 * u;
  const unit = Math.min((480 * u) / Math.max(...root), (W - 260 * u - gap * (root.length - 1)) / root.reduce((a, b) => a + Math.max(b, Math.max(...root) * 0.55), 0));
  return (
    <Paper accent={accent}>
      <Title text={c.title} heading={heading} />
      <div style={{ position: "absolute", left: 0, right: 0, top: 200 * u, bottom: (tall ? 700 : 235) * u, display: "flex", justifyContent: "center", alignItems: "flex-end", gap, transform: `scale(${drift})` }}>
        {c.items.map((item, i) => {
          const d = root[i] * unit;
          return (
            <div key={item.label} style={{ width: Math.max(d, Math.max(...root) * unit * 0.55), display: "flex", flexDirection: "column", alignItems: "center", fontFamily: BODY, color: INK, textAlign: "center" }}>
              <div style={{ width: d, height: d, borderRadius: "50%", background: toneColour(item.tone, accent), transform: `scale(${pop(item.at)})`, transformOrigin: "50% 100%" }} />
              <div style={{ opacity: go(item.at, 0.4), marginTop: 22 * u, fontSize: 48 * u, fontWeight: 800 }}>{item.value.toLocaleString("en-US")}{c.unit}</div>
              <div style={{ opacity: go(item.at, 0.4), fontSize: 34 * u, fontWeight: 600, color: MUTED }}>{item.label}</div>
            </div>
          );
        })}
      </div>
    </Paper>
  );
};

const Chapter: React.FC<Skin & { content: ChapterContent }> = ({ content: c, accent, heading }) => {
  const { u, go, drift, W, t, tall } = useScene();
  const wipe = go(0, 0.45);
  return (
    <AbsoluteFill style={{ background: "#12151C", overflow: "hidden" }}>
      <div style={{ position: "absolute", top: 0, bottom: 0, left: 0, width: W * 0.36 * (0.4 + 0.6 * wipe) + t * 14 * u, background: accent }} />
      <div style={{ position: "absolute", left: (tall ? 60 : 90) * u, top: 0, bottom: 0, display: "flex", alignItems: "center", fontFamily: heading, fontWeight: 800, fontSize: (tall ? 380 : 560) * u, lineHeight: 1, color: "#12151C", transform: `translateY(${(1 - wipe) * 160 * u}px) scale(${drift})` }}>{c.number}</div>
      <div style={{ position: "absolute", left: W * 0.42, right: 90 * u, top: 0, bottom: 0, display: "flex", flexDirection: "column", justifyContent: "center", transform: `translateX(${(1 - go(0.1)) * 90 * u}px)` }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (tall ? 78 : c.title.length > 26 ? 96 : 122) * u, lineHeight: 1.06, color: "#FFFFFF" }}>{c.title}</div>
        <div style={{ display: "flex", gap: 14 * u, marginTop: 54 * u }}>
          {Array.from({ length: c.total }, (_, i) => (
            <div key={i} style={{ flex: 1, maxWidth: 120 * u, height: 12 * u, borderRadius: 6 * u, background: "rgba(255,255,255,0.22)", overflow: "hidden" }}>
              <div style={{ width: `${(i + 1 < c.number ? 1 : i + 1 === c.number ? go(0.35, 0.7) : 0) * 100}%`, height: "100%", background: accent }} />
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Roadmap: React.FC<Skin & { content: RoadmapContent }> = ({ content: c, accent, heading }) => {
  const { u, W, H, go, pop, t, drift, tall } = useScene();
  const n = c.steps.length;
  const [L, R, Y] = [210 * u, W - 210 * u, 520 * u];
  const X = (i: number) => (n === 1 ? (L + R) / 2 : L + ((R - L) * i) / (n - 1));
  if (tall) {
    const [top, gap] = [470 * u, Math.min(210 * u, (H - 1080 * u) / Math.max(1, n - 1))];
    const y = (i: number) => top + gap * i;
    const head = y(Math.max(0, c.current - 2)) + (y(c.current - 1) - y(Math.max(0, c.current - 2))) * go(c.at, 0.9);
    return (
      <Paper accent={accent}>
        {c.title && <Title text={c.title} heading={heading} />}
        <div style={{ position: "absolute", left: 124 * u, width: 12 * u, top, height: y(n - 1) - top, borderRadius: 6 * u, background: "rgba(22,24,29,0.16)" }} />
        <div style={{ position: "absolute", left: 124 * u, width: 12 * u, top, height: head - top, borderRadius: 6 * u, background: accent }} />
        {c.steps.map((s, i) => {
          const now = i + 1 === c.current;
          const on = i + 1 < c.current ? 1 : now ? pop(c.at + 0.6) : 0;
          const size = (70 + (now ? 30 * on + 4 * Math.sin(t * 4) : 0)) * u;
          return (
            <React.Fragment key={s}>
              <div style={{ position: "absolute", left: 130 * u - size / 2, top: y(i) - size / 2, width: size, height: size, borderRadius: "50%", boxSizing: "border-box", background: on > 0.3 ? accent : "#FFFFFF", border: `${6 * u}px solid ${on > 0.3 ? accent : "#B9B6AD"}`, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: BODY, fontWeight: 800, fontSize: 34 * u, color: on > 0.3 ? "#FFFFFF" : MUTED }}>{i + 1}</div>
              <div style={{ position: "absolute", left: 220 * u, right: 60 * u, top: y(i), transform: "translateY(-50%)", fontFamily: BODY, fontSize: (now ? 58 : 48) * u, fontWeight: now ? 800 : 600, lineHeight: 1.2, color: now ? INK : MUTED }}>{s}</div>
            </React.Fragment>
          );
        })}
      </Paper>
    );
  }
  const from = X(Math.max(0, c.current - 2));
  const at = from + (X(c.current - 1) - from) * go(c.at, 0.9);
  return (
    <Paper accent={accent}>
      {c.title && <Title text={c.title} heading={heading} />}
      <div style={{ position: "absolute", left: 0, top: 0, width: W, height: H, transform: `scale(${drift})`, transformOrigin: `${X(c.current - 1)}px ${Y}px` }}>
      <div style={{ position: "absolute", left: L, width: R - L, top: Y - 6 * u, height: 12 * u, borderRadius: 6 * u, background: "rgba(22,24,29,0.16)" }} />
      <div style={{ position: "absolute", left: L, width: at - L, top: Y - 6 * u, height: 12 * u, borderRadius: 6 * u, background: accent }} />
      {c.steps.map((s, i) => {
        const done = i + 1 < c.current;
        const now = i + 1 === c.current;
        const on = done ? 1 : now ? pop(c.at + 0.6) : 0;
        const size = (62 + (now ? 34 * on : 0)) * u;
        return (
          <React.Fragment key={s}>
            {now && <div style={{ position: "absolute", left: X(i) - size, top: Y - size, width: 2 * size, height: 2 * size, borderRadius: "50%", background: accent, opacity: on * 0.25 * (0.6 + 0.4 * Math.sin(t * 4)) }} />}
            <div style={{ position: "absolute", left: X(i) - size / 2, top: Y - size / 2, width: size, height: size, borderRadius: "50%", background: on > 0.3 ? accent : "#FFFFFF", border: `${6 * u}px solid ${on > 0.3 ? accent : "#B9B6AD"}`, boxSizing: "border-box", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: BODY, fontWeight: 800, fontSize: size * 0.45, color: on > 0.3 ? "#FFFFFF" : MUTED }}>{done ? "✓" : i + 1}</div>
            <div style={{ position: "absolute", left: X(i) - (R - L) / n / 2, width: (R - L) / n, top: Y + 90 * u, textAlign: "center", fontFamily: BODY, fontSize: (now ? 48 : 38) * u, fontWeight: now ? 800 : 600, lineHeight: 1.2, color: now ? INK : MUTED }}>{s}</div>
          </React.Fragment>
        );
      })}
      </div>
    </Paper>
  );
};

const STATUS: Record<ClaimStatus, { colour: string; word: string; mark: string }> = {
  confirmed: { colour: "#14804A", word: "Confirmed", mark: "✓" },
  likely: { colour: "#1E63C4", word: "Likely", mark: "≈" },
  disputed: { colour: "#B35A00", word: "Disputed", mark: "?" },
  false: { colour: "#B3261E", word: "Not true", mark: "✕" },
};

const Claim: React.FC<Skin & { content: ClaimContent }> = ({ content: c, accent, heading }) => {
  const { u, go, pop, drift, tall } = useScene();
  const words = useWords();
  const s = STATUS[c.status];
  const p = go(c.at, 0.35);
  return (
    <Paper accent={accent}>
      <AbsoluteFill style={{ background: s.colour, clipPath: `inset(0 ${(1 - p) * 100}% 0 0)`, opacity: 0.13 }} />
      <AbsoluteFill style={{ padding: tall ? `0 ${70 * u}px ${330 * u}px` : `0 ${130 * u}px ${70 * u}px`, justifyContent: "center", transform: `scale(${drift})`, transformOrigin: "0 50%" }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (c.claim.length > 70 ? 78 : 100) * u, lineHeight: 1.12, color: INK }}>{c.claim}</div>
        <div style={{ display: "flex", flexDirection: tall ? "column" : "row", alignItems: tall ? "flex-start" : "center", gap: 30 * u, marginTop: 54 * u, minHeight: 130 * u, opacity: p, transform: `scale(${0.8 + 0.2 * pop(c.at)})`, transformOrigin: "0 50%" }}>
          <div style={{ background: s.colour, color: "#FFFFFF", borderRadius: 20 * u, padding: `${20 * u}px ${44 * u}px`, fontFamily: BODY, fontWeight: 800, fontSize: 66 * u, whiteSpace: "nowrap" }}>{s.mark} {words(s.word)}</div>
          {c.reason && <div style={{ fontFamily: BODY, fontWeight: 600, fontSize: 40 * u, lineHeight: 1.25, color: INK }}>{c.reason}</div>}
        </div>
      </AbsoluteFill>
    </Paper>
  );
};

const StatusBoard: React.FC<Skin & { content: StatusBoardContent }> = ({ content: c, accent, heading }) => {
  const { u, tall, go, drift } = useScene();
  const words = useWords();
  const columns = [
    { title: words("What we know"), mark: "✓", colour: "#14804A", items: c.known },
    { title: words("Not known yet"), mark: "?", colour: "#B35A00", items: c.unknown },
  ];
  return (
    <Paper accent={accent}>
      <div style={{ position: "absolute", left: (tall ? 60 : 100) * u, right: (tall ? 60 : 100) * u, top: (tall ? 200 : 70) * u, transform: `scale(${drift})`, transformOrigin: "50% 0" }}>
        <div style={{ display: "inline-block", background: INK, color: "#FFFFFF", borderRadius: 12 * u, padding: `${10 * u}px ${26 * u}px`, fontFamily: BODY, fontWeight: 700, fontSize: 36 * u }}>{words("As of ")}{c.asOf}</div>
        <div style={{ display: "flex", flexDirection: tall ? "column" : "row", gap: (tall ? 44 : 60) * u, marginTop: 36 * u }}>
          {columns.map((col) => (
            <div key={col.title} style={{ flex: 1, borderTop: `${10 * u}px solid ${col.colour}`, paddingTop: 22 * u }}>
              <div style={{ fontFamily: heading, fontWeight: 800, fontSize: 60 * u, color: col.colour, marginBottom: 18 * u }}>{col.title}</div>
              {col.items.map((item) => {
                const p = go(item.at, 0.4);
                return (
                  <div key={item.text} style={{ display: "flex", gap: 20 * u, marginBottom: 24 * u, opacity: p, transform: `translateX(${(1 - p) * -30 * u}px)`, fontFamily: BODY, fontWeight: 600, fontSize: 52 * u, lineHeight: 1.2, color: INK }}>
                    <span style={{ color: col.colour, fontWeight: 800 }}>{col.mark}</span><span>{item.text}</span>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </Paper>
  );
};

const CauseChain: React.FC<Skin & { content: CauseChainContent }> = ({ content: c, accent, heading }) => {
  const { u, W, H, t, tall, go, pop } = useScene();
  const n = c.steps.length;
  const gap = (tall ? 80 : 90) * u;
  const [top, bottom] = tall ? [440 * u, H - 640 * u] : [300 * u, H - 420 * u];
  const w = tall ? W - 300 * u : (W - 200 * u - gap * (n - 1)) / n;
  const h = tall ? Math.min(210 * u, (bottom - top - gap * (n - 1)) / n) : bottom - top;
  const box = (i: number) => (tall ? { x: 80 * u, y: top + i * (h + gap) } : { x: 100 * u + i * (w + gap), y: top });
  const loop = c.loopAt === undefined ? 0 : go(c.loopAt, 1);
  const [first, last] = [box(0), box(n - 1)];
  const path = tall
    ? `M ${last.x + w} ${last.y + h / 2} h ${90 * u} V ${first.y + h / 2} h ${-60 * u}`
    : `M ${last.x + w / 2} ${last.y + h} v ${80 * u} H ${first.x + w / 2} v ${-50 * u}`;
  const tip = tall ? `${first.x + w + 4 * u},${first.y + h / 2} ${first.x + w + 40 * u},${first.y + h / 2 - 26 * u} ${first.x + w + 40 * u},${first.y + h / 2 + 26 * u}`
    : `${first.x + w / 2},${first.y + h + 4 * u} ${first.x + w / 2 - 26 * u},${first.y + h + 40 * u} ${first.x + w / 2 + 26 * u},${first.y + h + 40 * u}`;
  // The step being explained is the last one that has appeared; with the loop closed, the light runs round it.
  const seen = c.steps.filter((s) => s.at <= t).length - 1;
  const lit = c.loopAt !== undefined && t > c.loopAt + 1 ? Math.floor((t - c.loopAt - 1) / 0.6) % n : seen;
  return (
    <Paper accent={accent}>
      {c.title && <Title text={c.title} heading={heading} />}
      <svg width={W} height={H} style={{ position: "absolute" }}>
        {c.steps.slice(1).map((s, i) => {
          const [a, p] = [box(i), go(s.at - 0.25, 0.35)];
          const [x, y] = tall ? [a.x + w / 2, a.y + h + gap / 2] : [a.x + w + gap / 2, a.y + h / 2];
          return <path key={s.text} d="M -26 -12 h 24 v -16 l 30 28 l -30 28 v -16 h -24 z" fill={accent} opacity={p} transform={`translate(${x} ${y}) rotate(${tall ? 90 : 0}) scale(${u * (0.6 + 0.6 * p)})`} />;
        })}
        {loop > 0 && <path d={path} pathLength={1} strokeDasharray="1" strokeDashoffset={1 - loop} fill="none" stroke={accent} strokeWidth={12 * u} strokeLinejoin="round" />}
        {loop > 0.95 && <polygon points={tip} fill={accent} />}
      </svg>
      {c.steps.map((s, i) => {
        const [b, on] = [box(i), i === lit];
        const p = go(s.at, 0.35);
        return (
          <div key={s.text} style={{ position: "absolute", left: b.x, top: b.y, width: w, height: h, boxSizing: "border-box", padding: 24 * u, borderRadius: 22 * u, opacity: p, transform: `scale(${0.85 + 0.15 * pop(s.at)})`, background: on ? accent : "#FFFFFF", border: `${5 * u}px solid ${accent}`, display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", fontFamily: heading, fontWeight: 800, fontSize: (tall ? 56 : n > 4 ? 42 : 50) * u, lineHeight: 1.15, color: on ? "#FFFFFF" : INK }}>{s.text}</div>
        );
      })}
    </Paper>
  );
};

const NEEDS_SOURCE = ["status_board", "cause_chain", "map", "globe", "ocean_section", "line_chart", "bar_chart", "big_number", "scale", "claim"];

export const GraphicScene: React.FC<{ graphic: GraphicSpec; accentColor: string; headingFont?: string }> = ({ graphic: g, accentColor: accent, headingFont }) => {
  const words = useWords();
  if (NEEDS_SOURCE.includes(g.template) && !g.source) throw new Error(`graphic_scene ${g.template}: needs a source line`);
  const skin = { accent, heading: headingFont || BODY };
  const scene =
    g.template === "map" ? <WorldMap content={g.content} accent={accent} />
    : g.template === "globe" ? <Globe content={g.content} accent={accent} />
    : g.template === "ocean_section" ? <OceanSection content={g.content} accent={accent} />
    : g.template === "line_chart" ? <LineChart content={g.content} {...skin} />
    : g.template === "bar_chart" ? <BarChart content={g.content} {...skin} />
    : g.template === "big_number" ? <BigNumber content={g.content} {...skin} />
    : g.template === "scale" ? <Scale content={g.content} {...skin} />
    : g.template === "chapter" ? <Chapter content={g.content} {...skin} />
    : g.template === "roadmap" ? <Roadmap content={g.content} {...skin} />
    : g.template === "agenda" ? <Agenda content={g.content} {...skin} />
    : g.template === "stairs" ? <Stairs content={g.content} {...skin} />
    : g.template === "status_board" ? <StatusBoard content={g.content} {...skin} />
    : g.template === "cause_chain" ? <CauseChain content={g.content} {...skin} />
    : g.template === "cards" ? <Cards content={g.content} {...skin} />
    : g.template === "print" ? <Print content={g.content} {...skin} />
    : g.template === "wall" ? <Wall content={g.content} {...skin} />
    : g.template === "endings" ? <Endings content={g.content} {...skin} />
    : g.template === "word_test" ? <WordTest content={g.content} {...skin} />
    : g.template === "voices" ? <Voices content={g.content} {...skin} />
    : g.template === "star" ? <StarScene content={g.content} {...skin} />
    : g.template === "brain" ? <Brain content={g.content} {...skin} />
    : g.template === "feed" ? <Feed content={g.content} {...skin} />
    : g.template === "credits" ? <Credits content={g.content} {...skin} />
    : <Claim content={g.content} {...skin} />;
  return (
    <AbsoluteFill>
      {scene}
      {g.source && !g.thumbnail && <SourceLabel text={`${words("Source: ")}${g.source}`} />}
    </AbsoluteFill>
  );
};
