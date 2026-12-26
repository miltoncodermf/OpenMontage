import React from "react";
import { AbsoluteFill, Easing, Freeze, Img, interpolate, OffthreadVideo, useCurrentFrame, useVideoConfig } from "remotion";
import { CJK, useWords } from "../../lib/language";
import { resolveAsset } from "../../lib/resolveAsset";
import type { CreditRow, CreditsContent } from "./types";

const BODY = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
const TITLES = { sources: "Sources", media: "Pictures and clips" } as const;
const twoLines: React.CSSProperties = { display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2, overflow: "hidden" };

/** The frame of the clip that was credited, so viewers can tell which one is meant. */
const Picture: React.FC<{ picture: NonNullable<CreditRow["picture"]>; u: number }> = ({ picture: p, u }) => {
  const { fps } = useVideoConfig();
  const fit = { width: "100%", height: "100%", objectFit: "cover" as const, display: "block" };
  const src = resolveAsset(p.src);
  return (
    <div style={{ flex: "none", width: 132 * u, height: 74 * u, borderRadius: 8 * u, overflow: "hidden", background: "#232833" }}>
      {/\.(png|jpe?g|webp)$/i.test(p.src) ? <Img src={src} style={fit} /> : <Freeze frame={0}><OffthreadVideo muted src={src} startFrom={Math.round(p.seconds * fps)} style={fit} /></Freeze>}
    </div>
  );
};

/** Closing screen, filled by lib/end_card.py: who said it, and who filmed it. */
export const Credits: React.FC<{ content: CreditsContent; accent: string; heading: string }> = ({ content: c, accent, heading }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H } = useVideoConfig();
  const words = useWords();
  const tall = H > W;
  const u = Math.min(W, H) / 1080;
  const side = (tall ? 70 : 100) * u;
  const go = (at: number, seconds = 0.45) => interpolate(frame / fps, [at, at + seconds], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  let n = 0;
  return (
    <AbsoluteFill style={{ background: "#12151C", color: "#FFFFFF", fontFamily: BODY }}>
      <AbsoluteFill style={{ background: `radial-gradient(120% 90% at 0% 0%, ${accent}, transparent 62%)`, opacity: 0.42 }} />
      <div style={{ position: "absolute", left: side, right: side, top: (tall ? 130 : 76) * u, display: "flex", flexDirection: tall ? "column" : "row", gap: (tall ? 34 : 90) * u }}>
        {c.sections.map((s) => (
          <div key={s.kind} style={{ flex: tall ? "none" : 1, minWidth: 0 }}>
            <div style={{ fontFamily: heading, fontWeight: 800, fontSize: 54 * u, lineHeight: 1.1, paddingBottom: 14 * u }}>{words(TITLES[s.kind])}</div>
            <div style={{ height: 5 * u, width: `${100 * go(0.05, 0.7)}%`, background: accent, borderRadius: 3 * u, marginBottom: 20 * u }} />
            {s.rows.map((r, i) => {
              const p = go(0.15 + 0.09 * n++);
              const more = [r.by, r.detail].filter(Boolean).join(" · ");
              return c.dense ? (
                <div key={i} style={{ marginBottom: 14 * u, opacity: p, transform: `translateY(${(1 - p) * 18 * u}px)`, fontSize: 27 * u, lineHeight: 1.32, color: "#C3CAD6" }}>
                  <span style={{ fontWeight: 700, color: "#FFFFFF" }}>{r.name}</span>{more && `\u2002${more}`}
                </div>
              ) : (
                <div key={i} style={{ display: "flex", alignItems: "center", gap: 22 * u, marginBottom: 18 * u, opacity: p, transform: `translateY(${(1 - p) * 18 * u}px)` }}>
                  {r.picture && <Picture picture={r.picture} u={u} />}
                  <div style={{ minWidth: 0 }}>
                    <div style={{ ...twoLines, fontWeight: 700, fontSize: 32 * u, lineHeight: 1.16 }}>{r.name}</div>
                    <div style={{ ...twoLines, fontWeight: 500, fontSize: 27 * u, lineHeight: 1.3, color: "#C3CAD6" }}>{more}</div>
                  </div>
                </div>
              );
            })}
          </div>
        ))}
      </div>
      {c.note && <div style={{ position: "absolute", left: side, right: side, bottom: (tall ? 200 : 48) * u, fontWeight: 600, fontSize: 29 * u, opacity: go(0.15 + 0.09 * n) }}>{c.note}</div>}
    </AbsoluteFill>
  );
};
