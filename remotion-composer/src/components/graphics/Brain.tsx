import { ThreeCanvas } from "@remotion/three";
import React, { useMemo } from "react";
import { AbsoluteFill, interpolate } from "remotion";
import * as THREE from "three";
import shape from "./brain/mni152.json";
import { BODY, clamp, INK, MUTED, Paper, type Skin, useScene } from "./scene";
import { glide, makeCamera, Pill, project, ramp } from "./three3d";
import type { BrainContent } from "./types";

const bytes = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0)).buffer;
const [CX, CY, CZ] = shape.centre;
/** From scan space (mm; right, front, up) to the scene: the face looks to the right of the screen. */
const at3 = (x: number, y: number, z: number) => new THREE.Vector3((y - CY) / 100, (z - CZ) / 100, (x - CX) / 100);

const surface = (position: string, index: string, extra: Record<string, string> = {}) => {
  const raw = new Int16Array(bytes(position));
  const p = new Float32Array(raw.length);
  for (let i = 0; i < raw.length; i += 3) [p[i], p[i + 1], p[i + 2]] = [raw[i + 1] / 1e4, raw[i + 2] / 1e4, raw[i] / 1e4];
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(p, 3));
  for (const [name, data] of Object.entries(extra)) g.setAttribute(name, new THREE.BufferAttribute(new Uint8Array(bytes(data)), 1, true));
  g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(index)), 1));
  g.computeVertexNormals();
  return g;
};

const VERTEX = `
attribute float groove; attribute float front;
varying vec3 vN; varying vec3 vV; varying float vG; varying float vF; varying vec3 vP;
void main() { vec4 m = modelViewMatrix * vec4(position, 1.0); vN = normalMatrix * normal; vV = -m.xyz; vG = groove; vF = front; vP = position; gl_Position = projectionMatrix * m; }`;
// Colours are mixed as they appear on screen; the light comes from the upper left, and grooves are darker.
const BRAIN = `
uniform vec3 accent; uniform float lit; uniform float built; uniform float ghost;
varying vec3 vN; varying vec3 vV; varying float vG; varying float vF; varying vec3 vP;
void main() {
  vec3 n = normalize(vN); vec3 v = normalize(vV);
  float ridge = 1.0 - smoothstep(0.12, 0.85, vG);
  vec3 base = mix(vec3(0.55, 0.33, 0.32), vec3(0.95, 0.80, 0.75), ridge);
  float done = 1.0 - smoothstep(built - 0.05, built + 0.05, vP.x);
  vec3 part = mix(vec3(0.99, 0.95, 0.88), accent, done) * mix(0.62, 1.05, ridge);
  vec3 c = mix(base, part, vF * lit);
  float light = dot(n, normalize(vec3(-0.45, 0.75, 0.6))) * 0.5 + 0.5;
  c *= mix(0.42, 1.16, light);
  c += vec3(1.0) * pow(max(dot(reflect(-normalize(vec3(-0.45, 0.75, 0.6)), n), v), 0.0), 22.0) * 0.16;
  float edge = pow(1.0 - max(dot(n, v), 0.0), 2.0);
  gl_FragColor = vec4(mix(c, c * 0.62, edge * 0.7), mix(1.0, 0.16 + 0.6 * edge, ghost));
}`;
const HEAD = `
uniform float strength; varying vec3 vN; varying vec3 vV; varying vec3 vP;
void main() {
  float edge = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.0);
  gl_FragColor = vec4(0.20, 0.24, 0.32, edge * strength * smoothstep(-0.74, -0.30, vP.y));
}`;
const GLOW = `
varying vec2 vUv; uniform float power;
void main() { float d = length(vUv - 0.5) * 2.0; float a = pow(max(1.0 - d, 0.0), 1.7); gl_FragColor = vec4(mix(vec3(1.0, 0.36, 0.10), vec3(1.0, 0.95, 0.70), pow(a, 1.6)), a * power); }`;

