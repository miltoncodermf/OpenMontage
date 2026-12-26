import React from "react";
import { Img, interpolate } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";
import { BODY, clamp, useScene } from "./scene";
import type { FeedClip } from "./types";

/** A phone that plays a feed of short videos. The interface is generic on purpose: no real app is imitated. */

export const SWIPE = 0.3;
const GOLD = "#FFD21F";

/** How far the feed has been swiped at time t: 0 on the first clip, 1 on the second. */
export const feedPosition = (clips: FeedClip[], t: number) =>
  clips.slice(1).reduce((n, c) => n + interpolate(t, [c.at, c.at + SWIPE], [0, 1], { ...clamp, easing: (x) => 1 - Math.pow(1 - x, 3) }), 0);

const ICONS = [
  "M12 21s-7.5-4.7-9.6-9.2C.8 8.300 3 4.500 6.700 4.500c2.200 0 4 1.300 5.300 3.200 1.300-1.900 3.100-3.200 5.300-3.200 3.700 0 5.900 3.800 4.300 7.300C19.500 16.300 12 21 12 21z",
  "M12 3C6.500 3 2 6.700 2 11.200c0 2.600 1.500 4.900 3.900 6.400L5 22l4.700-2.600c.7.100 1.500.2 2.300.2 5.500 0 10-3.700 10-8.300S17.500 3 12 3z",
  "M13.500 4.200v4.300C6.800 9.400 3.400 13.800 2.500 19.800c2.600-3.900 6-5.700 11-5.700v4.500L22 11.400 13.500 4.200z",
];

/** The shouted words that these clips burn into the picture; `*word*` is yellow. */
const Shout: React.FC<{ text: string; since: number; seconds: number; w: number }> = ({ text, since, seconds, w }) => {
  const words = text.split(/\s+/);
  const size = w * 0.135;
  return (
    <div style={{ position: "absolute", left: "5%", right: "5%", top: "9%", display: "flex", flexWrap: "wrap", justifyContent: "center", gap: `0 ${size * 0.26}px` }}>
      {words.map((word, i) => {
        const p = interpolate(since, [(i / words.length) * seconds, (i / words.length) * seconds + 0.13], [0, 1], clamp);
        const loud = word.startsWith("*");
        return (
          <span key={i} style={{
            fontFamily: BODY, fontWeight: 900, fontSize: size * (loud ? 1.22 : 1), lineHeight: 1.12, letterSpacing: "-0.02em", textTransform: "uppercase", whiteSpace: "nowrap",
            color: loud ? GOLD : "#FFFFFF", WebkitTextStroke: `${size * 0.16}px #000000`, paintOrder: "stroke fill",
            opacity: p, transform: `scale(${interpolate(p, [0, 0.6, 1], [0.4, 1.18, 1])}) rotate(${loud ? -3 : 0}deg)`,
          }}>{word.replace(/\*/g, "")}</span>
        );
      })}
    </div>
  );
};

const Clip: React.FC<{ clip: FeedClip; t: number; until: number; w: number; h: number }> = ({ clip: c, t, until, w, h }) => {
  const since = t - c.at;
  const loud = c.kind === "loud";
  const [fx, fy] = c.focus || [0.5, 0.5];
  // Loud clips punch in and tremble a little; the others only drift.
  const zoom = loud ? 1.12 + 0.3 * Math.exp(-since * 9) + 0.02 * since : 1.04 + 0.012 * since;
  const shake = loud ? Math.exp(-since * 5) : 0;
  const icon = w * 0.1;
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden", background: "#000" }}>
      <Img src={resolveAsset(c.src)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: `${fx * 100}% ${fy * 100}%`, transformOrigin: `${fx * 100}% ${fy * 100}%`,
        transform: `translate(${Math.sin(since * 70) * shake * w * 0.02}px, ${Math.cos(since * 83) * shake * w * 0.02}px) scale(${zoom})`,
        filter: loud ? "saturate(1.5) contrast(1.12)" : c.kind === "dull" ? "saturate(0.35) brightness(0.92)" : c.kind === "great" ? "saturate(1.15) brightness(1.05)" : undefined }} />
      <div style={{ position: "absolute", inset: 0, background: "linear-gradient(180deg, rgba(0,0,0,0.32) 0%, transparent 22%, transparent 66%, rgba(0,0,0,0.5) 100%)" }} />
      {loud && c.mark && (() => {
        const [x, y, r] = c.mark;
        const p = interpolate(since, [0.35, 0.7], [0, 1], clamp);
        return (
          <svg viewBox={`0 0 100 ${(100 * h) / w}`} style={{ position: "absolute", inset: 0 }}>
            <ellipse cx={x * 100} cy={(y * 100 * h) / w} rx={r * 100} ry={r * 92} fill="none" stroke="#FF1F2D" strokeWidth={3.4} strokeLinecap="round" pathLength={1} strokeDasharray="1" strokeDashoffset={1 - p} transform={`rotate(-20 ${x * 100} ${(y * 100 * h) / w})`} />
          </svg>
        );
      })()}
      {c.text && <Shout text={c.text} since={since - 0.06} seconds={c.seconds ?? 1.2} w={w} />}
      <div style={{ position: "absolute", right: w * 0.045, bottom: h * 0.13, display: "flex", flexDirection: "column", alignItems: "center", gap: w * 0.07 }}>
        {ICONS.map((d, i) => (
          <svg key={i} width={icon} height={icon} viewBox="0 0 24 24" style={{ transform: `scale(${i === 0 && c.kind === "great" ? 1 + 0.5 * Math.exp(-Math.pow((since - 0.45) * 6, 2)) : 1})`, filter: "drop-shadow(0 1px 2px rgba(0,0,0,0.5))" }}>
            <path d={d} fill={i === 0 && c.kind === "great" && since > 0.4 ? "#FF2D55" : "#FFFFFF"} />
          </svg>
        ))}
      </div>
      {[0.42, 0.6].map((share, i) => <div key={i} style={{ position: "absolute", left: w * 0.05, bottom: h * (0.075 - i * 0.026), width: w * share, height: h * 0.012, borderRadius: h, background: `rgba(255,255,255,${i ? 0.45 : 0.85})` }} />)}
      <div style={{ position: "absolute", left: 0, right: 0, bottom: h * 0.012, height: h * 0.006, background: "rgba(255,255,255,0.3)" }}>
        <div style={{ height: "100%", width: `${100 * interpolate(since, [0, Math.max(0.5, until - c.at) * 1.6], [0, 1], clamp)}%`, background: "#FFFFFF" }} />
      </div>
    </div>
  );
};

