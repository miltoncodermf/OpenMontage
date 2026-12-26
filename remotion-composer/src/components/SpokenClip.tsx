import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CaptionOverlay, CaptionProps, WordCaption } from "./CaptionOverlay";
import { SourceLabel } from "./evidence";
import { CJK, useWords } from "../lib/language";
import { resolveAsset } from "../lib/resolveAsset";

/**
 * A real person speaking on tape: the whole picture in a frame, with who, where and when below it and their exact words as captions.
 * Props come from the asset record through lib/spoken_clips.py `clip_cut`. The picture is silent here; lib/sound_design.py adds the voice.
 */

export interface SpokenClipSpec {
  id: string;
  speaker: string;
  /** Their job on the day they said it. */
  role?: string;
  event?: string;
  date?: string;
  quote: string;
  /** In the clip's own time. */
  words: WordCaption[];
  /** Size of the recording; missing when it is sound only. */
  width?: number;
  height?: number;
  /** Loudness from 0 to 1, LEVELS_PER_SECOND a second; drawn when the recording is sound only. */
  levels?: number[];
  /** A picture of the person or place for a sound-only recording. */
  photo?: { src: string; label: string; width: number; height: number };
}

const LEVELS_PER_SECOND = 15; // tools/video/spoken_clip.py
const INK = "#101218";
const BODY = `Inter, 'Helvetica Neue', Arial, ${CJK}, sans-serif`;
const BARS = 61;

/** The voice as moving bars, newest in the middle: past to the left, coming to the right. */
const Wave: React.FC<{ levels: number[]; color: string; width: number; height: number }> = ({ levels, color, width, height }) => {
  const at = (useCurrentFrame() / useVideoConfig().fps) * LEVELS_PER_SECOND;
  const step = width / BARS;
  return (
    <svg width={width} height={height}>
      {Array.from({ length: BARS }, (_, i) => {
        const offset = i - (BARS - 1) / 2;
        const x = at + offset * 0.5;
        const low = Math.floor(x);
        const level = (levels[low] ?? 0) + ((levels[low + 1] ?? 0) - (levels[low] ?? 0)) * (x - low);
        const h = Math.max(step * 0.5, level * height * (1 - Math.abs(offset) / BARS));
        return <rect key={i} x={(i + 0.22) * step} y={(height - h) / 2} width={step * 0.56} height={h} rx={step * 0.28} fill={color} opacity={offset <= 0 ? 1 : 0.35} />;
      })}
    </svg>
  );
};

