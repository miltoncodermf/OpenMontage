import React from "react";
import { AbsoluteFill, Img, interpolate, interpolateColors } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";
import { feedPosition, Phone, SWIPE } from "./Phone";
import { BODY, clamp, INK, MUTED, PAPER, type Skin, useScene } from "./scene";
import type { FeedContent } from "./types";

const [PINK, CYAN, GOLD] = ["#FF2E88", "#19D3FF", "#FFC21A"];

/** The arm of a slot machine on the side of the phone. `pull` 0 is up, 1 is all the way down towards the viewer. */
const Lever: React.FC<{ x: number; y: number; size: number; pull: number }> = ({ x, y, size: s, pull }) => {
  const angle = pull * 2.35;
  const [reach, near] = [Math.cos(angle), Math.sin(angle)];
  const [bx, by] = [0.62 + 0.1 * near, -reach];
  const r = 0.15 * (1 + 0.32 * near);
  return (
    <svg viewBox="-0.3 -1.3 1.5 2.6" width={1.5 * s} height={2.6 * s} style={{ position: "absolute", left: x - 0.3 * s, top: y - 1.3 * s, overflow: "visible" }}>
      <defs>
        <linearGradient id="lever-metal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#F4F6F9" /><stop offset="0.45" stopColor="#A9B0BC" /><stop offset="0.55" stopColor="#6B7280" /><stop offset="1" stopColor="#D5DAE2" /></linearGradient>
        <linearGradient id="lever-rod" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#7B8290" /><stop offset="0.4" stopColor="#FFFFFF" /><stop offset="1" stopColor="#5C6371" /></linearGradient>
        <radialGradient id="lever-ball" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stopColor="#FF9A8F" /><stop offset="0.35" stopColor="#E5231B" /><stop offset="1" stopColor="#7E0A08" /></radialGradient>
      </defs>
      <rect x={-0.12} y={-0.3} width={0.34} height={0.6} rx={0.08} fill="url(#lever-metal)" stroke="#3F4550" strokeWidth={0.012} />
      <rect x={0.14} y={-0.1} width={0.5} height={0.2} rx={0.1} fill="url(#lever-metal)" stroke="#3F4550" strokeWidth={0.012} />
      <line x1={0.56} y1={0} x2={bx} y2={by} stroke="#3F4550" strokeWidth={0.115 * (1 + 0.2 * near)} strokeLinecap="round" />
      <line x1={0.56} y1={0} x2={bx} y2={by} stroke="#C9CED8" strokeWidth={0.09 * (1 + 0.2 * near)} strokeLinecap="round" />
      <circle cx={0.56} cy={0} r={0.12} fill="url(#lever-metal)" stroke="#3F4550" strokeWidth={0.012} />
      <circle cx={bx} cy={by} r={r} fill="url(#lever-ball)" />
      <ellipse cx={bx - r * 0.35} cy={by - r * 0.42} rx={r * 0.28} ry={r * 0.18} fill="#FFFFFF" opacity={0.65} />
    </svg>
  );
};

/** Lamps around the phone. They run once when something great turns up. */
const Lamps: React.FC<{ x: number; y: number; h: number; lit: number }> = ({ x, y, h, lit }) => {
  const { t } = useScene();
  const [w, r] = [h * 0.492 + h * 0.075, h * 0.0105];
  const H = h + h * 0.075;
  const [across, down] = [8, 15];
  const points = [
    ...Array.from({ length: across }, (_, i) => [(i / across) * w, 0]), ...Array.from({ length: down }, (_, i) => [w, (i / down) * H]),
    ...Array.from({ length: across }, (_, i) => [w - (i / across) * w, H]), ...Array.from({ length: down }, (_, i) => [0, H - (i / down) * H]),
  ];
  return (
    <>
      {points.map(([px, py], i) => {
        const on = lit * (0.55 + 0.45 * Math.sin(i * 1.05 - t * 7));
        return <div key={i} style={{ position: "absolute", left: x - w / 2 + px - r, top: y - H / 2 + py - r, width: 2 * r, height: 2 * r, borderRadius: "50%", background: interpolateColors(Math.max(0, on), [0, 1], ["#C9BFA6", "#FFD95A"]), boxShadow: on > 0.1 ? `0 0 ${r * 3.2 * on}px ${r * 0.9 * on}px rgba(255,190,40,0.75)` : `inset 0 0 0 ${r * 0.2}px rgba(90,80,60,0.4)` }} />;
      })}
    </>
  );
};

