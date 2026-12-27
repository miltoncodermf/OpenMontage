import React, { useLayoutEffect, useRef } from "react";
import { interpolate } from "remotion";
import { cover, usePictures } from "./pictures";
import { BODY, clamp, INK, MUTED, Paper, type Skin, useScene } from "./scene";
import type { WallContent } from "./types";

/** One small video per tile, so that a number can be seen: 260 of them fill the wall while the counter runs. */
export const Wall: React.FC<Skin & { content: WallContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, count } = useScene();
  const images = usePictures(c.images.map((i) => i.src));
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = tall ? { x: 70 * u, y: 0.3 * H, w: W - 140 * u, h: 0.44 * H } : { x: 0.36 * W, y: 0.07 * H, w: 0.6 * W, h: 0.71 * H };
  // The number of columns that gives upright tiles and, if possible, a full last row.
  const columns = Array.from({ length: c.count }, (_, i) => i + 1).map((n) => {
    const rows = Math.ceil(c.count / n);
    return { n, rows, miss: Math.abs(Math.log(box.w / n / (box.h / rows) / 0.6)) + (c.count % n ? 0.25 : 0) };
  }).sort((a, b) => a.miss - b.miss)[0];
  const [cw, ch] = [box.w / columns.n, box.h / columns.rows];
  const shown = interpolate(t, [c.at, c.at + c.seconds], [0, c.count], clamp);
  useLayoutEffect(() => {
    const g = canvas.current?.getContext("2d");
    if (!g || !images) return;
    g.clearRect(0, 0, box.w, box.h);
    for (let i = 0; i < c.count; i++) {
      const [x, y] = [(i % columns.n) * cw, Math.floor(i / columns.n) * ch];
      const p = Math.max(0, Math.min(1, (shown - i) / 6 + (shown >= c.count ? 1 : 0)));
      const [w, h] = [cw * 0.86, ch * 0.9];
      g.globalAlpha = 1;
      g.beginPath(); g.roundRect(x, y, w, h, cw * 0.12);
      g.fillStyle = "rgba(22,24,29,0.08)"; g.fill();
      if (p <= 0) continue;
      g.save(); g.globalAlpha = p; g.clip();
      // The order looks random but never puts the same picture side by side.
      cover(g, images[(i * 3 + Math.floor(i / columns.n) * 2) % images.length], x, y, w, h);
      g.fillStyle = "rgba(255,255,255,0.88)";
      g.beginPath(); g.moveTo(x + w * 0.38, y + h * 0.4); g.lineTo(x + w * 0.38, y + h * 0.6); g.lineTo(x + w * 0.66, y + h * 0.5); g.fill();
      g.restore();
    }
  });
  const place: React.CSSProperties = tall ? { left: 70 * u, right: 70 * u, top: 0.085 * H, textAlign: "center" } : { left: 90 * u, width: 0.27 * W, top: 0.17 * H };
  return (
    <Paper accent={accent}>
      <canvas ref={canvas} width={Math.round(box.w)} height={Math.round(box.h)} style={{ position: "absolute", left: box.x, top: box.y }} />
      <div style={{ position: "absolute", ...place }}>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (tall ? 200 : 250) * u, lineHeight: 0.95, letterSpacing: "-0.04em", color: accent, fontVariantNumeric: "tabular-nums" }}>{Math.round(count(c.at, c.seconds, true) * c.count).toLocaleString("en-US")}</div>
        <div style={{ fontFamily: heading, fontWeight: 800, fontSize: 64 * u, lineHeight: 1.1, color: INK, marginTop: 8 * u }}>{c.label}</div>
        {c.note && <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 46 * u, lineHeight: 1.25, color: MUTED, marginTop: (tall ? 16 : 44) * u, opacity: go(c.note.at, 0.4), transform: `translateY(${(1 - go(c.note.at, 0.4)) * 20 * u}px)` }}>{c.note.text}</div>}
      </div>
    </Paper>
  );
};
