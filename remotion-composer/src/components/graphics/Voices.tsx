import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { BODY, clamp, INK, MUTED, PAPER, type Skin, useScene } from "./scene";
import type { VoicesContent } from "./types";

const [PINK, CYAN, YELLOW] = ["#FF2E88", "#19D3FF", "#FFD21F"];

/** The same message said twice, drawn from the two recordings: bars are the loudness, the line is the melody of the voice. */
export const Voices: React.FC<Skin & { content: VoicesContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go } = useScene();
  // The loud half fills the frame until the calm one starts. Upright, both end above the captions.
  const p = go(c.calm.at - 0.35, 0.6);
  const [bw, bh] = tall ? [W, H * (1 - 0.52 * p)] : [W * (1 - 0.42 * p), H];
  const peak = Math.max(...c.loud.levels, ...c.calm.levels);
  const half = (v: VoicesContent["loud"], w: number, h: number, dark: boolean) => {
    const [pad, mid] = [(tall ? 70 : 90) * u, h * (!tall ? 0.425 : dark ? 0.42 + 0.11 * p : 0.42)];
    const room = w - 2 * pad;
    const step = room / v.levels.length;
    const now = interpolate(t, [v.at, v.at + v.seconds], [0, 1], clamp);
    const tallest = h * (!tall ? 0.19 : dark ? 0.17 + 0.04 * p : 0.23);
    const top = Math.max(...v.melody.filter((m): m is number => m !== null));
    // Both melodies share one scale: 100 Hz at the bottom, 400 Hz at the top, in equal musical steps.
    const Y = (hz: number) => mid - tallest * (0.15 + 1.05 * (Math.log2(hz / 100) / 2));
    let path = "";
    v.melody.forEach((hz, i) => {
      const x = pad + ((i + 0.5) / v.melody.length) * room;
      if (hz && i / v.melody.length <= now) path += `${path && v.melody[i - 1] ? "L" : "M"}${x.toFixed(1)},${Y(hz).toFixed(1)}`;
    });
    return (
      <>
        <div style={{ position: "absolute", left: pad, right: pad, top: (!tall ? 0.05 : dark ? 0.05 + 0.025 * p : 0.06) * h, fontFamily: BODY, fontWeight: 800, fontSize: 40 * u, letterSpacing: "0.02em", color: dark ? CYAN : MUTED }}>{v.name}</div>
        <svg width={w} height={h} style={{ position: "absolute", inset: 0 }}>
          <defs><linearGradient id="loud-bars" gradientUnits="userSpaceOnUse" x1={pad} y1="0" x2={w - pad} y2="0"><stop offset="0" stopColor={PINK} /><stop offset="1" stopColor={CYAN} /></linearGradient></defs>
          {v.levels.map((l, i) => {
            const b = Math.max(4 * u, (l / peak) * tallest * 2);
            const said = i / v.levels.length <= now;
            return <rect key={i} x={pad + i * step + step * 0.16} y={mid - b / 2} width={step * 0.68} height={b} rx={step * 0.34} fill={dark ? "url(#loud-bars)" : INK} opacity={said ? (dark ? 0.95 : 0.75) : 0.14} />;
          })}
          <path d={path} fill="none" stroke={dark ? "#000" : PAPER} strokeWidth={20 * u} strokeLinejoin="round" strokeLinecap="round" opacity={0.7} />
          <path d={path} fill="none" stroke={dark ? YELLOW : accent} strokeWidth={10 * u} strokeLinejoin="round" strokeLinecap="round" />
          {dark && (c.notes || []).map((n, i) => {
            const x = pad + n.x * room;
            const y = n.x > 0.75 ? Y(top) - 26 * u : mid - tallest * 1.12;
            return <g key={i} opacity={go(n.at, 0.3)}><line x1={x} x2={x} y1={y - 6 * u} y2={y - 60 * u} stroke="#FFFFFF" strokeWidth={4 * u} /><circle cx={x} cy={y} r={9 * u} fill="#FFFFFF" /></g>;
          })}
        </svg>
        {dark && (c.notes || []).map((n, i) => {
          const y = (n.x > 0.75 ? Y(top) - 26 * u : mid - tallest * 1.12) - 60 * u;
          return <div key={i} style={{ position: "absolute", left: pad + n.x * room, top: y, transform: `translate(${n.x > 0.75 ? -86 : n.x < 0.2 ? -14 : -50}%, -100%)`, opacity: go(n.at, 0.3), whiteSpace: "nowrap", background: "#FFFFFF", color: INK, borderRadius: 12 * u, padding: `${8 * u}px ${18 * u}px`, fontFamily: BODY, fontWeight: 800, fontSize: 36 * u }}>{n.text}</div>;
        })}
        <div style={{ position: "absolute", left: pad, right: pad * 0.6, top: mid + tallest * 1.2, fontFamily: heading, fontWeight: 800, fontSize: (tall ? (dark ? 62 : 58) : 54) * u, lineHeight: 1.12, color: dark ? "#FFFFFF" : INK }}>
          {v.text.split(" ").map((word, i, all) => <span key={i} style={{ opacity: interpolate(t, [v.at + (i / all.length) * v.seconds, v.at + (i / all.length) * v.seconds + 0.12], [0, 1], clamp) }}>{word} </span>)}
        </div>
      </>
    );
  };
  return (
    <AbsoluteFill style={{ background: PAPER, overflow: "hidden" }}>
      <AbsoluteFill style={{ background: accent, opacity: 0.05 }} />
      <div style={{ position: "absolute", left: 0, top: 0, width: bw, height: bh, overflow: "hidden", background: `radial-gradient(70% 90% at 0% 0%, ${PINK}55, transparent 70%), radial-gradient(70% 90% at 100% 100%, ${CYAN}40, transparent 70%), #0A0A14` }}>{half(c.loud, bw, bh, true)}</div>
      {p > 0 && <div style={{ position: "absolute", left: tall ? 0 : bw, top: tall ? bh : 0, width: tall ? W : W * 0.42, height: tall ? H * 0.3 : H, opacity: p }}>{half(c.calm, tall ? W : W * 0.42, tall ? H * 0.3 : H, false)}</div>}
    </AbsoluteFill>
  );
};