export const SpokenClip: React.FC<{ src: string; clip: SpokenClipSpec; label: string; accentColor: string; headingFont?: string; captions: CaptionProps }> = ({
  src, clip, label, accentColor, headingFont, captions,
}) => {
  if (!label) throw new Error("spoken_clip: online material needs a source label");
  const frame = useCurrentFrame();
  const { fps, width: W, height: H } = useVideoConfig();
  const t = useWords();
  const u = Math.min(W, H) / 1080;
  const tall = H > W;
  const heard = !clip.width || !clip.height; // sound only
  const shape = heard ? clip.photo ?? { width: 16, height: 9 } : { width: clip.width!, height: clip.height! };
  const aspect = shape.width / shape.height;
  // The captions sit where the narrator's do, but never on the source label. The picture and the name tag share the space above them.
  const look = { fontSize: 42, ...captions, bottomOffset: Math.max(captions.bottomOffset ?? 80, 100 * u) };
  const top = (tall ? 200 : 48) * u;
  const bottom = look.bottomOffset + look.fontSize * 1.4 * (tall ? 2 : 1) + (tall ? 96 : 40) * u;
  // The whole recording is always visible: nothing of it is cropped, whatever its shape.
  const boxWidth = Math.min(tall ? W : W * 0.7, (H - top - bottom - (tall ? 340 : 128) * u) * aspect);
  const boxHeight = boxWidth / aspect;
  const textWidth = tall ? W - 120 * u : Math.max(boxWidth, 1320 * u);
  const enter = interpolate(frame, [0, 0.25 * fps], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const words = clip.words.map((w, i, all) => ({ ...w, word: `${i ? "" : "“"}${w.word}${i < all.length - 1 ? "" : "”"}` }));
  const picture = (style: React.CSSProperties) =>
    heard ? clip.photo && <Img src={resolveAsset(clip.photo.src)} style={style} /> : <OffthreadVideo src={resolveAsset(src)} style={style} muted />;

  return (
    <AbsoluteFill style={{ background: INK, overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: "scale(1.15)", opacity: enter }}>
        {picture({ width: "100%", height: "100%", objectFit: "cover", filter: `blur(${40 * u}px) brightness(0.32) saturate(0.8)` })}
      </AbsoluteFill>
      <div
        style={{
          position: "absolute", left: 0, right: 0, top, bottom, opacity: enter,
          display: "flex", flexDirection: "column", alignItems: "center", justifyContent: tall ? "center" : "flex-start",
        }}
      >
        <div style={{ position: "relative", width: boxWidth, height: boxHeight, flexShrink: 0, background: "#1B1F29", overflow: "hidden", boxShadow: `0 ${14 * u}px ${60 * u}px rgba(0,0,0,0.5)` }}>
          {picture({ width: "100%", height: "100%", objectFit: "contain", display: "block" })}
          {heard && (
            <AbsoluteFill style={{ alignItems: "center", justifyContent: clip.photo ? "flex-end" : "center", background: clip.photo ? "linear-gradient(transparent 45%, rgba(16,18,24,0.88))" : undefined, paddingBottom: clip.photo ? 28 * u : 0 }}>
              <Wave levels={clip.levels ?? []} color={accentColor} width={boxWidth * 0.8} height={boxHeight * (clip.photo ? 0.26 : 0.42)} />
            </AbsoluteFill>
          )}
          <div style={{ position: "absolute", left: 0, top: 0, padding: `${9 * u}px ${18 * u}px`, background: "rgba(16,18,24,0.86)", color: "#FFFFFF", fontFamily: BODY, fontSize: (tall ? 28 : 22) * u, fontWeight: 700, letterSpacing: "0.06em" }}>
            {t(heard ? "SOUND RECORDING" : "REAL RECORDING")}
          </div>
        </div>
        <div
          style={{
            width: textWidth, marginTop: (tall ? 34 : 16) * u, display: "flex", flexDirection: tall ? "column" : "row", alignItems: tall ? "flex-start" : "baseline",
            justifyContent: "space-between", gap: (tall ? 14 : 40) * u, color: "#FFFFFF", fontFamily: BODY,
          }}
        >
          <div style={{ borderLeft: `${8 * u}px solid ${accentColor}`, paddingLeft: 20 * u, flexShrink: 0, maxWidth: tall ? "100%" : "56%" }}>
            <div style={{ fontFamily: headingFont || BODY, fontSize: (tall ? 62 : 40) * u, fontWeight: 800, lineHeight: 1.15 }}>{clip.speaker}</div>
            <div style={{ fontSize: (tall ? 38 : 27) * u, fontWeight: 500, lineHeight: 1.3, color: "#E3E6EC" }}>{clip.role}</div>
          </div>
          <div style={{ fontSize: (tall ? 34 : 27) * u, fontWeight: 500, lineHeight: 1.3, color: "#B7BDCA", textAlign: tall ? "left" : "right", paddingLeft: tall ? 28 * u : 0 }}>
            <div>{clip.event}</div>
            <div>{clip.date}</div>
          </div>
        </div>
      </div>
      <CaptionOverlay words={words} {...look} />
      <SourceLabel text={clip.photo && clip.photo.label !== label ? `${label} | Photo: ${clip.photo.label}` : label} />
    </AbsoluteFill>
  );
};
