import React from "react";
import { Easing, Img, interpolate } from "remotion";
import { useWords } from "../../lib/language";
import { resolveAsset } from "../../lib/resolveAsset";
import { BODY, clamp, Paper, type Skin, Title, useScene } from "./scene";
import type { AgendaContent } from "./types";

const inOut = Easing.inOut(Easing.cubic);
const DARK = "rgb(16,18,24)";

/** The chapters of the video as photo strips. At the start they open one by one as they are named. Before a chapter the same board comes back: that strip opens wide, the finished ones are ticked. */
export const Agenda: React.FC<Skin & { content: AgendaContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go } = useScene();
  const words = useWords();
  const n = c.chapters.length;
  const top = c.title ? (tall ? 0.16 : 0.165) * H : (tall ? 0.06 : 0.055) * H;
  const area = { x: (tall ? 50 : 70) * u, y: top, w: W - (tall ? 100 : 140) * u, h: (tall ? 0.76 : 0.775) * H - top };
  const gap = 14 * u;
  const room = (tall ? area.h : area.w) - gap * (n - 1);
  const wide = tall ? 0.5 : 0.62; // share of the open strip
  const open = c.current ? interpolate(t, [c.at ?? 0.15, (c.at ?? 0.15) + 0.8], [0, 1], { ...clamp, easing: inOut }) : 0;
  const sizes = c.chapters.map((_, i) => room * (1 / n + open * ((i + 1 === c.current ? wide : (1 - wide) / (n - 1)) - 1 / n)));
  return (
    <Paper accent={accent}>
      {c.title && <Title text={c.title} heading={heading} />}
      {c.chapters.map((k, i) => {
        const before = sizes.slice(0, i).reduce((a, b) => a + b, 0) + gap * i;
        const box = tall ? { left: area.x, top: area.y + before, width: area.w, height: sizes[i] } : { left: area.x + before, top: area.y, width: sizes[i], height: area.h };
        const now = i + 1 === c.current;
        const done = c.current !== undefined && i + 1 < c.current;
        const shown = c.current ? 1 : go(k.at ?? 0, 0.55);
        const big = now ? open : 0;
        const focus = k.focus ? `${k.focus[0] * 100}% ${k.focus[1] * 100}%` : "50% 40%";
        const badge = (tall ? 78 : 84) * u;
        return (
          <div key={i} style={{ position: "absolute", ...box, borderRadius: 24 * u, overflow: "hidden", background: "rgba(22,24,29,0.08)", boxShadow: shown > 0.5 ? `0 ${14 * u}px ${36 * u}px rgba(10,14,22,0.2)` : undefined }}>
            <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: heading, fontWeight: 800, fontSize: 170 * u, color: "rgba(22,24,29,0.2)" }}>{i + 1}</div>
            <div style={{ position: "absolute", inset: 0, clipPath: `inset(${(1 - shown) * 100}% 0 0 0)`, background: tall ? DARK : undefined }}>
              {/* Upright strips are flat: the photo stands right of the name until its strip opens. */}
              <Img src={resolveAsset(k.src)} style={{ position: "absolute", top: 0, right: 0, width: `${tall ? 64 + 36 * big : 100}%`, height: "100%", objectFit: "cover", objectPosition: focus, transform: `scale(${1.02 + 0.008 * Math.max(0, t - (k.at ?? 0))})`, transformOrigin: focus,
                filter: c.current && !now ? `grayscale(${(done ? 1 : 0.65) * open}) brightness(${1 - (done ? 0.35 : 0.25) * open})` : undefined }} />
              {tall && <div style={{ position: "absolute", inset: 0, opacity: 1 - big, background: `linear-gradient(to right, ${DARK} 36%, rgba(16,18,24,0.5) 54%, rgba(16,18,24,0) 74%)` }} />}
              <div style={{ position: "absolute", inset: 0, opacity: tall ? big : 1, background: "linear-gradient(to top, rgba(10,12,18,0.86) 0%, rgba(10,12,18,0.42) 30%, rgba(10,12,18,0) 62%)" }} />
              <div style={{ position: "absolute", left: 22 * u, top: tall && !now ? "50%" : 22 * u, width: badge, height: badge, borderRadius: "50%", background: done ? "rgba(255,255,255,0.92)" : accent, color: done ? "#1B7F4B" : "#FFFFFF", fontFamily: heading, fontWeight: 800, fontSize: 46 * u, lineHeight: `${badge}px`, textAlign: "center", transform: tall && !now ? "translateY(-50%)" : undefined }}>{done ? "✓" : i + 1}</div>
              {/* The short name on every strip; it gives way when a strip closes or when the full title takes its place. */}
              <div style={{ position: "absolute", ...(tall ? { left: badge + 50 * u, right: 24 * u, top: "50%", transform: "translateY(-50%)" } : { left: 24 * u, width: room / n - 40 * u, bottom: 26 * u }), fontFamily: heading, fontWeight: 800, fontSize: (tall ? 50 : n > 4 ? 44 : 50) * u, lineHeight: 1.1, color: "#FFFFFF", opacity: tall && !now ? 1 : interpolate(open, [0, 0.4], [1, 0], clamp) }}>{k.name}</div>
              {now && (
                <div style={{ position: "absolute", left: (tall ? 40 : 44) * u, width: (tall ? area.w : area.w * wide) - 90 * u, bottom: (tall ? 34 : 40) * u, color: "#FFFFFF", opacity: interpolate(big, [0.55, 1], [0, 1], clamp), transform: `translateY(${(1 - big) * 40 * u}px)` }}>
                  <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 42 * u, opacity: 0.85 }}>{words("Chapter #").replace("#", String(i + 1))}</div>
                  <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (tall ? 82 : 100) * u, lineHeight: 1.06, marginTop: 6 * u, textWrap: "balance" }}>{k.title || k.name}</div>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </Paper>
  );
};