/** A real average brain (152 MRI scans) that turns, with the front lit up, filling as the age runs, or with spots glowing inside. */
export const Brain: React.FC<Skin & { content: BrainContent }> = ({ content: c, accent, heading }) => {
  const { t, u, W, H, tall, go, frame } = useScene();
  const brain = useMemo(() => surface(shape.position, shape.index, { groove: shape.groove, front: shape.front }), []);
  const head = useMemo(() => surface(shape.headPosition, shape.headIndex), []);
  const views = [...c.views].sort((a, b) => a.at - b.at);
  let cam = { yaw: views[0].yaw, pitch: views[0].pitch ?? 8, zoom: views[0].zoom ?? 1 };
  for (const v of views.slice(1)) {
    const p = interpolate(t, [v.at, v.at + (v.seconds ?? 1.8)], [0, 1], { ...clamp, easing: glide });
    cam = { yaw: cam.yaw + (v.yaw - cam.yaw) * p, pitch: cam.pitch + ((v.pitch ?? 8) - cam.pitch) * p, zoom: cam.zoom + ((v.zoom ?? 1) - cam.zoom) * p };
  }
  const yaw = ((cam.yaw + 0.05 * frame) * Math.PI) / 180;
  const pitch = (cam.pitch * Math.PI) / 180;
  const away = 5.35 / cam.zoom;
  const camera = makeCamera(30, W / H, new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(away), new THREE.Vector3(0, 0, 0), 0.62);
  // Room below for the age line, the captions and the source.
  camera.setViewOffset(W, H, c.lines?.length && !tall ? -0.19 * W : 0, (tall ? 0.09 : 0.085) * H, W, H);

  const lit = c.front ? go(c.front.at, 0.7) : 0;
  const age = c.ages ? interpolate(t, [c.ages.at, c.ages.at + c.ages.seconds], [c.ages.from, c.ages.to], clamp) : 0;
  const share = c.ages ? interpolate(age, [c.ages.from, c.ages.done[1]], [0.3, 1], clamp) : 1;
  const built = interpolate(share, [0, 1], [0.32, 0.96]);
  const ghost = c.spots ? ramp(t, c.spots.at - 0.4, 0.8) : 0;
  const grow = c.spots ? interpolate(t, [c.spots.at, c.spots.at + c.spots.seconds], [0.35, 1], clamp) * go(c.spots.at, 0.5) : 0;
  const tip = project(at3(16, 66, 22), camera, W, H);
  const label = tall ? { x: 0.62 * W, y: 0.2 * H } : { x: 0.79 * W, y: 0.17 * H };
  const line = tall ? { x0: 0.14 * W, x1: 0.86 * W, y: 0.665 * H } : { x0: 0.24 * W, x1: 0.76 * W, y: 0.735 * H };
  const X = (a: number) => line.x0 + ((a - c.ages!.from) / (c.ages!.to - c.ages!.from)) * (line.x1 - line.x0);
  const seen = c.ages ? go(c.ages.at - 0.5, 0.5) : 0;
  return (
    <Paper accent={accent}>
      <AbsoluteFill>
        <ThreeCanvas width={W} height={H} camera={camera} gl={{ antialias: true, alpha: true }}>
          <mesh geometry={brain} renderOrder={1}>
            <shaderMaterial vertexShader={VERTEX} fragmentShader={BRAIN} transparent uniforms={{ accent: { value: new THREE.Color().setStyle(accent, THREE.LinearSRGBColorSpace) }, lit: { value: lit }, built: { value: built }, ghost: { value: ghost } }} />
          </mesh>
          {c.spots?.points.map(([x, y, z], i) => (
            <mesh key={i} position={at3(x, y, z)} quaternion={camera.quaternion} scale={(0.34 + 0.5 * grow) * (1 + 0.07 * Math.sin(t * 5 + i))} renderOrder={3}>
              <planeGeometry args={[1, 1]} />
              <shaderMaterial vertexShader="varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }" fragmentShader={GLOW} transparent depthTest={false} depthWrite={false} uniforms={{ power: { value: grow } }} />
            </mesh>
          ))}
          {c.head !== false && (
            <mesh geometry={head} renderOrder={2}>
              <shaderMaterial vertexShader={VERTEX} fragmentShader={HEAD} transparent depthWrite={false} uniforms={{ strength: { value: 0.75 } }} />
            </mesh>
          )}
        </ThreeCanvas>
      </AbsoluteFill>
      {c.front?.label && (
        <>
          <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
            <line x1={label.x} y1={label.y + 34 * u} x2={label.x + (tip.x - label.x) * go(c.front.at + 0.2, 0.4)} y2={label.y + 34 * u + (tip.y - label.y - 34 * u) * go(c.front.at + 0.2, 0.4)} stroke={INK} strokeWidth={4 * u} opacity={go(c.front.at + 0.2, 0.2)} />
            <circle cx={tip.x} cy={tip.y} r={10 * u} fill={INK} opacity={go(c.front.at + 0.5, 0.2)} />
          </svg>
          <Pill x={label.x} y={label.y} text={c.front.label} opacity={go(c.front.at, 0.4)} colour={accent} u={u} size={44} />
        </>
      )}
      <div style={{ position: "absolute", ...(tall ? { left: 70 * u, right: 70 * u, top: 0.6 * H } : { left: 100 * u, width: 0.37 * W, top: 0.22 * H }) }}>
        {(c.lines || []).map((l, i) => (
          <div key={i} style={{ marginBottom: (tall ? 20 : 28) * u, opacity: go(l.at, 0.4), transform: `translateY(${(1 - go(l.at, 0.4)) * 20 * u}px)`, fontFamily: i ? BODY : heading, fontWeight: i ? 700 : 800, fontSize: (tall ? (i ? 40 : 66) : i ? 46 : 78) * u, lineHeight: 1.16, color: i ? MUTED : INK }}>{l.text}</div>
        ))}
      </div>
      {c.ages && (
        <svg width={W} height={H} style={{ position: "absolute", inset: 0, opacity: seen }}>
          <line x1={line.x0} x2={line.x1} y1={line.y} y2={line.y} stroke={INK} strokeOpacity={0.18} strokeWidth={16 * u} strokeLinecap="round" />
          <line x1={X(c.ages.done[0])} x2={X(c.ages.done[1])} y1={line.y} y2={line.y} stroke={accent} strokeOpacity={0.45} strokeWidth={16 * u} strokeLinecap="round" />
          <line x1={line.x0} x2={X(age)} y1={line.y} y2={line.y} stroke={accent} strokeWidth={16 * u} strokeLinecap="round" />
          {[10, 15, 20, 25, 30].filter((a) => a >= c.ages!.from && a <= c.ages!.to).map((a) => <text key={a} x={X(a)} y={line.y + 52 * u} textAnchor="middle" fontFamily={BODY} fontWeight={600} fontSize={30 * u} fill={MUTED}>{a}</text>)}
          <circle cx={X(age)} cy={line.y} r={21 * u} fill="#FFFFFF" stroke={accent} strokeWidth={9 * u} />
          <text x={X(age)} y={line.y - 42 * u} textAnchor="middle" fontFamily={heading} fontWeight={800} fontSize={50 * u} fill={INK}>{`${c.ages.label} ${Math.floor(age + 0.001)}`}</text>
        </svg>
      )}
    </Paper>
  );
};