/** A phone in a loud dark room, or on calm paper. The arm turns it into a slot machine: every swipe is one more pull. */
export const Feed: React.FC<Skin & { content: FeedContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, pop } = useScene();
  const quiet = c.loud ? (c.quietAt === undefined ? 0 : go(c.quietAt, 0.9)) : 1;
  const off = c.offAt === undefined ? 0 : go(c.offAt, 0.5);
  const side = Boolean(c.lines?.length || c.photo);
  // Loud and alone, the phone fills the frame; with captions, and once it is quiet, it steps back to leave them room.
  const big = c.loud && !side && !c.captioned ? 1 - quiet : 0;
  const h = tall ? (side ? 0.47 * H : c.lever ? 0.6 * H : (0.69 + 0.05 * big) * H) : (0.735 + 0.195 * big) * H;
  const x = tall ? (c.lever ? 0.405 : 0.5) * W : side ? 0.7 * W : 0.5 * W;
  const y = tall ? (side ? 0.045 * H + h / 2 : (0.435 + 0.025 * big) * H) : 0.505 * H * big + (0.03 * H + 0.035 * h + h / 2) * (1 - big);
  const pos = Math.round(feedPosition(c.clips, t));
  const now = c.clips[pos];
  const great = now.kind === "great" ? interpolate(t - now.at, [0.1, 0.45], [0, 1], clamp) : 0;
  // The arm goes down just before the swipe and springs back after it.
  const pull = Math.max(0, ...c.clips.slice(1).map((k) => interpolate(t, [k.at - 0.2, k.at + 0.02, k.at + 0.1, k.at + 0.42], [0, 1, 1, 0], clamp)));
  // About 0.56 em a letter: when the longest line would break, all lines are set smaller.
  const longest = Math.max(1, ...(c.lines || []).filter((l) => l.tone !== "small").map((l) => l.text.length * (l.tone === "great" ? 1.25 : 1)));
  const fit = Math.min(1, ((tall ? 0.88 : 0.44) * W) / u / (0.56 * longest * 104 * (tall ? 0.78 : 1)));
  return (
    <AbsoluteFill style={{ background: "#07070D", overflow: "hidden" }}>
      {quiet < 1 && c.clips.map((k, i) => Math.abs(i - feedPosition(c.clips, t)) < 1 && (
        <Img key={i} src={resolveAsset(k.src)} style={{ position: "absolute", left: "-8%", top: "-8%", width: "116%", height: "116%", objectFit: "cover", filter: `blur(${46 * u}px) saturate(1.9) brightness(0.32)`, opacity: 1 - Math.abs(i - feedPosition(c.clips, t)) }} />
      ))}
      <AbsoluteFill style={{ background: "rgba(7,7,13,0.45)" }} />
      <AbsoluteFill style={{ background: `radial-gradient(48% 74% at 10% 22%, ${PINK}B0, transparent 70%), radial-gradient(48% 74% at 90% 80%, ${CYAN}90, transparent 70%)`, mixBlendMode: "screen" }} />
      <AbsoluteFill style={{ background: PAPER, opacity: quiet }}><AbsoluteFill style={{ background: accent, opacity: 0.05 }} /></AbsoluteFill>
      {great > 0 && <AbsoluteFill style={{ background: `radial-gradient(circle at ${x}px ${y}px, ${GOLD}AA 0, ${GOLD}33 ${h * 0.5}px, transparent ${h * 0.85}px)`, opacity: great }} />}
      {c.photo && (
        <div style={{ position: "absolute", overflow: "hidden", borderRadius: 26 * u, boxShadow: `0 ${18 * u}px ${50 * u}px rgba(10,14,22,0.3)`, ...(tall ? { left: 60 * u, right: 60 * u, top: 0.555 * H, height: 0.205 * H } : { left: 90 * u, top: 70 * u, width: 0.4 * W, height: 0.715 * H }), opacity: go(c.photo.at, 0.4), transform: `translateY(${(1 - go(c.photo.at, 0.5)) * 30 * u}px)` }}>
          <Img src={resolveAsset(c.photo.src)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: c.photo.focus ? `${c.photo.focus[0] * 100}% ${c.photo.focus[1] * 100}%` : undefined, transform: `scale(${1.04 + 0.012 * t})` }} />
        </div>
      )}
      {c.lever && <Lamps x={x} y={y} h={h} lit={great} />}
      {c.lever && <Lever x={x + (h * 0.492) / 2 + h * 0.03} y={y - h * 0.02} size={h * 0.27} pull={pull} />}
      <Phone clips={c.clips} x={x} y={y} h={h} off={off} grey={c.loud ? 0.85 * quiet : 0} glow={quiet < 0.5 ? `${PINK}66` : undefined} />
      {(c.lines || []).map((l, i) => {
        const p = pop(l.at);
        const n = c.lines!.length;
        const row = tall ? Math.min(118, 400 / n) : Math.min(170, 690 / n);
        const size = (l.tone === "small" ? 44 : l.tone === "great" ? 130 : 104) * (tall ? 0.78 : 1) * (l.tone === "small" ? 1 : fit);
        return p > 0.01 && (
          <div key={i} style={{ position: "absolute", ...(tall ? { left: 60 * u, right: 60 * u, top: 0.55 * H + i * row * u, textAlign: "center" as const } : { left: 120 * u, width: 0.44 * W, top: (0.42 * H) + (i - n / 2) * row * u }), opacity: Math.min(1, p * 1.4), transform: `translateX(${(1 - p) * -40 * u}px)`,
            fontFamily: l.tone === "small" ? BODY : heading, fontWeight: 800, fontSize: size * u, lineHeight: 1.08, color: l.tone === "dull" ? "#8A8F99" : l.tone === "great" ? "#C77700" : l.tone === "small" ? MUTED : INK }}>
            {l.text}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export { SWIPE };
