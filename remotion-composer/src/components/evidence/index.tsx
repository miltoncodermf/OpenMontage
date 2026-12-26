import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CJK } from "../../lib/language";
import { resolveAsset } from "../../lib/resolveAsset";

/**
 * Evidence scenes: a real page, article, quote, post or document, always with its source on screen.
 * Props come from the asset record through lib/evidence.py `evidence_props`; sizes are for 1080p and scale.
 */

export type EvidenceBox = { x: number; y: number; w: number; h: number }; // 0-1 of the image
export type EvidenceKind = "evidence_scene" | "article_card" | "quote_card" | "social_post" | "document_page";
export const EVIDENCE_KINDS: string[] = ["evidence_scene", "article_card", "quote_card", "social_post", "document_page"];

export interface EvidenceSpec {
  image?: string;
  imageWidth?: number;
  imageHeight?: number;
  boxes?: EvidenceBox[];
  label: string;
  outlet?: string;
  author?: string;
  date?: string;
  headline?: string;
  quote?: string;
  /** Seconds into the scene when the highlighter starts; default 0.9. */
  highlightAt?: number;
  /** Camera zoom on the quote; default fits the quote to about 80 % of the width. */
  zoom?: number;
  handle?: string;
  /** Quote cards: a photo of the speaker with its own credit, and a phrase of the quote to mark. */
  photo?: { src: string; label: string; focus?: [number, number] };
  mark?: string;
}

interface SceneProps {
  spec: EvidenceSpec;
  accentColor: string;
  headingFont?: string;
}

const INK = "#16181D";
const PAPER = "#FFFFFF";
const MUTED = "#5B6270";
const MARKER = "rgba(255, 214, 10, 0.55)";
const BODY = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = Easing.bezier(0.3, 0, 0.15, 1);

const useUnit = () => {
  const { width, height } = useVideoConfig();
  return Math.min(width, height) / 1080;
};

/** The source line every online asset carries. Rendered above everything else in the scene. */
export const SourceLabel: React.FC<{ text: string }> = ({ text }) => {
  const u = useUnit();
  const { width, height } = useVideoConfig();
  return (
    <div
      style={{
        // Low in the frame, but above the strip that a phone player and the platform's own title cover.
        position: "absolute", left: 40 * u, bottom: (height > width ? 180 : 36) * u, maxWidth: height > width ? "82%" : "70%", zIndex: 30,
        padding: `${10 * u}px ${20 * u}px`, borderRadius: 8 * u, background: "rgba(16,18,23,0.86)", color: "#FFFFFF",
        fontFamily: BODY, fontSize: 28 * u, fontWeight: 600, lineHeight: 1.25,
      }}
    >
      {text}
    </div>
  );
};

const Field: React.FC<{ accent: string; children: React.ReactNode }> = ({ accent, children }) => (
  <AbsoluteFill style={{ background: "#EFEBE2", overflow: "hidden" }}>
    <AbsoluteFill style={{ background: accent, opacity: 0.07 }} />
    {children}
  </AbsoluteFill>
);

