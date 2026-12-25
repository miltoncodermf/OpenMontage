import { ThreeCanvas } from "@remotion/three";
import React, { useMemo } from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { clamp, Flow, FONT, glide, makeCamera, Pill, project, ramp, rnd } from "./three3d";
import type { OceanSectionContent } from "./types";

const HALF = 3; // the ocean runs from x = -3 (west) to x = 3 (east)
const DEEP = 1.15; // as far down as the colours change; an upright picture shows more of the deep below
const DEPTH = 1.7;
const COLD = [18, 62, 128];
const MILD = [38, 150, 190];
const WARM = [255, 104, 48];
const HOT = [255, 196, 84];
const mix = (a: number[], b: number[], p: number) => a.map((v, i) => v + (b[i] - v) * Math.max(0, Math.min(1, p)));
const smooth = (a: number, b: number, v: number) => { const p = Math.max(0, Math.min(1, (v - a) / (b - a))); return p * p * (3 - 2 * p); };

const PUFFS = Array.from({ length: 46 }, (_, i) => ({ x: (rnd(i) - 0.5) * 2, y: rnd(i + 40) * 0.42 * (1 - Math.abs(rnd(i) - 0.5)), z: (rnd(i + 80) - 0.5) * 0.9, r: 0.13 + (0.2 - 0.22 * Math.abs(rnd(i) - 0.5)) * (0.5 + 0.7 * rnd(i + 120)) }));
const DROPS = Array.from({ length: 150 }, (_, i) => ({ x: (rnd(i + 200) - 0.5) * 1.9, z: (rnd(i + 400) - 0.5) * 1.1, p: rnd(i + 600), v: 0.9 + rnd(i + 800) * 0.5 }));

const Hill: React.FC<{ x: number; z: number; r: number; h: number; colour: string; snow?: boolean }> = ({ x, z, r, h, colour, snow }) => (
  <group position={[x, 0.08, z]}>
    <mesh position={[0, h / 2, 0]} rotation={[0, x * 9 + z * 5, 0]}>
      <coneGeometry args={[r, h, 9, 1]} />
      <meshStandardMaterial color={colour} flatShading roughness={0.95} />
    </mesh>
    {snow && (
      <mesh position={[0, h * 0.86, 0]} rotation={[0, x * 9 + z * 5, 0]}>
        <coneGeometry args={[r * 0.3, h * 0.3, 9, 1]} />
        <meshStandardMaterial color="#F4F8FF" flatShading roughness={0.8} />
      </mesh>
    )}
  </group>
);

/** The fish keep to the cold water, so they go deeper when warm water arrives. */
const Fish: React.FC<{ i: number; t: number; x: number; sink: number; opacity: number; big: number }> = ({ i, t, x, sink, opacity, big }) => {
  const phase = rnd(i) * 6.28;
  return (
    <group position={[x + Math.sin(t * 0.7 + phase) * 0.25 + (rnd(i + 9) - 0.5) * 1.1, (-0.22 - rnd(i + 19) * 0.42) * big - sink + Math.sin(t * 1.6 + phase) * 0.03, DEPTH / 2 + 0.07]} rotation={[0, Math.cos(t * 0.7 + phase) > 0 ? 0 : Math.PI, 0]} scale={0.07 * big}>
      <mesh scale={[1.25, 0.42, 0.3]}><sphereGeometry args={[1, 20, 14]} /><meshStandardMaterial color="#DDEBF4" emissive="#9FC4D8" emissiveIntensity={0.4} metalness={0.3} roughness={0.35} transparent opacity={opacity} /></mesh>
      <mesh position={[-1.35, 0, 0]} rotation={[0, 0, -Math.PI / 2 + Math.sin(t * 12 + phase) * 0.12]} scale={[0.5, 0.7, 0.18]}><coneGeometry args={[1, 1, 4]} /><meshStandardMaterial color="#B9D3E2" emissive="#7FA8C0" emissiveIntensity={0.4} transparent opacity={opacity} /></mesh>
    </group>
  );
};