export const Phone: React.FC<{ clips: FeedClip[]; x: number; y: number; h: number; glow?: string; off?: number; grey?: number; touch?: boolean; tilt?: number }> = ({ clips, x, y, h, glow, off = 0, grey = 0, touch = true, tilt = 0 }) => {
  const { t } = useScene();
  const w = h * 0.492;
  const rim = h * 0.0145;
  const pos = feedPosition(clips, t);
  const last = clips.filter((c) => c.at <= t).pop();
  const swipe = last && last !== clips[0] ? (t - last.at) / SWIPE : 9;
  const [sw, sh] = [w - 2 * rim, h - 2 * rim];
  return (
    <div style={{ position: "absolute", left: x - w / 2, top: y - h / 2, width: w, height: h, borderRadius: h * 0.068, padding: rim, boxSizing: "border-box", transform: tilt ? `rotate(${tilt}deg)` : undefined,
      background: "linear-gradient(135deg, #4A4F5A 0%, #14161B 18%, #0B0C10 80%, #3A3F49 100%)", boxShadow: `${glow ? `0 0 ${h * 0.12}px ${glow}, ` : ""}0 ${h * 0.03}px ${h * 0.07}px rgba(10,14,22,0.42), inset 0 0 0 ${Math.max(1, h * 0.0016)}px rgba(255,255,255,0.22)` }}>
      <div style={{ position: "relative", width: sw, height: sh, borderRadius: h * 0.055, overflow: "hidden", background: "#000", filter: grey ? `grayscale(${grey})` : undefined }}>
        {clips.map((c, i) => Math.abs(i - pos) < 1 && (
          <div key={i} style={{ position: "absolute", left: 0, top: (i - pos) * sh, width: sw, height: sh }}>
            <Clip clip={c} t={Math.max(t, c.at)} until={clips[i + 1]?.at ?? c.at + 4} w={sw} h={sh} />
          </div>
        ))}
        {touch && swipe > -0.4 && swipe < 1.25 && (
          <div style={{ position: "absolute", left: "50%", top: `${interpolate(swipe, [0, 1], [76, 30], clamp)}%`, width: sw * 0.17, height: sw * 0.17, marginLeft: -sw * 0.085, borderRadius: "50%", background: "rgba(255,255,255,0.42)", boxShadow: "0 0 0 2px rgba(255,255,255,0.75)", opacity: interpolate(swipe, [-0.4, 0, 1, 1.25], [0, 1, 1, 0], clamp) }} />
        )}
        <div style={{ position: "absolute", inset: 0, background: "#050608", opacity: off }} />
        <div style={{ position: "absolute", inset: 0, background: "linear-gradient(115deg, rgba(255,255,255,0.13) 0%, rgba(255,255,255,0.03) 26%, transparent 27%)", opacity: 0.35 + 0.65 * off }} />
      </div>
      <div style={{ position: "absolute", left: "50%", top: rim * 1.75, width: w * 0.24, height: h * 0.021, marginLeft: -w * 0.12, borderRadius: h, background: "#000" }} />
    </div>
  );
};