/** Page or document: opens on the capture, pushes in to the quote, then a highlighter runs along its lines. */
const CaptureScene: React.FC<SceneProps & { paper: boolean }> = ({ spec, accentColor, paper: isDocument }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width: W, height: H } = useVideoConfig();
  const u = useUnit();
  const tall = H > W;
  const paper = isDocument || tall; // a wide page would lose the quote's ends in a vertical frame
  const iw = spec.imageWidth || 2560;
  const ih = spec.imageHeight || 1440;
  // Pages fill the frame; a portrait document sits on the desk, wider than tall crops allow.
  const base = tall ? (W * 0.94) / iw : paper ? Math.min((W * 0.62) / iw, (H * 1.5) / ih) : Math.max(W / iw, H / ih);
  const w = iw * base;
  const h = ih * base;
  const boxes = spec.boxes || [];
  const start = (spec.highlightAt ?? 0.9) * fps;

  let cx = w / 2;
  let cy = paper ? Math.min(h / 2, H / 2 - 60 * u) : h / 2;
  let zoom = 1.06;
  const from = { x: cx, y: cy, z: 1 };
  if (boxes.length) {
    const x1 = Math.min(...boxes.map((b) => b.x)) * w;
    const x2 = Math.max(...boxes.map((b) => b.x + b.w)) * w;
    const y1 = Math.min(...boxes.map((b) => b.y)) * h;
    const y2 = Math.max(...boxes.map((b) => b.y + b.h)) * h;
    zoom = spec.zoom ?? Math.max(1, Math.min(tall ? 4 : 2.6, (W * (tall ? 0.92 : 0.8)) / (x2 - x1), (H * 0.55) / (y2 - y1)));
    cx = (x1 + x2) / 2;
    cy = (y1 + y2) / 2;
  }
  const p = interpolate(frame, [Math.max(0, start - 0.6 * fps), start + 0.35 * fps], [0, 1], { ...clamp, easing: ease });
  const drift = interpolate(frame, [0, durationInFrames], [0, 0.05], clamp); // never a dead still
  const z = (from.z + (zoom - from.z) * p) * (1 + drift);
  let px = from.x + (cx - from.x) * p;
  let py = from.y + (cy - from.y) * p;
  if (!paper) {
    // Keep the page edge outside the frame.
    px = Math.min(Math.max(px, W / 2 / z), w - W / 2 / z);
    py = Math.min(Math.max(py, H / 2 / z), h - H / 2 / z);
  }
  // One pass of the marker over all lines, each line taking time in proportion to its length.
  const total = boxes.reduce((s, b) => s + b.w, 0) || 1;
  const sweep = interpolate(frame, [start + 0.2 * fps, start + (0.2 + Math.min(1.8, 0.55 + 0.45 * boxes.length)) * fps], [0, total], clamp);
  let before = 0;
  return (
    <Field accent={accentColor}>
      <div
        style={{
          position: "absolute", left: 0, top: 0, width: w, height: h, transformOrigin: "0 0",
          transform: `translate(${W / 2 - px * z}px, ${H * (isDocument && !tall ? 0.5 - 0.08 * p : 0.5) - py * z}px) scale(${z})`, // a document's line ends up a little higher, clear of the captions
          boxShadow: paper ? `0 ${18 * u}px ${50 * u}px rgba(20,24,32,0.28)` : undefined, background: PAPER,
        }}
      >
        <Img src={resolveAsset(spec.image!)} style={{ width: "100%", height: "100%", display: "block" }} />
        {boxes.map((b, i) => {
          const part = Math.max(0, Math.min(1, (sweep - before) / b.w));
          before += b.w;
          return (
            <div
              key={i}
              style={{
                position: "absolute", left: `${b.x * 100}%`, top: `${b.y * 100}%`, height: `${b.h * 100}%`,
                width: `${b.w * part * 100}%`, background: MARKER, mixBlendMode: "multiply", borderRadius: 3 * u,
              }}
            />
          );
        })}
      </div>
      <SourceLabel text={spec.label} />
    </Field>
  );
};

/** Words appear in reading order; the whole text is laid out from frame 0 so nothing reflows. */
const RevealText: React.FC<{ text: string; from: number; seconds: number; mark?: string }> = ({ text, from, seconds, mark }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = text.split(/\s+/);
  const bare = (word: string) => word.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const wanted = (mark || "").split(/\s+/).map(bare).filter(Boolean);
  const first = wanted.length ? words.findIndex((_, i) => wanted.every((w, k) => bare(words[i + k] || "") === w)) : -1;
  if (wanted.length && first < 0) throw new Error(`quote_card: "${mark}" is not in the quote`);
  return (
    <>
      {words.map((word, i) => {
        const at = (from + (seconds * i) / words.length) * fps;
        return (
          <span key={i} style={{ opacity: interpolate(frame, [at, at + 0.25 * fps], [0.12, 1], clamp), ...(first >= 0 && i >= first && i < first + wanted.length && {
            background: `linear-gradient(${MARKER}, ${MARKER}) no-repeat 0 60%`, backgroundSize: `${interpolate(frame, [(from + seconds + 0.12 * (i - first)) * fps, (from + seconds + 0.12 * (i - first) + 0.18) * fps], [0, 100], clamp)}% 86%` }) }}>
            {word}{" "}
          </span>
        );
      })}
    </>
  );
};

