import React from "react";
import { AbsoluteFill, Freeze, Img, OffthreadVideo, useVideoConfig } from "remotion";
import { emWidth } from "../lib/language";

export interface ThumbnailText {
  layout: "headline" | "figure" | "versus" | "split";
  /** Words between *stars* are drawn in the accent colour. */
  text?: string;
  figure?: string;
  /** split: real footage or photos side by side. `seconds` picks the frame, `x` (0 to 1) the part that stays in view. */
  panels?: { src: string; seconds: number; x?: number }[];
  /** versus and split: what the left and the right of the picture show. */
  sides?: [string, string];
  /** Where the words go in a wide picture; an upright one has them at the top. */
  side?: "left" | "right";
  /** Small print, for a picture of another place or time. */
  note?: string;
  /** Dark words for a scene on light paper. Without it the words are white over a dark shade. */
  paper?: boolean;
  accent?: string;
}

/** Two real pictures with one word on each and the subject across both: the contrast is the message. */
const Split: React.FC<ThumbnailText & { fontFamily?: string }> = ({ text = "", sides = ["", ""], panels = [], note, fontFamily }) => {
  const { width: W, height: H, fps } = useVideoConfig();
  const tall = H > W;
  const u = Math.min(W, H) / 1080;
  const [w, h] = tall ? [W, H / 2] : [W / 2, H];
  const subject = text.replace(/\*/g, "");
  const shadow = `0 0 ${10 * u}px rgba(0,0,0,0.75), 0 ${6 * u}px ${44 * u}px rgba(0,0,0,0.8)`;
  const size = Math.min(300 * u, (W * 0.86) / (emWidth(subject) * 1.02));
  const word = Math.min(150 * u, (w * 0.84) / (Math.max(...sides.map(emWidth)) * 1.05));
  return (
    <AbsoluteFill style={{ background: "#05080D" }}>
      {panels.map((p, i) => {
        const fit = { width: "100%", height: "100%", objectFit: "cover" as const, objectPosition: `${(p.x ?? 0.5) * 100}% 50%`, filter: "contrast(1.14) saturate(1.15) brightness(0.86)" };
        return (
          <div key={i} style={{ position: "absolute", left: tall ? 0 : i * w, top: tall ? i * h : 0, width: w, height: h, overflow: "hidden" }}>
            {/\.(png|jpe?g|webp)$/i.test(p.src) ? <Img src={p.src} style={fit} /> : <Freeze frame={0}><OffthreadVideo muted src={p.src} startFrom={Math.round(p.seconds * fps)} style={fit} /></Freeze>}
            {/* One picture turned warm, the other cold, so they read apart at a glance. */}
            <AbsoluteFill style={{ background: i ? "#0B4E86" : "#B4560F", mixBlendMode: "soft-light", opacity: 0.85 }} />
          </div>
        );
      })}
      <AbsoluteFill style={{ background: tall ? "linear-gradient(to bottom, rgba(4,8,14,0) 26%, rgba(4,8,14,0.6) 50%, rgba(4,8,14,0) 74%)" : "linear-gradient(to bottom, rgba(4,8,14,0.72) 0%, rgba(4,8,14,0.25) 48%, rgba(4,8,14,0.1) 62%, rgba(4,8,14,0.7) 100%)" }} />
      {/* The seam starts under the subject, so it never cuts through a letter. */}
      {tall ? null : <div style={{ position: "absolute", background: "#FFFFFF", top: 60 * u + size * 1.2, bottom: 0, left: W / 2 - 4 * u, width: 8 * u }} />}
      <div style={{ position: "absolute", left: 0, right: 0, top: tall ? H / 2 - size * 0.55 : 60 * u, textAlign: "center", fontFamily, fontWeight: 800, fontSize: size, lineHeight: 1.1, letterSpacing: "-0.03em", color: "#FFFFFF", textShadow: shadow, whiteSpace: "nowrap" }}>{subject}</div>
      {sides.map((s, i) => (
        <div key={i} style={{ position: "absolute", left: tall ? 0 : i * w, width: w, ...(tall ? (i ? { bottom: 130 * u } : { top: 90 * u }) : { bottom: 120 * u }), textAlign: "center", fontFamily, fontWeight: 800, fontSize: word, lineHeight: 1.1, letterSpacing: "-0.01em", color: i ? "#8CCBFF" : "#FFB45C", textShadow: shadow, whiteSpace: "nowrap" }}>{s}</div>
      ))}
      {note ? <div style={{ position: "absolute", left: 24 * u, bottom: 20 * u, color: "rgba(255,255,255,0.92)", fontFamily, fontWeight: 600, fontSize: 28 * u, textShadow: shadow }}>{note}</div> : null}
    </AbsoluteFill>
  );
};

