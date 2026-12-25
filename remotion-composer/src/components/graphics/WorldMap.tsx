import React, { useMemo } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
// @ts-ignore - the packages ship no types here
import { geoEquirectangular, geoGraticule10, geoPath } from "d3-geo";
// @ts-ignore
import { feature } from "topojson-client";
import { CJK } from "../../lib/language";
import world from "world-atlas/countries-110m.json";
import type { Bounds, MapContent, Tone } from "./types";

const COUNTRIES: any[] = (feature(world as any, (world as any).objects.countries) as any).features;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = Easing.bezier(0.4, 0, 0.15, 1);
const FONT = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;

export const TONES: Record<Exclude<Tone, "accent">, string> = { warm: "#FF5A3C", cool: "#4DB5FF", wet: "#1FC7A8", dry: "#F2A93B" };
export const toneColour = (tone: Tone | undefined, accent: string) => (!tone || tone === "accent" ? accent : TONES[tone]);

/** Full-frame world map drawn offline from Natural Earth outlines, with a camera, spreading areas and flowing arrows. */
export const WorldMap: React.FC<{ content: MapContent; accent: string }> = ({ content, accent }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  const u = Math.min(W, H) / 1080;
  const t = frame / fps;
  const centre = content.centerLon ?? 0;
  // The whole globe is as tall as the frame at zoom 1; it is always at least as wide.
  const k = Math.max(H / 180, W / 360);
  const mw = 360 * k;
  const mh = 180 * k;
  const px = (lon: number) => mw / 2 + ((((lon - centre) % 360) + 540) % 360 - 180) * k;
  const py = (lat: number) => mh / 2 - lat * k;

  const land = useMemo(() => {
    const projection = geoEquirectangular().rotate([-centre, 0]).scale((k * 180) / Math.PI).translate([mw / 2, mh / 2]).precision(0.1);
    const path = geoPath(projection);
    return { grid: path(geoGraticule10()) || "", shapes: COUNTRIES.map((c) => ({ name: c.properties.name as string, d: path(c) || "" })) };
  }, [centre, k, mw, mh]);

  // Camera: hold each view, glide to the next, and keep drifting so the map is never a still.
  const views = [...content.views].sort((a, b) => a.at - b.at);
  let cam = { x: px(views[0].lon), y: py(views[0].lat), z: views[0].zoom };
  for (const v of views.slice(1)) {
    const p = interpolate(t, [v.at, v.at + (v.seconds ?? 1.4)], [0, 1], { ...clamp, easing: ease });
    cam = { x: cam.x + (px(v.lon) - cam.x) * p, y: cam.y + (py(v.lat) - cam.y) * p, z: cam.z * Math.pow(v.zoom / cam.z, p) };
  }
  // Upright, the map keeps the width of the wide picture: it becomes a band across the frame when that is wider than it is tall.
  const tall = H > W;
  const wide = (Math.max(1080 / 180, 1920 / 360) * 1080) / 1920; // pixels a degree that show the same width on this canvas
  const z = (tall ? Math.max((wide * u * cam.z) / k, W / mw) : Math.max(1, cam.z)) * interpolate(frame, [0, durationInFrames], [1, 1.06], clamp);
  const cx = Math.min(Math.max(cam.x, W / 2 / z), mw - W / 2 / z);
  const cy = H / z >= mh ? mh / 2 : Math.min(Math.max(cam.y, H / 2 / z), mh - H / 2 / z);
  const sx = (x: number) => W / 2 + (x - cx) * z;
  const sy = (y: number) => H / 2 + (y - cy) * z;

  const shown = (at: number, until?: number, secs = 0.5) =>
    interpolate(t, [at, at + secs], [0, 1], clamp) * (until === undefined ? 1 : interpolate(t, [until, until + 0.4], [1, 0], clamp));
  const box = (b: Bounds) => {
    const span = (((b[2] - b[0]) % 360) + 360) % 360;
    return { x: px(b[0]) + (span / 2) * k, y: py((b[1] + b[3]) / 2), rx: (span / 2) * k, ry: ((b[3] - b[1]) / 2) * k };
  };

  const labels: React.ReactNode[] = [];
  const label = (key: string, x: number, y: number, text: string, opacity: number, colour: string) =>
    labels.push(
      <div key={key} style={{ position: "absolute", left: x, top: y, transform: `translate(-50%, -50%) translateY(${(1 - opacity) * 14 * u}px)`, opacity, whiteSpace: "nowrap", padding: `${8 * u}px ${20 * u}px`, borderRadius: 10 * u, background: "rgba(8,20,34,0.82)", borderBottom: `${5 * u}px solid ${colour}`, color: "#FFFFFF", fontFamily: FONT, fontWeight: 700, fontSize: 38 * u }}>
        {text}
      </div>,
    );

  const areas = (content.areas || []).map((a, i) => {
    const from = box(a.bounds);
    const to = a.to ? box(a.to.bounds) : from;
    const p = a.to ? interpolate(t, [a.to.at, a.to.at + a.to.seconds], [0, 1], { ...clamp, easing: Easing.inOut(Easing.quad) }) : 0;
    const mix = (key: keyof typeof from) => from[key] + (to[key] - from[key]) * p;
    const o = shown(a.at, a.until);
    const breathe = 1 + 0.03 * Math.sin(t * 2.2 + i);
    const e = { x: mix("x"), y: mix("y"), rx: mix("rx") * breathe, ry: mix("ry") * breathe };
    if (a.label) label(`a${i}`, sx(e.x), sy(e.y), a.label, o, toneColour(a.tone, accent));
    return <ellipse key={i} cx={e.x} cy={e.y} rx={e.rx} ry={e.ry} fill={`url(#tone-${a.tone})`} opacity={o} />;
  });

  const arrows = (content.arrows || []).map((a, i) => {
    const [x1, y1, x2, y2] = [sx(px(a.from[0])), sy(py(a.from[1])), sx(px(a.to[0])), sy(py(a.to[1]))];
    const grow = interpolate(t, [a.at, a.at + 0.7], [0, 1], { ...clamp, easing: ease });
    const o = shown(a.at, a.until, 0.2);
    const [ex, ey] = [x1 + (x2 - x1) * grow, y1 + (y2 - y1) * grow];
    const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
    const w = (a.weak ? 7 : 13) * u;
    if (a.label) label(`w${i}`, (x1 + x2) / 2, (y1 + y2) / 2 - 58 * u, a.label, o, "#FFFFFF");
    return (
      <g key={i} opacity={o * (a.weak ? 0.75 : 1)}>
        <line x1={x1} y1={y1} x2={ex} y2={ey} stroke="#FFFFFF" strokeWidth={w} strokeLinecap="round" strokeDasharray={`${34 * u} ${26 * u}`} strokeDashoffset={-t * (a.weak ? 50 : 150) * u} />
        <polygon points={`0,${-2.2 * w} ${3.4 * w},0 0,${2.2 * w}`} fill="#FFFFFF" transform={`translate(${ex} ${ey}) rotate(${angle})`} />
      </g>
    );
  });

  const lit = new Map((content.countries || []).map((c) => [c.name, c]));
  for (const c of content.countries || []) {
    if (!c.label) continue;
    const f = COUNTRIES.find((x) => x.properties.name === c.name);
    if (!f) throw new Error(`map: no country named "${c.name}"`);
    const [lon, lat] = mainCentre(f);
    label(`c${c.name}`, sx(px(lon)), sy(py(lat)), c.label, shown(c.at), toneColour(c.tone, accent));
  }

  return (
    <AbsoluteFill style={{ background: "#0E2F4F", overflow: "hidden" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        <defs>
          {[...Object.entries(TONES), ["accent", accent]].map(([name, colour]) => (
            <radialGradient key={name} id={`tone-${name}`}>
              <stop offset="0%" stopColor={colour} stopOpacity={0.95} />
              <stop offset="55%" stopColor={colour} stopOpacity={0.75} />
              <stop offset="100%" stopColor={colour} stopOpacity={0} />
            </radialGradient>
          ))}
        </defs>
        <g transform={`translate(${W / 2 - cx * z} ${H / 2 - cy * z}) scale(${z})`}>
          <path d={land.grid} fill="none" stroke="#FFFFFF" strokeOpacity={0.09} strokeWidth={1.5 / z} />
          {areas}
          {land.shapes.map((s, i) => {
            const c = lit.get(s.name);
            return (
              <React.Fragment key={i}>
                <path d={s.d} fill="#D9D3C4" stroke="#0E2F4F" strokeOpacity={0.45} strokeWidth={1.4 / z} />
                {c && <path d={s.d} fill={toneColour(c.tone, accent)} opacity={shown(c.at)} />}
              </React.Fragment>
            );
          })}
        </g>
        {arrows}
        {(content.points || []).map((p, i) => {
          const o = shown(p.at, undefined, 0.3);
          const [x, y] = [sx(px(p.lon)), sy(py(p.lat))];
          label(`p${i}`, x, y - 56 * u, p.label, o, accent);
          return (
            <g key={i} opacity={o}>
              <circle cx={x} cy={y} r={(12 + 22 * ((Math.max(0, t - p.at) * 0.7) % 1)) * u} fill="none" stroke={accent} strokeWidth={4 * u} opacity={1 - ((Math.max(0, t - p.at) * 0.7) % 1)} />
              <circle cx={x} cy={y} r={12 * u} fill={accent} stroke="#FFFFFF" strokeWidth={4 * u} />
            </g>
          );
        })}
      </svg>
      {labels}
    </AbsoluteFill>
  );
};

/** Centre of a country's largest piece, so overseas territories do not pull the label into the sea. */
function mainCentre(f: any): [number, number] {
  const rings: [number, number][][] = f.geometry.type === "Polygon" ? [f.geometry.coordinates[0]] : f.geometry.coordinates.map((p: any) => p[0]);
  const size = (r: [number, number][]) => {
    const [xs, ys] = [r.map((c) => c[0]), r.map((c) => c[1])];
    return (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys));
  };
  const r = rings.reduce((a, b) => (size(b) > size(a) ? b : a));
  const [xs, ys] = [r.map((c) => c[0]), r.map((c) => c[1])];
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
}