const fitSize = (text: string, steps: [number, number][], min: number) =>
  steps.find(([chars]) => text.length <= chars)?.[1] ?? min;

const useCard = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const u = useUnit();
  const enter = spring({ frame: frame + 4, fps, config: { damping: 18, stiffness: 130 } });
  const drift = interpolate(frame, [0, durationInFrames], [1, 1.035], clamp);
  return { u, transform: `translateY(${(1 - enter) * 60 * u}px) scale(${drift})`, revealSeconds: Math.min(2.6, (durationInFrames / fps) * 0.45) };
};

/** Headline re-set large beside the real page it comes from. */
const ArticleCard: React.FC<SceneProps> = ({ spec, accentColor, headingFont }) => {
  const { u, transform, revealSeconds } = useCard();
  const headline = spec.headline || spec.quote || "";
  const { width: W, height: H } = useVideoConfig();
  return (
    <Field accent={accentColor}>
      <div style={{ position: "absolute", inset: W < H ? `${230 * u}px ${60 * u}px ${spec.image ? 460 * u : 560 * u}px` : spec.image ? `${90 * u}px ${90 * u}px ${130 * u}px` : `${84 * u}px ${150 * u}px ${258 * u}px`, display: "flex", flexDirection: W < H ? "column-reverse" : "row", background: PAPER, borderRadius: 18 * u, overflow: "hidden", transform, boxShadow: `0 ${20 * u}px ${60 * u}px rgba(20,24,32,0.2)` }}>
        <div style={{ flex: spec.image ? "0 0 58%" : 1, minWidth: 0, padding: `${64 * u}px ${60 * u}px`, boxSizing: "border-box", display: "flex", flexDirection: "column", justifyContent: "center", gap: 28 * u }}>
          <div style={{ fontFamily: BODY, fontSize: 34 * u, fontWeight: 700, color: INK, borderBottom: `${5 * u}px solid ${accentColor}`, paddingBottom: 14 * u, alignSelf: "flex-start" }}>{spec.outlet}</div>
          <div style={{ fontFamily: headingFont || BODY, fontSize: fitSize(headline, [[45, 92], [80, 76], [120, 62]], 50) * (spec.image ? 1 : W < H ? 1.1 : 1.24) * u, fontWeight: 800, lineHeight: 1.12, color: INK, overflowWrap: "anywhere" }}>
            <RevealText text={headline} from={0} seconds={revealSeconds} />
          </div>
          {(spec.author || spec.date) && (
            <div style={{ fontFamily: BODY, fontSize: 30 * u, color: MUTED }}>{[spec.author, spec.date].filter(Boolean).join(" · ")}</div>
          )}
        </div>
        {spec.image && (
          <div style={{ flex: 1, minWidth: 0, position: "relative", overflow: "hidden" }}>
            <Img src={resolveAsset(spec.image)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: "left top" }} />
          </div>
        )}
      </div>
      <SourceLabel text={spec.label} />
    </Field>
  );
};

