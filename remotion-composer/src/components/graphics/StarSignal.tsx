import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { INK, MUTED, Paper, type Skin, useScene, BODY } from "./scene";
import type { StarContent } from "./types";

export const STAR_BLUE = "#1D5BFF";
const POINTS = Array.from({ length: 10 }, (_, i) => {
  const [r, a] = [i % 2 ? 0.44 : 1, (-90 + i * 36) * (Math.PI / 180)];
  return `${(r * Math.cos(a)).toFixed(4)},${(r * Math.sin(a)).toFixed(4)}`;
}).join(" ");

export const Star: React.FC<{ size: number; style?: React.CSSProperties }> = ({ size, style }) => (
  <svg width={size} height={size} viewBox="-1.12 -1.12 2.24 2.24" style={{ overflow: "visible", ...style }}>
    <polygon points={POINTS} fill={STAR_BLUE} stroke="#FFFFFF" strokeWidth={0.12} strokeLinejoin="round" style={{ filter: "drop-shadow(0 0.04px 0.08px rgba(0,0,0,0.35))" }} />
  </svg>
);

/** Overlay `signal_star`: the signal of the viewer's small job. It comes and goes quietly in a corner, over any scene. */
export const StarSignal: React.FC<{ corner?: "top-left" | "top-right" }> = ({ corner = "top-right" }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames: d } = useVideoConfig();
  const u = Math.min(W, H) / 1080;
  const size = 150 * u;
  const come = spring({ frame, fps, config: { damping: 13, stiffness: 140 } });
  const leave = interpolate(frame, [d - 8, d - 1], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <Star size={size} style={{ position: "absolute", top: (H > W ? 150 : 48) * u, [corner === "top-left" ? "left" : "right"]: 60 * u, opacity: Math.min(come * 1.5, leave), transform: `scale(${come * (0.7 + 0.3 * leave)}) rotate(${(1 - come) * -40}deg)` }} />
    </AbsoluteFill>
  );
};

/** The viewer's job, "blue star = one clap", or the reminder afterwards with the moment it was shown. */
export const StarScene: React.FC<Skin & { content: StarContent }> = ({ content: c, accent, heading }) => {
  const { u, W, H, tall, go, pop, t } = useScene();
  const size = (tall ? 380 : 400) * u;
  const beat = 1 + 0.03 * Math.sin(t * 3.2);
  return (
    <Paper accent={accent}>
      <AbsoluteFill style={{ display: "flex", flexDirection: tall ? "column" : "row", alignItems: "center", justifyContent: "center", gap: (tall ? 50 : 110) * u, paddingBottom: 0.16 * H }}>
        <div style={{ transform: `scale(${pop(c.at) * beat})`, position: "relative" }}><Star size={size} /></div>
        <div style={{ maxWidth: tall ? 0.84 * W : 0.46 * W, textAlign: tall ? "center" : "left" }}>
          {c.lines.map((l, i) => (
            <div key={i} style={{ opacity: go(l.at, 0.35), transform: `translateY(${(1 - go(l.at, 0.4)) * 24 * u}px)`, fontFamily: i ? BODY : heading, fontWeight: 800, fontSize: (i ? 60 : 128) * u * (tall && !i ? 0.9 : 1), lineHeight: 1.1, color: i ? MUTED : INK, marginTop: i ? 22 * u : 0 }}>{l.text}</div>
          ))}
        </div>
      </AbsoluteFill>
    </Paper>
  );
};
