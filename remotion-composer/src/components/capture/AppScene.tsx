import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Template, UI, layoutOf } from "./templates";
import type { AppSpec, AppStep, Rect } from "./types";

/**
 * AppScene: an imitation app screen with a camera operator. The camera follows typing and streaming text by itself;
 * `focus` steps push in on a target and dim the rest, `wide` pulls back.
 */

const W = 1920;
const H = 1080;
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const FOCUS_SECONDS = 2.4;

type View = { x: number; y: number; z: number };
const WIDE: View = { x: W / 2, y: H / 2, z: 1 };

const viewOf = (r: Rect, zoom?: number): View => {
  const z = zoom ?? Math.max(1, Math.min(2.1, (W * 0.72) / r.w, (H * 0.6) / r.h));
  // Stay inside the frame so the camera never looks past the wallpaper.
  const x = Math.min(Math.max(r.x + r.w / 2, W / 2 / z), W - W / 2 / z);
  const y = Math.min(Math.max(r.y + r.h / 2, H / 2 / z), H - H / 2 / z);
  return { x, y, z };
};

const activeFocus = (steps: AppStep[], t: number) => {
  let found: Extract<AppStep, { kind: "focus" }> | undefined;
  for (const s of steps) {
    if (s.at > t) continue;
    if (s.kind === "focus") found = t < s.at + (s.seconds ?? FOCUS_SECONDS) ? s : undefined;
    if (s.kind === "wide") found = undefined;
  }
  return found;
};

const wanted = (app: AppSpec, steps: AppStep[], t: number): View => {
  const layout = layoutOf(app, t);
  const focus = activeFocus(steps, t);
  if (focus) {
    const r = layout.targets[focus.target];
    if (!r) throw new Error(`app_scene ${app.template}: no target "${focus.target}" on screen at ${focus.at}s`);
    return viewOf(r, focus.zoom);
  }
  return layout.follow ? viewOf(layout.follow, 1.45) : WIDE;
};

/** The camera is the average of where it wanted to be over the last 0.8 s: smooth moves, and no state between frames. */
const cameraAt = (app: AppSpec, steps: AppStep[], t: number): View => {
  const n = 16;
  const sum = { x: 0, y: 0, z: 0, k: 0 };
  for (let i = 0; i < n; i++) {
    const v = wanted(app, steps, Math.max(0, t - (i / n) * 0.8));
    const k = Math.sin((Math.PI * (i + 0.5)) / n);
    sum.x += v.x * k; sum.y += v.y * k; sum.z += v.z * k; sum.k += k;
  }
  return { x: sum.x / sum.k, y: sum.y / sum.k, z: sum.z / sum.k };
};

const Pointer: React.FC<{ app: AppSpec; steps: AppStep[]; t: number; accent: string }> = ({ app, steps, t, accent }) => {
  const clicks = steps.filter((s): s is Extract<AppStep, { kind: "click" }> => s.kind === "click");
  if (!clicks.length || t < clicks[0].at - 1 || t > clicks[clicks.length - 1].at + 1.5) return null;
  const point = (s: { target: string; at: number }) => {
    const r = layoutOf(app, s.at).targets[s.target];
    if (!r) throw new Error(`app_scene ${app.template}: no target "${s.target}" on screen at ${s.at}s`);
    return { x: r.x + Math.min(r.w * 0.5, 260), y: r.y + r.h * 0.55 };
  };
  let from = { x: 1500, y: 980 };
  let pos = from;
  for (const s of clicks) {
    const to = point(s);
    const p = clamp01((t - (s.at - 0.7)) / 0.7);
    const e = p * p * (3 - 2 * p);
    pos = { x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e - Math.sin(Math.PI * e) * 40 };
    if (p < 1) break;
    from = to;
  }
  return (
    <>
      {clicks.map((s, i) => {
        const p = clamp01((t - s.at) / 0.55);
        if (p <= 0 || p >= 1) return null;
        const at = point(s);
        const size = 24 + p * 130;
        return <div key={i} style={{ position: "absolute", left: at.x - size / 2, top: at.y - size / 2, width: size, height: size, borderRadius: "50%", border: `6px solid ${accent}`, boxSizing: "border-box", opacity: 1 - p }} />;
      })}
      <svg width={46} height={56} viewBox="0 0 16 20" style={{ position: "absolute", left: pos.x - 5, top: pos.y - 5, filter: "drop-shadow(0 4px 6px rgba(0,0,0,0.35))" }}>
        <path d="M2 2 L2 16 L6 12 L8.5 17 L10.5 16 L8 11 L13 11 Z" fill="#111111" stroke="#FFFFFF" strokeWidth={1.3} strokeLinejoin="round" />
      </svg>
    </>
  );
};