const QuoteCard: React.FC<SceneProps> = ({ spec, accentColor, headingFont }) => {
  const { u, transform, revealSeconds } = useCard();
  const frame = useCurrentFrame();
  const quote = spec.quote || "";
  const { width, height } = useVideoConfig();
  const tall = height > width;
  const photo = spec.photo;
  const focus = photo?.focus ? `${photo.focus[0] * 100}% ${photo.focus[1] * 100}%` : "50% 25%";
  // Beside a photo the text has less room, so it is set smaller.
  const size = fitSize(quote, [[70, 104], [130, 82], [210, 66]], 52) * (photo && !tall ? 0.86 : photo ? 0.8 : 1);
  return (
    <Field accent={accentColor}>
      {photo && (
        <div style={{ position: "absolute", overflow: "hidden", ...(tall ? { left: 0, right: 0, top: 0, height: "46%" } : { left: 0, top: 0, bottom: 0, width: "37%" }) }}>
          <Img src={resolveAsset(photo.src)} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: focus, transformOrigin: focus, transform: `scale(${1.02 + frame * 0.00035})` }} />
          <div style={{ position: "absolute", left: 14 * u, top: 14 * u, padding: `${5 * u}px ${12 * u}px`, borderRadius: 6 * u, background: "rgba(16,18,23,0.6)", color: "#FFFFFF", fontFamily: BODY, fontSize: 20 * u, fontWeight: 600 }}>{photo.label}</div>
        </div>
      )}
      <AbsoluteFill style={{ padding: tall ? `${(photo ? 940 : 200) * u}px ${70 * u}px ${460 * u}px` : `${100 * u}px ${(photo ? 90 : 150) * u}px ${170 * u}px ${photo ? 0.37 * width + 80 * u : 150 * u}px`, justifyContent: "center", transform }}>
        <div style={{ borderLeft: `${14 * u}px solid ${accentColor}`, paddingLeft: (photo ? 44 : 56) * u }}>
          <div style={{ fontFamily: headingFont || BODY, fontSize: size * u, fontWeight: 700, lineHeight: 1.2, color: INK }}>
            <RevealText text={`“${quote}”`} from={0} seconds={revealSeconds} mark={spec.mark} />
          </div>
          <div style={{ marginTop: (photo ? 30 : 40) * u, fontFamily: BODY, fontSize: 36 * u, fontWeight: 600, color: MUTED }}>
            {[spec.author, spec.outlet].filter(Boolean).join(", ")}
          </div>
        </div>
      </AbsoluteFill>
      <SourceLabel text={spec.label} />
    </Field>
  );
};

const SocialPost: React.FC<SceneProps> = ({ spec, accentColor }) => {
  const { u, transform, revealSeconds } = useCard();
  const name = spec.author || spec.outlet || "";
  const text = spec.quote || "";
  const { width, height } = useVideoConfig();
  const tall = height > width;
  return (
    <Field accent={accentColor}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: (tall ? 340 : 60) * u }}>
        <div style={{ width: (tall ? 980 : 1240) * u, padding: 64 * u, boxSizing: "border-box", background: PAPER, borderRadius: 32 * u, transform, boxShadow: `0 ${20 * u}px ${60 * u}px rgba(20,24,32,0.2)`, fontFamily: BODY, color: INK }}>
          <div style={{ display: "flex", alignItems: "center", gap: 28 * u, marginBottom: 36 * u }}>
            <div style={{ width: 96 * u, height: 96 * u, borderRadius: "50%", background: accentColor, color: PAPER, fontSize: 46 * u, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center" }}>{name.slice(0, 1).toUpperCase()}</div>
            <div>
              <div style={{ fontSize: 40 * u, fontWeight: 800 }}>{name}</div>
              <div style={{ fontSize: 30 * u, color: MUTED }}>{[spec.handle, spec.date].filter(Boolean).join(" · ")}</div>
            </div>
          </div>
          <div style={{ fontSize: fitSize(text, [[90, 66], [180, 54]], 44) * u, lineHeight: 1.32 }}>
            <RevealText text={text} from={0} seconds={revealSeconds} />
          </div>
        </div>
      </AbsoluteFill>
      <SourceLabel text={spec.label} />
    </Field>
  );
};

export const EvidenceRouter: React.FC<SceneProps & { kind: string }> = ({ kind, ...props }) => {
  if (!props.spec.label) throw new Error(`${kind}: online material needs a source label`);
  if (kind === "article_card") return <ArticleCard {...props} />;
  if (kind === "quote_card") return <QuoteCard {...props} />;
  if (kind === "social_post") return <SocialPost {...props} />;
  if (!props.spec.image) throw new Error(`${kind}: needs the captured image`);
  return <CaptureScene {...props} paper={kind === "document_page"} />;
};