/** A slice through the tropical Pacific: where the warm water sits, the air rises, clouds build and rain falls. Not to scale. */
export const OceanSection: React.FC<{ content: OceanSectionContent; accent: string }> = ({ content }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  const u = Math.min(W, H) / 1080;
  const t = frame / fps;
  // Upright: always the whole ocean with both countries, never half of it. What is drawn is larger and deeper to use the height.
  const tall = H > W;
  const big = tall ? 1.45 : 1;
  const floor = tall ? 1.7 : DEEP;

  const follow = <T extends { at: number; seconds?: number }>(steps: T[], keys: (keyof T)[]) => {
    const s = [...steps].sort((a, b) => a.at - b.at);
    const now: any = { ...s[0] };
    for (const v of s.slice(1)) {
      const p = interpolate(t, [v.at, v.at + (v.seconds ?? 1.6)], [0, 1], { ...clamp, easing: glide });
      for (const k of keys) now[k] += ((v[k] as any) - now[k]) * p;
    }
    return now as T;
  };
  const pool = follow(content.warm, ["x", "width"]);
  const view = tall ? { x: 0, zoom: 1 } : follow(content.views || [{ at: 0, x: 0, zoom: 1 }], ["x", "zoom"]);
  const px = pool.x * HALF;
  const drift = interpolate(frame, [0, durationInFrames], tall ? [-0.25, 0.25] : [-0.45, 0.45]);
  const camera = makeCamera(36, W / H, new THREE.Vector3(view.x * HALF + drift, 2.0 / Math.sqrt(view.zoom), 7.7 / view.zoom), new THREE.Vector3(view.x * HALF, 0.42 / view.zoom, 0));

  const marks = Object.fromEntries((content.marks || []).map((m) => [m.kind, ramp(t, m.at, 0.8) * (m.until === undefined ? 1 : 1 - ramp(t, m.until, 0.6))]));
  const on = (k: string) => marks[k] || 0;

  const heat = (x: number) => Math.exp(-Math.pow((x - px) / (pool.width * HALF), 4));
  const { front, top } = useMemo(() => {
    const make = (w: number, h: number) => {
      const c = document.createElement("canvas");
      c.width = w;
      c.height = h;
      const texture = new THREE.CanvasTexture(c);
      texture.colorSpace = THREE.SRGBColorSpace;
      return { w, h, g: c.getContext("2d")!, texture };
    };
    return { front: make(384, tall ? 384 : 96), top: make(384, 96) };
  }, []);
  for (const tex of [front, top]) {
    const img = tex.g.createImageData(tex.w, tex.h);
    for (let i = 0; i < tex.w; i++) {
      const x = (i / (tex.w - 1)) * 2 * HALF - HALF;
      const h = heat(x);
      for (let j = 0; j < tex.h; j++) {
        const v = (j / (tex.h - 1)) * (tex === front ? floor / DEEP / (tall ? big : 1) : 1);
        let c: number[];
        if (tex === front) {
          const layer = 0.13 + 0.42 * h + 0.012 * Math.sin(x * 5 + t * 1.5); // depth of the mixed layer
          const surface = mix(MILD, mix(WARM, HOT, 0.75 - v * 2.2), h);
          c = mix(surface, mix(COLD, [8, 30, 72], Math.min(1, v)), smooth(layer - 0.06, layer + 0.1, v));
        } else {
          const ripple = 0.06 * Math.sin(x * 9 + v * 14 + t * 1.8) + 0.05 * Math.sin(x * 4 - v * 23 - t * 1.3);
          c = mix(MILD, mix(WARM, HOT, 0.35 + ripple * 3), h + ripple * h);
          c = mix(c, [255, 255, 255], Math.max(0, ripple) * 0.9);
        }
        const k = (j * tex.w + i) * 4;
        [img.data[k], img.data[k + 1], img.data[k + 2], img.data[k + 3]] = [c[0], c[1], c[2], 255];
      }
    }
    tex.g.putImageData(img, 0, 0);
    tex.texture.needsUpdate = true;
  }

  const line = (pts: [number, number, number][]) => new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(...p)));
  const risers = [-0.5, 0, 0.5].map((dx) => line([[px + dx * 1.3, 0.1, 0.4], [px + dx * 1.1, 0.7 * big, 0.4], [px + dx, 1.45 * big, 0.4]]));
  const windPath = line([[2.3, 0.42, 0.75], [0.5, 0.36, 0.75], [-1.7, 0.42, 0.75]]);
  const coldPaths = [2.0, 2.35].map((x) => line([[x - 0.9, -0.98 * big, DEPTH / 2 + 0.06], [x - 0.1, -0.75 * big, DEPTH / 2 + 0.06], [x, -0.12, DEPTH / 2 + 0.06]]));
  const cloud = on("cloud");
  const rain = on("rain");
  const grey = new THREE.Color("#FFFFFF").lerp(new THREE.Color("#8C9BB0"), rain * 0.75);

  const at: Record<string, [number, number, number]> = {
    warm: [px, -0.2 * big, DEPTH / 2], winds: [0.4, 0.72 * big, 0.75], rise: [px + pool.width * HALF * 0.55 + 0.75, 0.72 * big, 0.4],
    cloud: [px, 2.35 * big, 0], rain: [px + (tall ? (px > 0 ? -1.9 : 1.9) : 1.55), (tall ? 1.3 : 1.05) * big, 0.3], cold: [tall ? 0.3 : 0.55, -0.28 * big * big, DEPTH / 2], fish: [1.35, -0.42 * big, DEPTH / 2], dry_west: [-2.75, 1.25, 0],
    wet_east: [2.55, (tall ? 3.6 : 0.62), tall ? 0 : 0.9],
  };
  const colours: Record<string, string> = { warm: "#FF7A3C", winds: "#FFFFFF", rise: "#FFC46B", cloud: "#DCE6F2", rain: "#5BB6FF", cold: "#4B8DF0", fish: "#DDEBF4", dry_west: "#E8B45A", wet_east: "#5BB6FF" };

  const sky = content.sky === "dark" ? "linear-gradient(#0B1D33, #1B3A5C 60%, #0A1422)" : `linear-gradient(#5FA8DC 0%, ${tall ? "#7DBBE3 38" : "#A9D4EE 48"}%, ${tall ? "#93C8E8 53" : "#E4F1F7 62"}%, #1C3854 ${tall ? 53.2 : 62.2}%, #0D1D30 100%)`;
  const name = (text: string, x: number, y: number) => {
    const s = project(new THREE.Vector3(x, y, DEPTH / 2), camera, W, H);
    const half = 24 * u + (46 * u * [...text].reduce((n, ch) => n + (ch > "\u2E80" ? 1.05 : 0.66), 0)) / 2; // about half the width of the name
    return <div key={text} style={{ position: "absolute", left: tall ? Math.max(half, Math.min(W - half, s.x)) : s.x, top: s.y, transform: "translate(-50%, -50%)", color: "#FFFFFF", fontFamily: FONT, fontWeight: 800, fontSize: (tall ? 46 : 40) * u, letterSpacing: "0.04em", whiteSpace: "nowrap", textShadow: "0 2px 8px rgba(0,0,0,0.85)" }}>{text}</div>;
  };

  return (
    <AbsoluteFill style={{ background: sky, overflow: "hidden" }}>
      <ThreeCanvas width={W} height={H} camera={camera} gl={{ antialias: true, alpha: true }} style={{ position: "absolute" }}>
        <ambientLight intensity={1.5} />
        <hemisphereLight args={["#DFF1FF", "#54708C", 1.1]} />
        <directionalLight position={[-3, 6, 5]} intensity={2.4} />
        <mesh position={[0, -floor / 2, DEPTH / 2]}><planeGeometry args={[HALF * 2, floor]} /><meshBasicMaterial map={front.texture} toneMapped={false} /></mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[HALF * 2, DEPTH]} /><meshStandardMaterial map={top.texture} emissiveMap={top.texture} emissive="#FFFFFF" emissiveIntensity={0.35} roughness={0.3} /></mesh>
        {/* West: green islands. East: the Andes. */}
        <mesh position={[-3.551, -floor / 2 + 0.05, 0]}><boxGeometry args={[1.1, floor + 0.1, DEPTH]} /><meshStandardMaterial color="#4F7F3C" roughness={1} /></mesh>
        {[[-3.55, -0.4, 0.42, 0.62], [-3.25, 0.15, 0.34, 0.42], [-3.7, 0.4, 0.36, 0.5], [-3.2, -0.5, 0.3, 0.36]].map(([x, z, r, h], i) => <Hill key={i} x={x} z={z} r={r} h={h} colour={i % 2 ? "#5E9A45" : "#3F7A38"} />)}
        <mesh position={[3.551, -floor / 2 + 0.05, 0]}><boxGeometry args={[1.1, floor + 0.1, DEPTH]} /><meshStandardMaterial color="#A5835A" roughness={1} /></mesh>
        {[[3.55, -0.5, 0.42, 1.15], [3.65, 0, 0.42, 1.0], [3.6, 0.45, 0.36, 0.85], [3.3, -0.15, 0.28, 0.5]].map(([x, z, r, h], i) => <Hill key={i} x={x} z={z} r={r} h={h} colour={i % 2 ? "#8D6E4C" : "#7A5D41"} snow={h > 0.8} />)}

        <Flow curve={windPath} t={t} speed={0.2} count={6} size={0.22 * big} colour="#FFFFFF" opacity={on("winds")} />
        {risers.map((c, i) => <Flow key={i} curve={c} t={t + i * 0.37} speed={0.42} count={3} size={0.24 * big} colour="#FF8A3C" opacity={on("rise")} />)}
        {coldPaths.map((c, i) => <Flow key={i} curve={c} t={t + i * 0.8} speed={0.24} count={4} size={0.2 * big} colour="#8CC4FF" opacity={on("cold")} />)}
        {on("fish") > 0 && Array.from({ length: 16 }, (_, i) => <Fish key={i} i={i} t={t} x={2.15} sink={0.42 * big * heat(2.15)} opacity={on("fish")} big={big} />)}
        {cloud > 0 && (
          <group position={[px, 1.62 * big, 0]} scale={big}>
            {PUFFS.map((p, i) => (
              <mesh key={i} position={[p.x + Math.sin(t * 0.5 + i) * 0.03, p.y, p.z]} scale={p.r * (0.2 + 0.8 * cloud) * (1 + 0.04 * Math.sin(t * 0.9 + i * 2))}>
                <sphereGeometry args={[1, 28, 20]} />
                <meshStandardMaterial color={grey} roughness={1} transparent opacity={Math.min(1, cloud * 1.6)} />
              </mesh>
            ))}
          </group>
        )}
        {rain > 0 && DROPS.map((d, i) => {
          const p = (d.p + t * d.v) % 1;
          return (
            <mesh key={i} position={[px + d.x, (1.6 - p * 1.55) * big, d.z]} rotation={[0, 0, 0.08]}>
              <boxGeometry args={[0.012 * big, 0.13 * big, 0.012]} />
              <meshBasicMaterial color="#2F7FD6" transparent opacity={0.85 * rain} />
            </mesh>
          );
        })}
      </ThreeCanvas>
      {name(content.west, -3.4, tall ? -1.0 : -0.3)}
      {name(content.east, 3.4, tall ? -1.0 : -0.3)}
      {(content.marks || []).filter((m) => m.label).map((m) => {
        const s = project(new THREE.Vector3(...at[m.kind]), camera, W, H);
        return <Pill key={m.kind} x={tall ? s.x : Math.max(230 * u, Math.min(W - 230 * u, s.x))} y={s.y} text={m.label!} opacity={on(m.kind)} colour={colours[m.kind]} u={u} />;
      })}
    </AbsoluteFill>
  );
};
