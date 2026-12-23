import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { SourceLabel } from "../evidence";
import type { BarChartContent, BigNumberContent, ChapterContent, ClaimContent, ClaimStatus, GraphicSpec, LineChartContent, RoadmapContent, ScaleContent } from "./types";
import { Globe } from "./Globe";
import { OceanSection } from "./OceanSection";
import { toneColour, WorldMap } from "./WorldMap";

export type { GraphicSpec } from "./types";

const INK = "#16181D";
const MUTED = "#5B6270";
const BODY = "Inter, 'Helvetica Neue', Arial, sans-serif";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const out = Easing.out(Easing.cubic);

const useScene = () => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  return {
    frame, fps, W, H, u: Math.min(W, H) / 1080, t: frame / fps,
    drift: interpolate(frame, [0, durationInFrames], [1, 1.04], clamp),
    /** 0 to 1 starting exactly on the cue. */
    go: (at: number, seconds = 0.5) => interpolate(frame / fps, [at, at + seconds], [0, 1], { ...clamp, easing: out }),
    pop: (at: number) => spring({ frame: frame - Math.round(at * fps), fps, config: { damping: 14, stiffness: 150 } }),
  };
};

interface Skin { accent: string; heading: string }

const Paper: React.FC<{ accent: string; children: React.ReactNode }> = ({ accent, children }) => (
  <AbsoluteFill style={{ background: "#F3EFE6", overflow: "hidden" }}>
    <AbsoluteFill style={{ background: accent, opacity: 0.1 }} />
    {children}
  </AbsoluteFill>
);

const Title: React.FC<{ text: string; heading: string }> = ({ text, heading }) => {
  const { u } = useScene();
  return <div style={{ position: "absolute", left: 100 * u, right: 100 * u, top: 64 * u, fontFamily: heading, fontWeight: 800, fontSize: 62 * u, lineHeight: 1.1, color: INK }}>{text}</div>;
};

const LineChart: React.FC<Skin & { content: LineChartContent }> = ({ content: c, accent, heading }) => {
  const { u, W, H, go, drift } = useScene();
  const [L, R, T, B] = [190 * u, W - 330 * u, 230 * u, H - 290 * u];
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
  const { u, H, W, go, drift } = useScene();
  const top = Math.max(...c.bars.map((b) => b.value));
  const row = Math.min(150 * u, (H - 450 * u) / c.bars.length);
  return (
    <Paper accent={accent}>
      <Title text={c.title} heading={heading} />
      <div style={{ position: "absolute", left: 100 * u, right: 100 * u, top: 230 * u, transform: `scale(${drift})`, transformOrigin: "0 30%" }}>
        {c.bars.map((b) => {
          const p = go(b.at, 0.9);
          return (
            <div key={b.label} style={{ height: row, display: "flex", alignItems: "center", fontFamily: BODY, color: INK }}>
              <div style={{ width: 400 * u, fontSize: 38 * u, fontWeight: 600, lineHeight: 1.1, opacity: 0.35 + 0.65 * go(b.at, 0.3) }}>{b.label}</div>
              <div style={{ height: row * 0.62, width: ((W - 860 * u) * b.value * p) / top, background: toneColour(b.tone, accent), borderRadius: 8 * u }} />
              <div style={{ marginLeft: 22 * u, fontSize: 46 * u, fontWeight: 800, fontVariantNumeric: "tabular-nums", opacity: go(b.at, 0.3) }}>{(b.value * p).toFixed(c.decimals ?? 0)}{c.unit}</div>
            </div>
          );
        })}
      </div>
    </Paper>
  );
};

const BigNumber: React.FC<Skin & { content: BigNumberContent }> = ({ content: c, accent, heading }) => {
  const { u, go, drift } = useScene();
  const v = interpolate(go(c.at, c.seconds ?? 1.4), [0, 1], [c.from ?? 0, c.value]);
  const digits = `${c.prefix || ""}${v.toLocaleString("en-US", { minimumFractionDigits: c.decimals ?? 0, maximumFractionDigits: c.decimals ?? 0 })}${c.suffix || ""}`;
  const final = `${c.prefix || ""}${c.value.toLocaleString("en-US", { minimumFractionDigits: c.decimals ?? 0, maximumFractionDigits: c.decimals ?? 0 })}${c.suffix || ""}`;
  return (
    <AbsoluteFill style={{ background: accent, overflow: "hidden" }}>
      <AbsoluteFill style={{ background: "linear-gradient(115deg, rgba(10,14,24,0.18), rgba(10,14,24,0.5))" }} />
      <AbsoluteFill style={{ justifyContent: "center", padding: `0 ${120 * u}px ${70 * u}px`, transform: `scale(${drift})`, transformOrigin: "0 50%", color: "#FFFFFF" }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: Math.min(430, 3000 / final.length) * u, lineHeight: 0.95, letterSpacing: "-0.03em", fontVariantNumeric: "tabular-nums" }}>{digits}</div>
        <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 58 * u, lineHeight: 1.2, marginTop: 34 * u, maxWidth: 1500 * u }}>{c.label}</div>
        {c.compare && <div style={{ fontFamily: BODY, fontWeight: 600, fontSize: 46 * u, marginTop: 30 * u, opacity: go(c.compare.at), transform: `translateX(${(1 - go(c.compare.at)) * -40 * u}px)` }}>{c.compare.text}</div>}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Circles whose areas are in true proportion. */