const pop = (t: number, at: number, seconds: number) => Math.min(clamp01((t - at) / 0.22), clamp01((at + seconds - t) / 0.22));

export const AppScene: React.FC<{ app: AppSpec; accentColor: string }> = ({ app, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const steps = app.steps ?? [];
  const cam = cameraAt(app, steps, t);
  const z = cam.z * (1 + 0.004 * t); // slow drift, so a hold is never a dead still
  const targets = layoutOf(app, t).targets;
  const focus = activeFocus(steps, t);
  const fr = focus && targets[focus.target];
  const dark = app.template === "control";
  const pill: React.CSSProperties = { padding: "14px 28px", borderRadius: 14, background: "rgba(16,18,23,0.92)", color: "#FFFFFF", fontFamily: UI, fontWeight: 700, fontSize: 38 };
  const scale = Math.min(width / W, height / H);

  return (
    <AbsoluteFill style={{ overflow: "hidden", background: dark ? "#0E1118" : "#E9EDF4", alignItems: "center", justifyContent: "center" }}>
      {!dark && <AbsoluteFill style={{ background: `radial-gradient(circle at 20% 15%, ${accentColor}66, transparent 55%), radial-gradient(circle at 85% 90%, ${accentColor}4D, transparent 50%)` }} />}
      <div style={{ width: W, height: H, flexShrink: 0, position: "relative", transform: `scale(${scale})` }}>
        <div style={{ position: "absolute", inset: 0, transformOrigin: "0 0", transform: `translate(${W / 2 - cam.x * z}px, ${H / 2 - cam.y * z}px) scale(${z})` }}>
          <Template app={app} t={t} accent={accentColor} />
          {focus && fr && (() => {
            const p = pop(t, focus.at, focus.seconds ?? FOCUS_SECONDS);
            return (
              <>
                <div style={{ position: "absolute", left: fr.x - 10, top: fr.y - 8, width: fr.w + 20, height: fr.h + 16, borderRadius: 14, boxSizing: "border-box", border: `5px solid ${accentColor}`, boxShadow: `0 0 0 4000px rgba(14,17,24,${0.42 * p})`, opacity: p }} />
                {focus.label && <div style={{ ...pill, position: "absolute", left: fr.x - 10, top: fr.y + fr.h + 22, fontSize: 32, opacity: p }}>{focus.label}</div>}
              </>
            );
          })()}
          {steps.map((s, i) => {
            const r = s.kind === "note" ? targets[s.target] : undefined;
            if (s.kind !== "note" || !r || t < s.at || t > s.at + (s.seconds ?? 2.5)) return null;
            const p = pop(t, s.at, s.seconds ?? 2.5);
            return (
              <div key={i} style={{ position: "absolute", left: r.x + Math.min(40, r.w / 4), top: r.y + r.h + 22, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>
                <div style={{ width: 0, height: 0, marginLeft: 26, borderLeft: "15px solid transparent", borderRight: "15px solid transparent", borderBottom: `18px solid ${accentColor}` }} />
                <div style={{ ...pill, background: accentColor, color: "#FFFFFF", fontSize: 32, whiteSpace: "nowrap" }}>{s.text}</div>
              </div>
            );
          })}
          <Pointer app={app} steps={steps} t={t} accent={accentColor} />
        </div>
        {steps.map((s, i) => {
          if (s.kind !== "keys" && s.kind !== "badge" && s.kind !== "speed") return null;
          const secs = s.seconds ?? 2;
          if (t < s.at || t > s.at + secs) return null;
          const p = pop(t, s.at, secs);
          if (s.kind === "keys") {
            return (
              <div key={i} style={{ position: "absolute", left: 0, right: 0, bottom: 110, display: "flex", justifyContent: "center", gap: 20, opacity: p, transform: `translateY(${(1 - p) * 30}px)` }}>
                {s.keys.map((k) => <div key={k} style={{ minWidth: 60, padding: "24px 34px", textAlign: "center", borderRadius: 20, background: "#FFFFFF", border: "3px solid #C9CFDA", borderBottomWidth: 12, fontFamily: UI, fontSize: 60, fontWeight: 700, color: "#1C2027" }}>{k}</div>)}
              </div>
            );
          }
          if (s.kind === "badge") {
            return (
              <div key={i} style={{ ...pill, position: "absolute", left: 50, top: 46, display: "flex", alignItems: "center", gap: 20, opacity: p, transform: `translateX(${(1 - p) * -40}px)` }}>
                <span style={{ width: 60, height: 60, borderRadius: 30, background: accentColor, textAlign: "center", lineHeight: "60px" }}>{s.n}</span>{s.text}
              </div>
            );
          }
          return <div key={i} style={{ ...pill, position: "absolute", right: 50, top: 46, opacity: p }}>▶▶ {s.text}</div>;
        })}
      </div>
    </AbsoluteFill>
  );
};
