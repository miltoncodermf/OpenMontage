import React from "react";
import { Img } from "remotion";
import { emWidth } from "../../lib/language";
import { resolveAsset } from "../../lib/resolveAsset";
import { INK, Paper, type Skin, useScene } from "./scene";
import type { PrintContent } from "./types";

/** One photo as a print on the paper: whole, never cropped, and sharp where it would be too small to fill the frame. Up to three words or short lines can build beside it. */
export const Print: React.FC<Skin & { content: PrintContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, pop } = useScene();
  const lines = c.lines || [];
  const [maxW, maxH] = tall ? [0.9 * W, (lines.length ? 0.42 : 0.56) * H] : [(lines.length ? 1010 : 1420) * u, 770 * u];
  const w = Math.min(maxW, maxH * c.ratio);
  const h = w / c.ratio;
  const x = tall || !lines.length ? (W - w) / 2 : 100 * u;
  const y = tall ? (lines.length ? 0.09 * H + (maxH - h) / 2 : 0.42 * H - h / 2) : 0.41 * H - h / 2;
  const focus = c.focus ? `${c.focus[0] * 100}% ${c.focus[1] * 100}%` : "50% 50%";
  const p = go(0, 0.45);
  const row = tall ? 118 : 138;
  // Every line stays on one row: the longest one sets the size of all.
  const space = tall ? W - 120 * u : W - x - w - 130 * u;
  const size = Math.min((tall ? 84 : 88) * u, (0.97 * space) / Math.max(1, ...lines.map((l) => emWidth(l.text))));
  return (
    <Paper accent={accent}>
      <div style={{ position: "absolute", left: x, top: y, width: w, height: h, boxSizing: "border-box", border: `${12 * u}px solid #FFFFFF`, background: "#FFFFFF", boxShadow: `0 ${20 * u}px ${56 * u}px rgba(10,14,22,0.26)`, overflow: "hidden", opacity: 0.4 + 0.6 * p, transform: `translateY(${(1 - p) * 26 * u}px)` }}>
        <Img src={resolveAsset(c.src)} style={{ width: "100%", height: "100%", objectFit: "cover", display: "block", transform: `scale(${1 + Math.min(0.08, t * 0.011)})`, transformOrigin: focus }} />
      </div>
      {lines.map((l, i) => (
        <div key={i} style={{ position: "absolute", ...(tall ? { left: 60 * u, right: 60 * u, top: 0.55 * H + i * row * u, textAlign: "center" as const } : { left: x + w + 70 * u, right: 60 * u, top: 0.41 * H + (i - lines.length / 2) * row * u }),
          fontFamily: heading, fontWeight: 800, fontSize: size, lineHeight: 1.1, color: INK, opacity: Math.min(1, pop(l.at) * 1.4), transform: `translateX(${(1 - pop(l.at)) * -30 * u}px)` }}>{l.text}</div>
      ))}
    </Paper>
  );
};
