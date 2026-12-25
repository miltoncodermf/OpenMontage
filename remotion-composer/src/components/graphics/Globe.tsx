import { ThreeCanvas } from "@remotion/three";
import React, { useMemo } from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
// @ts-ignore - the packages ship no types here
import { geoEquirectangular, geoPath } from "d3-geo";
// @ts-ignore
import { feature, mesh } from "topojson-client";
import world from "world-atlas/countries-50m.json";
// @ts-ignore
import marble from "./earth/earth-blue-marble.jpg";
// @ts-ignore
import topology from "./earth/earth-topology.png";
import { clamp, Flow, FONT, glide, makeCamera, Pill, project, ramp, rnd, useTextures } from "./three3d";
import { useWords } from "../../lib/language";
import type { GlobeContent } from "./types";
import { toneColour } from "./WorldMap";

// The Earth picture is painted once at full size; the layer that changes on every frame is half that, to keep renders fast.
const BASE = 4096;
const TW = 2048;
const TH = TW / 2;
const COUNTRIES: any[] = (feature(world as any, (world as any).objects.countries) as any).features;
const LAND: any = feature(world as any, (world as any).objects.land);
const BORDERS: any = mesh(world as any, (world as any).objects.countries, (a: any, b: any) => a !== b);
const NAMES: [string, number, number][] = [
  ["NORTH AMERICA", -101, 42], ["SOUTH AMERICA", -59, -12], ["ASIA", 100, 42], ["AUSTRALIA", 134, -25],
  ["AFRICA", 20, 6], ["EUROPE", 18, 50], ["PACIFIC OCEAN", -150, 27], ["ATLANTIC", -38, 24], ["INDIAN OCEAN", 78, -22],
];

const at3 = (lon: number, lat: number, r = 1) => {
  const [phi, la] = [((lon + 180) * Math.PI) / 180, (lat * Math.PI) / 180];
  return new THREE.Vector3(-Math.cos(phi) * Math.cos(la) * r, Math.sin(la) * r, Math.sin(phi) * Math.cos(la) * r);
};

const flat = (g: CanvasRenderingContext2D, w: number) => geoPath(geoEquirectangular().scale(w / (2 * Math.PI)).translate([w / 2, w / 4]).precision(0.1), g);
const canvas = (w: number) => {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = w / 2;
  return c;
};

