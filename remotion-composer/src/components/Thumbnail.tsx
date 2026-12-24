import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import { emWidth } from "../lib/language";

export interface ThumbnailText {
  layout: "headline" | "figure" | "versus";
  /** Words between *stars* are drawn in the accent colour. */
  text?: string;
  figure?: string;
  /** versus: what the left and the right of the picture show. */
  sides?: [string, string];
  /** Where the words go in a wide picture; an upright one has them at the top. */
  side?: "left" | "right";
  /** Small print, for a picture of another place or time. */
  note?: string;
}

const YELLOW = "#FFD23F";
const COLOURS = ["#E8A33A", "#2F8FE8"];

/** Words over one frame of the video, large enough to read in a phone feed. The bottom right stays free for the running time. */
export const Thumbnail: React.FC<ThumbnailText & { fontFamily?: string }> = ({ layout, text = "", figure, sides, side = "left", note, fontFamily }) => {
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
  const font = { fontFamily, fontWeight: 800, lineHeight: 1.04, letterSpacing: chinese ? 0 : "-0.02em", textShadow: `0 ${5 * u}px ${26 * u}px rgba(0,0,0,0.65)` } as const;
  const words = text.split("*").map((part, i) => <span key={i} style={{ color: i % 2 ? YELLOW : "#FFFFFF" }}>{part}</span>);
  const shade = tall || layout === "versus" ? "to bottom" : side === "left" ? "to right" : "to left";

  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: `linear-gradient(${shade}, rgba(5,10,18,0.86) 0%, rgba(5,10,18,0.62) 34%, rgba(5,10,18,0) 62%)` }} />
      <div style={{ position: "absolute", top: tall || layout === "versus" ? 70 * u : 0, bottom: tall || layout === "versus" ? undefined : 0, width: column, display: "flex", flexDirection: "column", justifyContent: "center",
        ...(tall || layout === "versus" ? { left: (W - column) / 2, alignItems: "center", textAlign: "center" as const } : { [side]: W * 0.045 }) }}>
        {figure ? <div style={{ ...font, fontSize: number, color: YELLOW, lineHeight: 0.95, whiteSpace: "nowrap" }}>{figure}</div> : null}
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