const YELLOW = "#FFD23F";
const PAPER = "#F2E6DC";
const COLOURS = ["#E8A33A", "#2F8FE8"];

/** Words over one frame of the video, large enough to read in a phone feed. The bottom right stays free for the running time. */
export const Thumbnail: React.FC<ThumbnailText & { fontFamily?: string }> = (props) => (props.layout === "split" ? <Split {...props} /> : <OneScene {...props} />);

const OneScene: React.FC<ThumbnailText & { fontFamily?: string }> = ({ layout, text = "", figure, sides, side = "left", note, paper, accent, fontFamily }) => {
  const { width: W, height: H } = useVideoConfig();
  const tall = H > W;
  const u = Math.min(W, H) / 1080;
  const column = tall || layout === "versus" ? W * 0.88 : W * 0.56;
  const chinese = /[\u4e00-\u9fff]/.test(text + (sides || []).join(""));
  const plain = text.replace(/\*/g, "");
  // The longest word has to fit the column, and the whole text three lines (four when upright).
  const longest = Math.max(...(chinese ? [1] : plain.split(/\s+/).map(emWidth)));
  const lines = layout === "versus" ? 1 : tall ? 4 : 3;
  const size = Math.min(layout === "figure" ? 118 * u : 215 * u, column / (longest * 1.08), (column * lines * 0.86) / Math.max(1, emWidth(plain) * 1.02));
  const number = figure ? Math.min(430 * u, column / (emWidth(figure) * 1.08)) : 0;
  const font = { fontFamily, fontWeight: 800, lineHeight: 1.04, letterSpacing: chinese ? 0 : "-0.02em", textShadow: paper ? `0 0 ${18 * u}px ${PAPER}, 0 0 ${8 * u}px ${PAPER}` : `0 ${5 * u}px ${26 * u}px rgba(0,0,0,0.65)` } as const;
  const [ink, loudInk] = paper ? ["#12151C", accent || "#D9480F"] : ["#FFFFFF", YELLOW];
  // Under a big number the starred words, normally the subject, get a line of their own that is as loud as the number.
  const loud = (part: string) => Math.min(330 * u, column / (emWidth(part) * 1.06));
  const words = text.split("*").map((part, i) => (
    <span key={i} style={{ color: i % 2 ? loudInk : ink, ...(i % 2 && layout === "figure" ? { display: "block", fontSize: loud(part), lineHeight: 1, whiteSpace: "nowrap" } : {}) }}>{part}</span>
  ));
  const shade = tall || layout === "versus" ? "to bottom" : side === "left" ? "to right" : "to left";
  // On paper the scene starts where the words end: a big number with its line below it is wider than a headline.
  const solid = layout === "figure" ? 47 : 35;

  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: paper ? `linear-gradient(${shade}, ${PAPER} 0%, ${PAPER} ${solid}%, ${PAPER}00 ${solid + 14}%)` : `linear-gradient(${shade}, rgba(5,10,18,0.86) 0%, rgba(5,10,18,0.62) 34%, rgba(5,10,18,0) 62%)` }} />
      <div style={{ position: "absolute", top: tall || layout === "versus" ? 70 * u : 0, bottom: tall || layout === "versus" ? undefined : 0, width: column, display: "flex", flexDirection: "column", justifyContent: "center",
        ...(tall || layout === "versus" ? { left: (W - column) / 2, alignItems: "center", textAlign: "center" as const } : { [side]: W * 0.045 }) }}>
        {figure ? <div style={{ ...font, fontSize: number, color: loudInk, lineHeight: 0.95, whiteSpace: "nowrap" }}>{figure}</div> : null}
        <div style={{ ...font, fontSize: size, textWrap: "balance" }}>{words}</div>
      </div>
      {layout === "versus" && sides ? sides.map((s, i) => (
        <div key={i} style={{ position: "absolute", bottom: (tall ? 300 : 96) * u, [i ? "right" : "left"]: W * 0.045, maxWidth: W * 0.44, padding: `${14 * u}px ${32 * u}px`, borderRadius: 14 * u, background: COLOURS[i], color: "#07121F", fontFamily, fontWeight: 800,
          fontSize: Math.min(132 * u, (W * 0.44 - 64 * u) / (Math.max(...sides.map(emWidth)) * 1.05)), lineHeight: 1.1, whiteSpace: "nowrap" }}>{s}</div>
      )) : null}
      {note ? <div style={{ position: "absolute", left: 24 * u, bottom: 20 * u, color: "#FFFFFF", background: "rgba(5,10,18,0.7)", padding: `${6 * u}px ${14 * u}px`, fontFamily, fontWeight: 600, fontSize: 30 * u }}>{note}</div> : null}
    </AbsoluteFill>
  );
};