const Scale: React.FC<Skin & { content: ScaleContent }> = ({ content: c, accent, heading }) => {
  const { u, pop, go, drift, W } = useScene();
  const root = c.items.map((i) => Math.sqrt(i.value));
  const gap = 90 * u;
  const unit = Math.min((480 * u) / Math.max(...root), (W - 260 * u - gap * (root.length - 1)) / root.reduce((a, b) => a + Math.max(b, Math.max(...root) * 0.55), 0));
  return (
    <Paper accent={accent}>
      <Title text={c.title} heading={heading} />
      <div style={{ position: "absolute", left: 0, right: 0, top: 200 * u, bottom: 235 * u, display: "flex", justifyContent: "center", alignItems: "flex-end", gap, transform: `scale(${drift})` }}>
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
  const { u, go, drift, W, t } = useScene();
  const wipe = go(0, 0.45);
  return (
    <AbsoluteFill style={{ background: "#12151C", overflow: "hidden" }}>
      <div style={{ position: "absolute", top: 0, bottom: 0, left: 0, width: W * 0.36 * (0.4 + 0.6 * wipe) + t * 14 * u, background: accent }} />
      <div style={{ position: "absolute", left: 90 * u, top: 0, bottom: 0, display: "flex", alignItems: "center", fontFamily: heading, fontWeight: 800, fontSize: 560 * u, lineHeight: 1, color: "#12151C", transform: `translateY(${(1 - wipe) * 160 * u}px) scale(${drift})` }}>{c.number}</div>
      <div style={{ position: "absolute", left: W * 0.42, right: 90 * u, top: 0, bottom: 0, display: "flex", flexDirection: "column", justifyContent: "center", transform: `translateX(${(1 - go(0.1)) * 90 * u}px)` }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (c.title.length > 26 ? 96 : 122) * u, lineHeight: 1.06, color: "#FFFFFF" }}>{c.title}</div>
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
  const { u, W, H, go, pop, t, drift } = useScene();
  const n = c.steps.length;
  const [L, R, Y] = [210 * u, W - 210 * u, 520 * u];
  const X = (i: number) => (n === 1 ? (L + R) / 2 : L + ((R - L) * i) / (n - 1));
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
  const { u, go, pop, drift } = useScene();
  const s = STATUS[c.status];
  const p = go(c.at, 0.35);
  return (
    <Paper accent={accent}>
      <AbsoluteFill style={{ background: s.colour, clipPath: `inset(0 ${(1 - p) * 100}% 0 0)`, opacity: 0.13 }} />
      <AbsoluteFill style={{ padding: `0 ${130 * u}px ${70 * u}px`, justifyContent: "center", transform: `scale(${drift})`, transformOrigin: "0 50%" }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (c.claim.length > 70 ? 78 : 100) * u, lineHeight: 1.12, color: INK }}>{c.claim}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 30 * u, marginTop: 54 * u, minHeight: 130 * u, opacity: p, transform: `scale(${0.8 + 0.2 * pop(c.at)})`, transformOrigin: "0 50%" }}>
          <div style={{ background: s.colour, color: "#FFFFFF", borderRadius: 20 * u, padding: `${20 * u}px ${44 * u}px`, fontFamily: BODY, fontWeight: 800, fontSize: 66 * u, whiteSpace: "nowrap" }}>{s.mark} {s.word}</div>
          {c.reason && <div style={{ fontFamily: BODY, fontWeight: 600, fontSize: 40 * u, lineHeight: 1.25, color: INK }}>{c.reason}</div>}
        </div>
      </AbsoluteFill>
    </Paper>
  );
};

const NEEDS_SOURCE = ["map", "globe", "ocean_section", "line_chart", "bar_chart", "big_number", "scale", "claim"];

export const GraphicScene: React.FC<{ graphic: GraphicSpec; accentColor: string; headingFont?: string }> = ({ graphic: g, accentColor: accent, headingFont }) => {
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
    : <Claim content={g.content} {...skin} />;
  return (
    <AbsoluteFill>
      {scene}
      {g.source && <SourceLabel text={`Source: ${g.source}`} />}
    </AbsoluteFill>
  );
};
