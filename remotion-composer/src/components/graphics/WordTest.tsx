import React from "react";
import { interpolate } from "remotion";
import { BODY, clamp, INK, MUTED, Paper, type Skin, useScene } from "./scene";
import type { WordTestContent } from "./types";

const [GOOD, BAD] = ["#1B7F4B", "#C62F2F"];

/** The lab job of a memory study: words pass by on a screen, and one of them needs a special key. */
export const WordTest: React.FC<Skin & { content: WordTestContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, pop } = useScene();
  const now = c.words.filter((w) => w.at <= t).pop();
  const since = now ? t - now.at : 0;
  const pressed = now?.press !== undefined ? interpolate(t, [now.press, now.press + 0.08, now.press + 0.3, now.press + 0.42], [0, 1, 1, 0], clamp) : 0;
  const answered = now?.press !== undefined && t >= now.press;
  const s = tall ? { w: 0.86 * W, h: 0.34 * H, x: 0.07 * W, y: 0.09 * H } : { w: (c.score ? 0.5 : 0.62) * W, h: 0.5 * H, x: (c.score ? 0.05 : 0.19) * W, y: 0.055 * H };
  const key = (text: string, special: boolean, down: number) => (
    <div style={{ flex: special ? 1.15 : 1, height: 112 * u, borderRadius: 18 * u, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: BODY, fontWeight: 800, fontSize: 36 * u, color: special ? "#FFFFFF" : INK, background: special ? accent : "#FFFFFF",
      boxShadow: `0 ${(1 - down) * 12 * u}px 0 ${special ? "rgba(0,0,0,0.35)" : "rgba(22,24,29,0.28)"}, 0 ${18 * u}px ${30 * u}px rgba(10,14,22,0.16)`, transform: `translateY(${down * 12 * u}px)`, border: `${2 * u}px solid rgba(22,24,29,0.12)` }}>{text}</div>
  );
  const plain = now && !now.target ? interpolate(since, [0.28, 0.34, 0.5, 0.6], [0, 1, 1, 0], clamp) : 0;
  return (
    <Paper accent={accent}>
      <div style={{ position: "absolute", left: s.x, top: s.y, width: s.w, height: s.h, borderRadius: 26 * u, background: "linear-gradient(145deg, #3B404B, #15171C 30%, #0D0F13)", padding: 20 * u, boxSizing: "border-box", boxShadow: `0 ${24 * u}px ${60 * u}px rgba(10,14,22,0.35)` }}>
        <div style={{ position: "relative", width: "100%", height: "100%", borderRadius: 12 * u, background: "#F7F7F5", display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
          {now && <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 132 * u * (tall ? 0.92 : 1), letterSpacing: "0.04em", color: now.target ? accent : INK, opacity: interpolate(since, [0, 0.07], [0, 1], clamp) }}>{now.text}</div>}
          {now?.target && answered && <div style={{ position: "absolute", right: 34 * u, top: 26 * u, width: 92 * u, height: 92 * u, borderRadius: "50%", background: now.ok === false ? BAD : GOOD, color: "#FFF", fontFamily: BODY, fontWeight: 900, fontSize: 58 * u, lineHeight: `${92 * u}px`, textAlign: "center", transform: `scale(${pop(now.press!)})` }}>{now.ok === false ? "✕" : "✓"}</div>}
        </div>
      </div>
      <div style={{ position: "absolute", left: s.x, width: s.w, top: s.y + s.h + 46 * u, display: "flex", gap: 24 * u }}>
        {key(c.keys[0], false, plain && now?.word !== false ? plain : 0)}
        {key(c.keys[1], false, plain && now?.word === false ? plain : 0)}
        {key(c.keys[2], true, pressed)}
      </div>
      {c.score && (
        <div style={{ position: "absolute", ...(tall ? { left: 0.07 * W, width: 0.86 * W, top: 0.565 * H } : { left: 0.6 * W, width: 0.36 * W, top: 0.1 * H }), opacity: go(c.score.at - 0.2, 0.4) }}>
          <div style={{ fontFamily: BODY, fontWeight: 700, fontSize: 44 * u, lineHeight: 1.2, color: MUTED }}>{c.score.label}</div>
          <div style={{ fontFamily: heading, fontWeight: 800, fontSize: (tall ? 150 : 210) * u, lineHeight: 1, letterSpacing: "-0.03em", color: c.score.low ? BAD : GOOD }}>{Math.round(interpolate(t, [c.score.at, c.score.at + 0.9], [0, c.score.share], clamp))}%</div>
          <div style={{ display: "flex", gap: 14 * u, marginTop: 24 * u, flexWrap: "wrap" }}>
            {Array.from({ length: 10 }, (_, i) => {
              const fill = Math.max(0, Math.min(1, (interpolate(t, [c.score!.at, c.score!.at + 0.9], [0, c.score!.share], clamp) - i * 10) / 10));
              return <div key={i} style={{ width: (tall ? 78 : 112) * u, height: (tall ? 78 : 112) * u, borderRadius: "50%", border: `${5 * u}px solid ${c.score!.low ? BAD : GOOD}`, boxSizing: "border-box", background: `linear-gradient(90deg, ${c.score!.low ? BAD : GOOD} ${fill * 100}%, transparent ${fill * 100}%)` }} />;
            })}
          </div>
        </div>
      )}
    </Paper>
  );
};
