import React from "react";
import { Img, interpolate } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";
import { Phone } from "./Phone";
import { BODY, clamp, INK, Paper, type Skin, useScene } from "./scene";
import type { EndingsContent } from "./types";

const DONE = "#1B7F4B";
const EVERY = 0.85; // seconds between two swipes of the feed that never stops

/** Things that end, beside a feed that does not: their bars fill up, the bar of the feed never gets there. */
export const Endings: React.FC<Skin & { content: EndingsContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go } = useScene();
  const n = c.things.length + 1;
  const cell = tall ? { w: W - 120 * u, h: (0.72 * H) / n } : { w: (W - 160 * u) / n, h: 0.74 * H };
  const at = (i: number) => (tall ? { left: 60 * u, top: 0.055 * H + i * cell.h } : { left: 80 * u + i * cell.w, top: 60 * u });
  const [pw, ph] = tall ? [cell.w * 0.44, cell.h * 0.86] : [cell.w - 60 * u, cell.h * 0.72];
  const clips = Array.from({ length: 60 }, (_, i) => ({ src: c.feed.images[i % c.feed.images.length].src, at: i ? c.feed.at + i * EVERY : 0 }));
  const swipes = Math.max(0, (t - c.feed.at) / EVERY);
  const bar = (share: number, colour: string, end: boolean) => (
    <div style={{ position: "relative", height: 16 * u, borderRadius: 8 * u, background: "rgba(22,24,29,0.14)" }}>
      <div style={{ height: "100%", width: `${100 * share}%`, borderRadius: 8 * u, background: colour }} />
      {end && <div style={{ position: "absolute", right: -4 * u, top: -13 * u, width: 42 * u, height: 42 * u, borderRadius: "50%", background: DONE, color: "#FFF", fontFamily: BODY, fontWeight: 900, fontSize: 28 * u, lineHeight: `${42 * u}px`, textAlign: "center" }}>✓</div>}
    </div>
  );
  const words = (text: string, note: string, colour: string, since: number, foot: React.ReactNode) => (
    <div style={{ ...(tall ? { flex: 1, paddingLeft: 40 * u, alignSelf: "center" } : { marginTop: 34 * u, width: pw }) }}>
      {foot}
      <div style={{ fontFamily: heading, fontWeight: 800, fontSize: 56 * u, lineHeight: 1.1, color: INK, marginTop: 26 * u }}>{text}</div>
      <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 40 * u, lineHeight: 1.2, color: colour, opacity: since }}>{note}</div>
    </div>
  );
  return (
    <Paper accent={accent}>
      {c.things.map((k, i) => {
        const p = interpolate(t, [k.at + 0.2, k.at + 1.3], [0.55, 1], clamp);
        const end = p >= 1;
        return (
          <div key={i} style={{ position: "absolute", ...at(i), width: cell.w, height: cell.h, display: "flex", flexDirection: tall ? "row" : "column", opacity: go(k.at, 0.35), transform: `translateY(${(1 - go(k.at, 0.45)) * 34 * u}px)` }}>
            <div style={{ position: "relative", width: pw, height: ph, borderRadius: 22 * u, overflow: "hidden", boxShadow: `0 ${14 * u}px ${40 * u}px rgba(10,14,22,0.25)`, flex: "none" }}>
              <Img src={resolveAsset(k.src)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: k.focus ? `${k.focus[0] * 100}% ${k.focus[1] * 100}%` : undefined, transform: `scale(${1.03 + 0.012 * t})`, transformOrigin: k.focus ? `${k.focus[0] * 100}% ${k.focus[1] * 100}%` : undefined }} />
              {k.words && <div style={{ position: "absolute", left: `${k.words.x * 100}%`, top: `${k.words.y * 100}%`, transform: "translate(-50%, -50%)", fontFamily: "'Playfair Display', Georgia, serif", fontStyle: "italic", fontWeight: 700, fontSize: k.words.size * pw, whiteSpace: "nowrap", color: INK, opacity: interpolate(t, [k.at + 0.5, k.at + 1], [0, 1], clamp) }}>{k.words.text}</div>}
            </div>
            {words(k.name, k.end, DONE, end ? 1 : 0, bar(p, end ? DONE : INK, end))}
          </div>
        );
      })}
      <div style={{ position: "absolute", ...at(n - 1), width: cell.w, height: cell.h, display: "flex", flexDirection: tall ? "row" : "column", opacity: go(c.feed.at, 0.35), transform: `translateY(${(1 - go(c.feed.at, 0.45)) * 34 * u}px)` }}>
        <div style={{ position: "relative", width: pw, height: ph, flex: "none" }}>
          <Phone clips={clips} x={pw / 2} y={ph / 2} h={ph} />
        </div>
        {/* More videos load with every swipe, so the bar falls back each time, as it does in a real feed. */}
        {words(c.feed.name, c.feed.end, accent, interpolate(t, [c.feed.at + 1, c.feed.at + 1.4], [0, 1], clamp), bar(0.42 + 0.4 * (swipes % 1), accent, false))}
      </div>
    </Paper>
  );
};
