import React from "react";
import { Img, interpolate } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";
import { BODY, clamp, INK, MUTED, Paper, type Skin, Title, useScene } from "./scene";
import type { CardsContent } from "./types";

/** Two to four photo cards side by side: people, choices or steps. A card can carry a number, and the spotlight moves from one to the next. */
export const Cards: React.FC<Skin & { content: CardsContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go } = useScene();
  const n = c.cards.length;
  const rows = tall ? (n === 4 ? 2 : n) : 1;
  const columns = Math.ceil(n / rows);
  const side = tall && rows === n; // one card per row: photo left, words right
  const top = (c.title ? (tall ? 0.165 : 0.17) : tall ? 0.07 : 0.055) * H;
  const area = { x: (tall ? 60 : 90) * u, y: top, w: W - (tall ? 120 : 180) * u, h: (tall ? 0.76 : 0.775) * H - top };
  const gap = 34 * u;
  const cw = Math.min((area.w - gap * (columns - 1)) / columns, tall ? area.w : (n === 2 ? 700 : 560) * u);
  const ch = (area.h - gap * (rows - 1)) / rows;
  const x0 = area.x + (area.w - cw * columns - gap * (columns - 1)) / 2;
  const lights = (c.spotlight || []).filter((s) => s.at <= t);
  const [lit, before] = [lights[lights.length - 1], lights[lights.length - 2]];
  /** How far a card has stepped back, 0 to 1, also while the light moves on from another card. */
  const stepped = (i: number) => {
    const from = before && before.card !== i ? 1 : 0;
    return lit ? from + ((lit.card !== i ? 1 : 0) - from) * go(lit.at, 0.4) : 0;
  };
  return (
    <Paper accent={accent}>
      {c.title && <Title text={c.title} heading={heading} />}
      {c.cards.map((k, i) => {
        const p = go(k.at, 0.45);
        const back = stepped(i);
        const note = k.note ? go(k.noteAt ?? k.at + 0.3, 0.35) : 0;
        const focus = k.focus ? `${k.focus[0] * 100}% ${k.focus[1] * 100}%` : "50% 30%";
        return (
          <div key={i} style={{ position: "absolute", left: x0 + (i % columns) * (cw + gap), top: area.y + Math.floor(i / columns) * (ch + gap), width: cw, height: ch, display: "flex", flexDirection: side ? "row" : "column", overflow: "hidden", background: "#FFFFFF", borderRadius: 24 * u,
            boxShadow: `0 ${16 * u}px ${44 * u}px rgba(10,14,22,${0.2 - 0.12 * back})`, opacity: p * (1 - 0.62 * back), transform: `translateY(${(1 - p) * 50 * u}px) scale(${1 - 0.03 * back})`, filter: back ? `grayscale(${back * 0.8})` : undefined }}>
            {k.src && (
              <div style={{ position: "relative", ...(side ? { width: "42%", height: "100%" } : { width: "100%", flex: 1, minHeight: 0 }), overflow: "hidden", flexShrink: 0 }}>
                <Img src={resolveAsset(k.src)} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", objectPosition: focus, transform: `scale(${interpolate(t, [k.at, k.at + 8], [1.02, 1.09], clamp)})`, transformOrigin: focus }} />
              </div>
            )}
            {k.number !== undefined && <div style={{ position: "absolute", left: 20 * u, top: 20 * u, width: 92 * u, height: 92 * u, borderRadius: "50%", background: accent, color: "#FFFFFF", fontFamily: heading, fontWeight: 800, fontSize: 54 * u, lineHeight: `${92 * u}px`, textAlign: "center" }}>{k.number}</div>}
            <div style={{ padding: `${24 * u}px ${28 * u}px ${28 * u}px`, ...(side ? { alignSelf: "center" } : { flexShrink: 0 }) }}>
              <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (n > 3 && !side ? 42 : 50) * u, lineHeight: 1.12, color: INK, textWrap: "balance" }}>{k.name}</div>
              {k.note && <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: (n > 3 && !side ? 32 : 36) * u, lineHeight: 1.25, color: k.strong ? accent : MUTED, marginTop: 8 * u, opacity: note, textWrap: "balance" }}>{k.note}</div>}
            </div>
          </div>
        );
      })}
    </Paper>
  );
};