/** A real 3D Earth: NASA's Blue Marble with raised land, bright coastlines, named continents, spreading water and winds. */
export const Globe: React.FC<{ content: GlobeContent; accent: string }> = ({ content, accent }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  const u = Math.min(W, H) / 1080;
  const t = frame / fps;
  const textures = useTextures([marble, topology], [true, false]);

  const views = [...content.views].sort((a, b) => a.at - b.at);
  let cam = { lon: views[0].lon, lat: views[0].lat, zoom: views[0].zoom };
  for (const v of views.slice(1)) {
    const p = interpolate(t, [v.at, v.at + (v.seconds ?? 1.8)], [0, 1], { ...clamp, easing: glide });
    const turn = ((v.lon - cam.lon + 540) % 360) - 180;
    cam = { lon: cam.lon + turn * p, lat: cam.lat + (v.lat - cam.lat) * p, zoom: cam.zoom * Math.pow(v.zoom / cam.zoom, p) };
  }
  const drift = interpolate(frame, [0, durationInFrames], [-5, 5]);
  const words = useWords();
  const camera = makeCamera(35, W / H, at3(cam.lon + drift, cam.lat, 3.7 / cam.zoom), new THREE.Vector3(), 0.62);

  const land = useMemo(() => {
    const c = canvas(TW);
    const g = c.getContext("2d")!;
    g.beginPath(); flat(g, TW)(LAND); g.fill();
    return c;
  }, []);
  // The photo with a blue wash on the sea, because its deep ocean is almost black, and with clear coasts and borders.
  const earth = useMemo(() => {
    if (!textures) return null;
    const sea = canvas(BASE);
    const s = sea.getContext("2d")!;
    s.fillStyle = "rgba(16,96,200,0.5)";
    s.fillRect(0, 0, BASE, BASE / 2);
    s.globalCompositeOperation = "destination-out";
    s.fillStyle = "#000";
    s.beginPath(); flat(s, BASE)(LAND); s.fill();
    const c = canvas(BASE);
    const g = c.getContext("2d")!;
    const path = flat(g, BASE);
    g.drawImage(textures[0].image as HTMLImageElement, 0, 0, BASE, BASE / 2);
    g.drawImage(sea, 0, 0);
    g.lineJoin = "round";
    g.beginPath(); path(BORDERS); g.strokeStyle = "rgba(255,255,255,0.28)"; g.lineWidth = 1.6; g.stroke();
    g.beginPath(); path(LAND); g.strokeStyle = "rgba(255,248,225,0.95)"; g.lineWidth = 2.6; g.stroke();
    const texture = new THREE.CanvasTexture(c);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    return texture;
  }, [textures]);
  const paint = useMemo(() => {
    const c = canvas(TW);
    const texture = new THREE.CanvasTexture(c);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 2;
    texture.generateMipmaps = false;
    texture.minFilter = THREE.LinearFilter;
    return { g: c.getContext("2d")!, texture };
  }, []);

  const shown = (at: number, until?: number) => ramp(t, at, 0.5) * (until === undefined ? 1 : 1 - ramp(t, until, 0.4));
  const g = paint.g;
  const X = (lon: number) => ((((lon + 180) % 360) + 360) % 360 / 360) * TW;
  const Y = (lat: number) => ((90 - lat) / 180) * TH;
  g.clearRect(0, 0, TW, TH);
  const labels: React.ReactNode[] = [];
  const facing = (lon: number, lat: number) => at3(lon, lat).dot(camera.position.clone().normalize());
  const pill = (key: string, lon: number, lat: number, text: string, opacity: number, colour: string, dy = 0) => {
    const s = project(at3(lon, lat, 1.02), camera, W, H);
    const seen = interpolate(facing(lon, lat), [0.3, 0.42], [0, 1], clamp);
    labels.push(<Pill key={key} x={s.x} y={s.y + dy * u} text={text} opacity={opacity * seen} colour={colour} u={u} />);
  };

  const path = flat(g, TW);
  const country = (name: string) => {
    const f = COUNTRIES.find((x) => x.properties.name === name);
    if (!f) throw new Error(`globe: no country named "${name}"`);
    return f;
  };
  const area = (a: NonNullable<GlobeContent["areas"]>[number], i: number) => {
    const p = a.to ? interpolate(t, [a.to.at, a.to.at + a.to.seconds], [0, 1], { ...clamp, easing: glide }) : 0;
    const unwrap = (b: number[]) => ({ w: b[0], span: (((b[2] - b[0]) % 360) + 360) % 360, s: b[1], n: b[3] });
    const from = unwrap(a.bounds);
    const to = a.to ? unwrap(a.to.bounds) : from;
    const west = from.w + (((to.w - from.w + 540) % 360) - 180) * p;
    const span = from.span + (to.span - from.span) * p;
    const [s, n] = [from.s + (to.s - from.s) * p, from.n + (to.n - from.n) * p];
    const o = shown(a.at, a.until);
    const colour = toneColour(a.tone, accent);
    const [cx, cy, rx, ry] = [X(west) + ((span / 2) / 360) * TW, Y((s + n) / 2), ((span / 2) / 360) * TW, ((n - s) / 360) * TH];
    // Several overlapping blobs with slow movement look like water rather than a drawn oval.
    g.save();
    if (a.within) {
      g.beginPath(); path(country(a.within)); g.clip();
    }
    g.globalAlpha = o * 0.7;
    for (const wrap of [0, -TW]) {
      for (let k = 0; k < 9; k++) {
        const fx = k === 0 ? 0 : (rnd(i * 50 + k) - 0.5) * 1.15;
        const fy = k === 0 ? 0 : (rnd(i * 50 + k + 20) - 0.5) * 0.6;
        const size = k === 0 ? 1 : 0.45 + 0.2 * rnd(k + 7);
        g.save();
        g.translate(cx + wrap + rx * (fx + 0.03 * Math.sin(t * 1.3 + k)), cy + ry * (fy + 0.06 * Math.sin(t * 1.7 + k * 2)));
        g.scale(rx * size, ry * (k === 0 ? 1 : 0.8));
        const grad = g.createRadialGradient(0, 0, 0, 0, 0, 1);
        grad.addColorStop(0, k % 2 ? colour : "#FFD27A");
        grad.addColorStop(0.45, `${colour}D0`);
        grad.addColorStop(1, `${colour}00`);
        g.fillStyle = grad;
        g.beginPath(); g.arc(0, 0, 1, 0, Math.PI * 2); g.fill();
        g.restore();
      }
    }
    g.restore();
    if (a.label) pill(`a${i}`, west + span / 2, (s + n) / 2, a.label, o, colour);
  };
  (content.areas || []).forEach((a, i) => { if (!a.within) area(a, i); });
  // Coloured water stops at the coast.
  g.globalCompositeOperation = "destination-out";
  g.drawImage(land, 0, 0);
  g.globalCompositeOperation = "source-over";
  (content.areas || []).forEach((a, i) => { if (a.within) area(a, i); });
  for (const c of content.countries || []) {
    g.globalAlpha = 0.85 * shown(c.at);
    g.fillStyle = toneColour(c.tone, accent);
    g.beginPath(); path(country(c.name)); g.fill();
    g.globalAlpha = 1;
    if (c.label) pill(`c${c.name}`, c.lon, c.lat, c.label, shown(c.at), toneColour(c.tone, accent), -60);
  }
  paint.texture.needsUpdate = true;

  if (content.names !== false) {
    for (const [name, lon, lat] of NAMES) {
      const f = facing(lon, lat);
      const s = project(at3(lon, lat, 1.02), camera, W, H);
      const ocean = /OCEAN|ATLANTIC/.test(name);
      labels.unshift(
        <div key={name} style={{ position: "absolute", left: s.x, top: s.y, transform: "translate(-50%, -50%)", opacity: interpolate(f, [0.35, 0.55], [0, ocean ? 0.75 : 1], clamp), whiteSpace: "nowrap", color: ocean ? "#BFE0FF" : "#FFFFFF", fontFamily: FONT, fontWeight: 800, fontStyle: ocean ? "italic" : "normal", fontSize: (ocean ? 30 : 36) * u, letterSpacing: "0.12em", textShadow: "0 0 10px rgba(0,0,0,0.95), 0 2px 4px rgba(0,0,0,0.9)" }}>{words(name)}</div>,
      );
    }
  }

  const winds = useMemo(
    () => (content.arrows || []).map((a) => {
      const turn = ((a.to[0] - a.from[0] + 540) % 360) - 180;
      return new THREE.CatmullRomCurve3(Array.from({ length: 24 }, (_, i) => at3(a.from[0] + (turn * i) / 23, a.from[1] + ((a.to[1] - a.from[1]) * i) / 23, 1.045)));
    }),
    [content.arrows],
  );
  (content.arrows || []).forEach((a, i) => {
    const turn = ((a.to[0] - a.from[0] + 540) % 360) - 180;
    if (a.label) pill(`w${i}`, a.from[0] + turn / 2, (a.from[1] + a.to[1]) / 2, a.label, shown(a.at, a.until), "#FFFFFF", -70);
  });
  const sun = useMemo(() => camera.position.clone(), [camera]);
  sun.applyAxisAngle(new THREE.Vector3(0, 1, 0), -0.55).add(new THREE.Vector3(0, 1.6, 0));

  return (
    <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 45%, #14335A 0%, #081427 55%, #04080F 100%)", overflow: "hidden" }}>
      <svg width={W} height={H} style={{ position: "absolute" }}>
        {Array.from({ length: 170 }, (_, i) => <circle key={i} cx={rnd(i) * W} cy={rnd(i + 500) * H} r={(0.8 + rnd(i + 900) * 1.7) * u} fill="#FFFFFF" opacity={0.25 + 0.5 * rnd(i + 1300)} />)}
      </svg>
      {textures && earth && (
        <ThreeCanvas width={W} height={H} camera={camera} gl={{ antialias: true, alpha: true }} style={{ position: "absolute" }}>
          <ambientLight intensity={1.5} />
          <directionalLight position={sun} intensity={2.6} />
          <mesh>
            <sphereGeometry args={[1, 192, 128]} />
            <meshLambertMaterial map={earth} displacementMap={textures[1]} displacementScale={0.028} bumpMap={textures[1]} bumpScale={6} emissiveMap={earth} emissive="#FFFFFF" emissiveIntensity={0.3} />
          </mesh>
          <mesh>
            <sphereGeometry args={[1, 192, 128]} />
            <meshLambertMaterial map={paint.texture} emissiveMap={paint.texture} emissive="#FFFFFF" emissiveIntensity={0.45} displacementMap={textures[1]} displacementScale={0.028} transparent depthWrite={false} polygonOffset polygonOffsetFactor={-4} polygonOffsetUnits={-4} />
          </mesh>
          <mesh scale={1.13}>
            <sphereGeometry args={[1, 96, 64]} />
            <shaderMaterial
              transparent depthWrite={false} side={THREE.BackSide} blending={THREE.AdditiveBlending}
              vertexShader="varying vec3 n; varying vec3 v; void main(){ n = normalize(normalMatrix * normal); vec4 p = modelViewMatrix * vec4(position,1.0); v = normalize(-p.xyz); gl_Position = projectionMatrix * p; }"
              fragmentShader="varying vec3 n; varying vec3 v; void main(){ float r = pow(clamp(-dot(n, v) * 1.9, 0.0, 1.0), 2.2); gl_FragColor = vec4(0.36, 0.68, 1.0, 1.0) * r * 0.9; }"
            />
          </mesh>
          {(content.arrows || []).map((a, i) => (
            <Flow key={i} curve={winds[i]} t={t} speed={a.weak ? 0.05 : 0.16} count={a.weak ? 4 : 9} size={a.weak ? 0.05 : 0.075} colour="#FFFFFF" opacity={shown(a.at, a.until) * (a.weak ? 0.7 : 1)} grow={ramp(t, a.at, 0.9)} />
          ))}
        </ThreeCanvas>
      )}
      {labels}
    </AbsoluteFill>
  );
};
