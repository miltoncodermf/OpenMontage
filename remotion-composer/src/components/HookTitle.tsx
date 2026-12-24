import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { emWidth } from "../lib/language";

/** The headline a vertical video opens with, so a viewer with the sound off knows the subject at once. */
export const HookTitle: React.FC<{ text: string; accentColor: string; fontFamily?: string }> = ({ text, accentColor, fontFamily }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const u = Math.min(width, height) / 1080;
  const enter = spring({ frame: frame + 6, fps, config: { damping: 16, stiffness: 140 } });
  const leave = interpolate(frame, [durationInFrames - 0.3 * fps, durationInFrames], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const size = emWidth(text) > 26 ? 78 : 94;
  return (
    <AbsoluteFill style={{ alignItems: "center", paddingTop: 210 * u, opacity: leave }}>
      <div style={{ maxWidth: 960 * u, padding: `${26 * u}px ${40 * u}px`, background: "#0C0E10", borderBottom: `${12 * u}px solid ${accentColor}`, color: "#FFFFFF", fontFamily, fontWeight: 800, fontSize: size * u, lineHeight: 1.15, textAlign: "center", textWrap: "balance", transform: `scale(${0.9 + 0.1 * enter})` }}>{text}</div>
    </AbsoluteFill>
  );
};
