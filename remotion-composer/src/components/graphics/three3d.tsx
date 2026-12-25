import React, { useEffect, useMemo, useState } from "react";
import { continueRender, delayRender, Easing, interpolate, useVideoConfig } from "remotion";
import * as THREE from "three";
import { CJK, emWidth } from "../../lib/language";

/** Shared pieces of the 3D scenes. Everything is a pure function of the time, so any frame can be rendered alone. */

export const FONT = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const glide = Easing.bezier(0.4, 0, 0.15, 1);
export const ramp = (t: number, at: number, seconds: number) => interpolate(t, [at, at + Math.max(0.01, seconds)], [0, 1], { ...clamp, easing: glide });

/** Fixed pseudo-random number for an index. */
export const rnd = (i: number) => {
  const s = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return s - Math.floor(s);
};

/** Load textures before the frame is captured. */
export const useTextures = (urls: string[], colour: boolean[]) => {
  const [handle] = useState(() => delayRender("loading 3D textures"));
  const [textures, setTextures] = useState<THREE.Texture[] | null>(null);
  useEffect(() => {
    const loader = new THREE.TextureLoader();
    Promise.all(urls.map((u) => loader.loadAsync(u))).then((loaded) => {
      loaded.forEach((tex, i) => {
        tex.colorSpace = colour[i] ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        tex.anisotropy = 2;
      });
      setTextures(loaded);
      requestAnimationFrame(() => requestAnimationFrame(() => continueRender(handle)));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return textures;
};

/** Screen position of a 3D point for a camera; `z` above 1 means behind it. */
export const project = (p: THREE.Vector3, camera: THREE.PerspectiveCamera, W: number, H: number) => {
  const v = p.clone().project(camera);
  return { x: ((v.x + 1) / 2) * W, y: ((1 - v.y) / 2) * H, z: v.z };
};

export const makeCamera = (fov: number, aspect: number, position: THREE.Vector3, target: THREE.Vector3, keepWidth = 1) => {
  // A vertical frame sees a much narrower strip at the same angle, so open the angle: `keepWidth` 1 shows everything that a
  // wide frame shows from left to right, 0.6 about its middle square.
  if (aspect < 1) fov = (Math.atan((Math.tan((fov * Math.PI) / 360) * keepWidth * (16 / 9)) / aspect) * 360) / Math.PI;
  const camera = new THREE.PerspectiveCamera(fov, aspect, 0.05, 100);
  camera.position.copy(position);
  camera.lookAt(target);
  camera.updateMatrixWorld();
  camera.updateProjectionMatrix();
  return camera;
};

export const Pill: React.FC<{ x: number; y: number; text: string; opacity: number; colour: string; u: number; size?: number }> = ({ x, y, text, opacity, colour, u, size = 40 }) => {
  const { width } = useVideoConfig();
  const half = ((emWidth(text) * size + 44) * u) / 2 + 16 * u; // keep the whole label in the frame
  const left = x < 0 || x > width || 2 * half > width ? x : Math.max(half, Math.min(width - half, x));
  return (
  <div style={{ position: "absolute", left, top: y, transform: `translate(-50%, -50%) translateY(${(1 - opacity) * 14 * u}px)`, opacity, whiteSpace: "nowrap", padding: `${9 * u}px ${22 * u}px`, borderRadius: 10 * u, background: "rgba(8,20,34,0.84)", borderBottom: `${5 * u}px solid ${colour}`, color: "#FFFFFF", fontFamily: FONT, fontWeight: 700, fontSize: size * u }}>
    {text}
  </div>
  );
};

/** Solid arrows flowing along a curve; they read as wind or rising air from any angle. */
export const Flow: React.FC<{ curve: THREE.Curve<THREE.Vector3>; t: number; speed: number; count: number; size: number; colour: string; opacity: number; grow?: number }> = ({ curve, t, speed, count, size, colour, opacity, grow = 1 }) => {
  const cone = useMemo(() => new THREE.LatheGeometry([[0, -0.85], [0.17, -0.85], [0.17, 0.05], [0.46, 0.05], [0, 0.85]].map(([x, y]) => new THREE.Vector2(x, y)), 24), []);
  if (opacity <= 0.01) return null;
  return (
    <>
      {Array.from({ length: count }, (_, i) => {
        const p = (((i / count + t * speed) % 1) + 1) % 1;
        const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), curve.getTangentAt(p).normalize());
        const fade = Math.min(1, p / 0.12, (1 - p) / 0.12) * (p <= grow ? 1 : 0);
        return (
          <mesh key={i} geometry={cone} position={curve.getPointAt(p)} quaternion={q} scale={size * (0.6 + 0.4 * fade)}>
            <meshStandardMaterial side={THREE.DoubleSide} flatShading color={colour} emissive={colour} emissiveIntensity={0.35} transparent opacity={opacity * fade} />
          </mesh>
        );
      })}
    </>
  );
};
