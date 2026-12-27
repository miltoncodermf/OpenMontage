import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CJK } from "../../lib/language";

/** Shared pieces of the flat scenes. */

export const INK = "#16181D";
export const MUTED = "#5B6270";
export const PAPER = "#F3EFE6";
export const BODY = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const out = Easing.out(Easing.cubic);

export const useScene = () => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  return {
    frame, fps, W, H, tall: H > W, u: Math.min(W, H) / 1080, t: frame / fps,
    drift: interpolate(frame, [0, durationInFrames], [1, 1.04], clamp),
    /** 0 to 1 starting exactly on the cue. */
    go: (at: number, seconds = 0.5) => interpolate(frame / fps, [at, at + seconds], [0, 1], { ...clamp, easing: out }),
    /** The same for a number that runs: ten values a second, because thirty flicker. `even` for one that keeps pace with a bar. */
    count: (at: number, seconds = 0.5, even = false) => {
      const now = at + Math.floor((frame / fps - at) * 10) / 10;
      return frame / fps >= at + seconds ? 1 : interpolate(now, [at, at + seconds], [0, 1], { ...clamp, easing: even ? Easing.linear : out });
    },
    pop: (at: number) => spring({ frame: frame - Math.round(at * fps), fps, config: { damping: 14, stiffness: 150 } }),
  };
};

export interface Skin { accent: string; heading: string }

export const Paper: React.FC<{ accent: string; children: React.ReactNode }> = ({ accent, children }) => (
  <AbsoluteFill style={{ background: PAPER, overflow: "hidden" }}>
    <AbsoluteFill style={{ background: accent, opacity: 0.05 }} />
    {children}
  </AbsoluteFill>
);

export const Title: React.FC<{ text: string; heading: string }> = ({ text, heading }) => {
  const { u, tall } = useScene();
  return <div style={{ position: "absolute", left: (tall ? 70 : 100) * u, right: (tall ? 70 : 100) * u, top: (tall ? 190 : 64) * u, fontFamily: heading, fontWeight: 800, fontSize: 62 * u, lineHeight: 1.1, color: INK }}>{text}</div>;
};
