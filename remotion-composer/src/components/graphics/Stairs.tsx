import React from "react";
import { interpolate } from "remotion";
import { BODY, clamp, INK, MUTED, Paper, type Skin, Title, useScene } from "./scene";
import type { StairsContent } from "./types";

const DONE = "#1B7F4B";

/** A plan that goes down (or up) step by step. `level` is how much is left, 0 to 1; a marker hops to the newest step. */
export const Stairs: React.FC<Skin & { content: StairsContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, drift } = useScene();
  const n = c.steps.length;
  const gap = (tall ? 30 : 26) * u;
  const a = tall ? { x: 70 * u, y: 0.2 * H, w: W - 140 * u, h: 0.55 * H } : { x: 110 * u, y: 0.235 * H, w: W - 220 * u, h: 0.39 * H };
  const size = ((tall ? a.h : a.w) - gap * (n - 1)) / n;
  const names = 390 * u; // upright: the words stand left of the bars
  const reach = tall ? a.w - names - 110 * u : a.h;
  const place = (i: number) => i * (size + gap);
  const bar = (i: number) => Math.max(c.steps[i].level * reach, 12 * u);
  const reached = c.steps.map((s, i) => (s.at !== undefined && s.at <= t ? i : -1)).reduce((x, y) => Math.max(x, y), -1);
  // Where the marker stands: on the newest step, and for a moment one step back when the plan says so.
  const spot = (i: number) => (tall ? { x: a.x + names + bar(i) + 46 * u, y: a.y + place(i) + size / 2 } : { x: a.x + place(i) + size / 2, y: a.y + reach - bar(i) - 44 * u });
  const hop = (from: number, to: number, p: number) => {
    const [f, g] = [spot(from), spot(to)];
    const arc = Math.sin(Math.PI * p) * 60 * u;
    return { x: f.x + (g.x - f.x) * p + (tall ? arc * 0.6 : 0), y: f.y + (g.y - f.y) * p - (tall ? 0 : arc) };
  };
  let marker: { x: number; y: number } | null = null;
  if (reached >= 0) {
    marker = hop(Math.max(0, reached - 1), reached, go(c.steps[reached].at! + 0.15, 0.6));
    if (c.backAt !== undefined && t >= c.backAt && reached > 0) marker = t < c.backAt + 1.1 ? hop(reached, reached - 1, go(c.backAt, 0.6)) : hop(reached - 1, reached, go(c.backAt + 1.1, 0.6));
  }
  return (
    <Paper accent={accent}>
      {c.title && <Title text={c.title} heading={heading} />}
      <div style={{ position: "absolute", inset: 0, transform: `scale(${drift})`, transformOrigin: "50% 45%" }}>
        {c.steps.map((s, i) => {
          const p = s.at === undefined ? 0 : go(s.at, 0.6);
          const goal = s.level === 0;
          const colour = goal ? DONE : accent;
          const long = bar(i);
          const inside = long > (tall ? 300 : 130) * u;
          const box = tall ? { left: a.x + names, top: a.y + place(i) + size * 0.14, width: long, height: size * 0.72 } : { left: a.x + place(i), top: a.y + reach - long, width: size, height: long };
          const quiet = i === reached ? 1 : 0.5;
          return (
            <React.Fragment key={i}>
              <div style={{ position: "absolute", ...box, boxSizing: "border-box", borderRadius: 16 * u, border: `${3 * u}px dashed rgba(22,24,29,0.28)`, opacity: 1 - p }} />
              <div style={{ position: "absolute", ...box, ...(tall ? { width: long * p } : { top: a.y + reach - long * p, height: long * p }), borderRadius: 16 * u, background: colour, opacity: interpolate(p, [0, 0.1], [0, 1], clamp) * quiet }} />
              {s.amount && (
                <div style={{ position: "absolute", fontFamily: heading, fontWeight: 800, fontSize: (goal ? 74 : 54) * u, lineHeight: 1, whiteSpace: "nowrap", color: inside ? "#FFFFFF" : colour, opacity: interpolate(p, [0.5, 1], [0, 1], clamp),
                  ...(tall ? { left: box.left + (inside ? 30 * u : long + 100 * u), top: a.y + place(i) + size / 2, transform: "translateY(-50%)" } : { left: box.left, width: size, textAlign: "center", top: inside ? box.top + 30 * u : box.top - 150 * u }) }}>{s.amount}</div>
              )}
              <div style={{ position: "absolute", ...(tall ? { left: a.x, width: names - 30 * u, top: a.y + place(i) + size / 2, transform: "translateY(-50%)" } : { left: box.left - 8 * u, width: size + 16 * u, top: a.y + reach + 24 * u, textAlign: "center" }), opacity: 0.45 + 0.55 * p }}>
                <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 36 * u, color: MUTED }}>{s.label}</div>
                <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (tall ? 46 : 48) * u, lineHeight: 1.12, color: INK }}>{s.text}</div>
              </div>
            </React.Fragment>
          );
        })}
        {!tall && <div style={{ position: "absolute", left: a.x, width: a.w, top: a.y + reach, height: 4 * u, borderRadius: 2 * u, background: INK }} />}
        {marker && <div style={{ position: "absolute", left: marker.x - 26 * u, top: marker.y - 26 * u, width: 52 * u, height: 52 * u, borderRadius: "50%", background: INK, border: `${7 * u}px solid #FFFFFF`, boxSizing: "border-box", boxShadow: `0 ${8 * u}px ${20 * u}px rgba(10,14,22,0.35)` }} />}
      </div>
    </Paper>
  );
};
