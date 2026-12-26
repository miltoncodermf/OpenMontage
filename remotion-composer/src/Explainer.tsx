import {
  AbsoluteFill,
  Audio,
  Freeze,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { loadSpaceGrotesk } from "./lib/localFonts";
import { TextCard } from "./components/TextCard";
import { StatCard } from "./components/StatCard";
import { CalloutBox } from "./components/CalloutBox";
import { ComparisonCard } from "./components/ComparisonCard";
import { BarChart } from "./components/charts/BarChart";
import { LineChart } from "./components/charts/LineChart";
import { PieChart } from "./components/charts/PieChart";
import { KPIGrid } from "./components/charts/KPIGrid";
import { ProgressBar } from "./components/ProgressBar";
import { CaptionOverlay, CaptionProps, WordCaption } from "./components/CaptionOverlay";
import { SectionTitle } from "./components/SectionTitle";
import { StatReveal } from "./components/StatReveal";
import { HeroTitle } from "./components/HeroTitle";
import { Thumbnail, ThumbnailText } from "./components/Thumbnail";
import { HookTitle } from "./components/HookTitle";
import { AnimeScene } from "./components/AnimeScene";
import type { CameraMotion } from "./components/AnimeScene";
import { TerminalScene } from "./components/TerminalScene";
import type { TerminalStep } from "./components/TerminalScene";
import { ScreenshotScene } from "./components/ScreenshotScene";
import type { ScreenshotStep } from "./components/ScreenshotScene";
import { ProviderChip } from "./components/ProviderChip";
import { CJK, LanguageContext, useChineseFont } from "./lib/language";
import { resolveAsset } from "./lib/resolveAsset";
import type { ParticleType } from "./components/ParticleOverlay";
import { resolveTheme, type ThemeConfig, DEFAULT_THEME } from "./Root";
import { DiagramScene } from "./components/DiagramScene";
import type { DiagramSpec } from "./components/DiagramScene";
import { PresenterFullScreen } from "./components/PresenterFullScreen";
import type { PresenterBackdropSpec } from "./components/PresenterBackdrop";
import { PresenterPip } from "./components/PresenterPip";
import { PresenterScreenSplit } from "./components/PresenterScreenSplit";
import { EVIDENCE_KINDS, EvidenceRouter, SourceLabel } from "./components/evidence";
import type { EvidenceSpec } from "./components/evidence";
import { SpokenClip, SpokenClipSpec } from "./components/SpokenClip";
import { AppScene } from "./components/capture";
import type { AppSpec } from "./components/capture";
import { GraphicScene } from "./components/graphics";
import { StarSignal } from "./components/graphics/StarSignal";
import type { GraphicSpec } from "./components/graphics";

// Load Space Grotesk font for cinematic typography
const { fontFamily } = loadSpaceGrotesk(["400", "700"]);

// ---------------------------------------------------------------------------
// Animated Background — Gradient Mesh + Floating Orbs
// ---------------------------------------------------------------------------

// Parse hex color to RGB components
function hexToRgb(hex: string): { r: number; g: number; b: number } {
  const clean = hex.replace("#", "");
  const bigint = parseInt(clean.length === 3
    ? clean.split("").map(c => c + c).join("")
    : clean, 16);
  return { r: (bigint >> 16) & 255, g: (bigint >> 8) & 255, b: bigint & 255 };
}

// Detect if a color is "light" (for choosing grid/overlay treatment)
function isLightColor(hex: string): boolean {
  const { r, g, b } = hexToRgb(hex);
  return (r * 299 + g * 587 + b * 114) / 1000 > 128;
}

// Scrim painted behind a hero title. It has to wash *away* from the theme's
// text color: a dark scrim under a light theme's dark text drops the pair to
// ~3.4:1, which is the same legibility bug in reverse.
function heroScrim(theme: ThemeConfig): string {
  const { r, g, b } = hexToRgb(
    isLightColor(theme.backgroundColor) ? "#FFFFFF" : "#0F172A"
  );
  return (
    `radial-gradient(ellipse at center, rgba(${r},${g},${b},0.35) 0%, ` +
    `rgba(${r},${g},${b},0.55) 100%)`
  );
}

// Darken/lighten a color by mixing toward black or white
function shiftColor(hex: string, amount: number): string {
  const { r, g, b } = hexToRgb(hex);
  const clamp = (v: number) => Math.max(0, Math.min(255, Math.round(v)));
  if (amount < 0) {
    // Darken
    const f = 1 + amount;
    return `rgb(${clamp(r * f)}, ${clamp(g * f)}, ${clamp(b * f)})`;
  }
  // Lighten
  return `rgb(${clamp(r + (255 - r) * amount)}, ${clamp(g + (255 - g) * amount)}, ${clamp(b + (255 - b) * amount)})`;
}

const AnimatedBackground: React.FC<{ theme: ThemeConfig }> = ({ theme }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const bg = theme.backgroundColor;
  const primary = theme.primaryColor;
  const accent = theme.accentColor;
  const surface = theme.surfaceColor;
  const light = isLightColor(bg);

  // Slow-moving gradient angles
  const angle1 = 135 + Math.sin(frame / (fps * 8)) * 30;

  // Build gradient from theme colors instead of hardcoded dark blue
  const { r: bgR, g: bgG, b: bgB } = hexToRgb(bg);
  const { r: priR, g: priG, b: priB } = hexToRgb(primary);
  const { r: accR, g: accG, b: accB } = hexToRgb(accent);

  const gradient = `
    radial-gradient(ellipse at ${30 + Math.sin(frame / (fps * 10)) * 20}% ${40 + Math.cos(frame / (fps * 8)) * 20}%,
      rgba(${priR}, ${priG}, ${priB}, 0.15) 0%, transparent 60%),
    radial-gradient(ellipse at ${70 + Math.cos(frame / (fps * 7)) * 20}% ${60 + Math.sin(frame / (fps * 9)) * 25}%,
      rgba(${accR}, ${accG}, ${accB}, 0.1) 0%, transparent 55%),
    linear-gradient(${angle1}deg, ${bg} 0%, ${shiftColor(bg, light ? -0.05 : 0.05)} 40%, ${surface} 70%, ${bg} 100%)
  `;

  // Floating orbs — derived from theme chart colors with low opacity
  const orbColors = theme.chartColors.slice(0, 5);
  const orbOpacity = light ? 0.06 : 0.08;
  const orbs = [
    { x: 20, y: 30, size: 300, color: orbColors[0] || primary, speedX: 7, speedY: 11 },
    { x: 70, y: 60, size: 250, color: orbColors[1] || accent, speedX: 9, speedY: 8 },
    { x: 40, y: 80, size: 200, color: orbColors[2] || primary, speedX: 13, speedY: 6 },
    { x: 80, y: 20, size: 350, color: orbColors[3] || accent, speedX: 11, speedY: 14 },
    { x: 10, y: 70, size: 180, color: orbColors[4] || primary, speedX: 8, speedY: 10 },
  ];

  // Grid and overlay colors adapt to light vs dark backgrounds
  const gridColor = light ? "rgba(0,0,0,0.03)" : "rgba(255,255,255,0.02)";
  const fadeColor = light
    ? `rgba(${bgR},${bgG},${bgB},0.2)`
    : `rgba(${bgR},${bgG},${bgB},0.4)`;

  return (
    <AbsoluteFill style={{ background: gradient }}>
      {/* Floating glow orbs */}
      {orbs.map((orb, i) => {
        const ox = orb.x + Math.sin(frame / (fps * orb.speedX)) * 15;
        const oy = orb.y + Math.cos(frame / (fps * orb.speedY)) * 12;
        const { r, g, b } = hexToRgb(orb.color);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: `${ox}%`,
              top: `${oy}%`,
              width: orb.size,
              height: orb.size,
              borderRadius: "50%",
              background: `rgba(${r}, ${g}, ${b}, ${orbOpacity})`,
              filter: `blur(${orb.size * 0.4}px)`,
              transform: "translate(-50%, -50%)",
              willChange: "transform",
            }}
          />
        );
      })}

      {/* Subtle grid overlay */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `
            linear-gradient(${gridColor} 1px, transparent 1px),
            linear-gradient(90deg, ${gridColor} 1px, transparent 1px)
          `,
          backgroundSize: "60px 60px",
          opacity: 0.5 + Math.sin(frame / (fps * 20)) * 0.2,
        }}
      />

      {/* Top gradient fade for depth */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: "30%",
          background: `linear-gradient(to bottom, ${fadeColor}, transparent)`,
        }}
      />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------------------
// Types — aligned with edit_decisions artifact schema
// ---------------------------------------------------------------------------

interface Cut {
  id: string;
  source: string;
  in_seconds: number;
  out_seconds: number;
  layer?: string;
  type?: string;
  // Component-specific props
  text?: string;
  stat?: string;
  subtitle?: string;
  callout_type?: "info" | "warning" | "tip" | "quote";
  title?: string;
  // Video source trim — seek to this point in the source before playback.
  // Defaults to 0 (play from beginning). Use this instead of in_seconds for source trimming.
  source_in_seconds?: number;
  // Comparison props
  leftLabel?: string;
  rightLabel?: string;
  leftValue?: string;
  rightValue?: string;
  // Chart props
  chartData?: any[];
  chartSeries?: any[];
  chartColors?: string[];
  chartAnimation?: string;
  donut?: boolean;
  centerLabel?: string;
  centerValue?: string;
  showGrid?: boolean;
  showValues?: boolean;
  showLegend?: boolean;
  showMarkers?: boolean;
  xLabel?: string;
  yLabel?: string;
  columns?: 2 | 3 | 4;
  // Progress bar props
  progress?: number;
  progressLabel?: string;
  progressColor?: string;
  progressAnimation?: string;
  progressSegments?: any[];
  // Hero title props (when used as scene, not overlay)
  heroSubtitle?: string;
  // Styling overrides
  backgroundColor?: string;
  cardBackgroundColor?: string; // Inner card surface (comparison, kpi_grid); defaults to theme.surfaceColor
  backgroundImage?: string; // AI-generated or stock image rendered behind the component
  backgroundVideo?: string; // Video clip rendered behind the component (takes priority over backgroundImage)
  backgroundVideoStart?: number; // Seek position in seconds for background video (default 0)
  backgroundOverlay?: number; // Opacity of dark overlay on backgroundImage/backgroundVideo (0-1, default 0.55)
  color?: string;
  accentColor?: string;
  fontSize?: number;
  titleFontSize?: number;
  // Animation & transitions
  animation?: string;
  transition_in?: string;
  transition_out?: string;
  transition_duration?: number;
  transform?: {
    animation?: string;
    scale?: number;
    position?: string | { x: number; y: number };
  };
  // Anime scene props (type: "anime_scene")
  images?: string[];
  particles?: ParticleType;
  particleColor?: string;
  particleCount?: number;
  particleIntensity?: number;
  vignette?: boolean;
  lightingFrom?: string;
  lightingTo?: string;
  // Terminal scene props (type: "terminal_scene")
  steps?: TerminalStep[];
  terminalTitle?: string;
  prompt?: string;
  // Screenshot scene props (type: "screenshot_scene")
  screenshotSteps?: ScreenshotStep[];
  screenshotSize?: { width: number; height: number };
  cursorStartAt?: [number, number];
  // Diagram props (type: "diagram")
  diagramSpec?: DiagramSpec;
  diagramContinue?: boolean;
  // Presenter props (type: "presenter_fullscreen", "presenter_screen_split", or presenterPip overlay)
  presenterVideo?: string;
  /** Presenter clip is an alpha matte (ProRes 4444 / VP9): composited as a separate layer over a backdrop. */
  presenterAlpha?: boolean;
  /** Background catalog entry for the presenter (see lib/backdrops.py): procedural spec or plate image. */
  presenterBackdrop?: PresenterBackdropSpec;
  presenterScale?: number;
  /** Corner chosen by the adapter so the PIP never covers focusRegion. */
  presenterPipPosition?: "bottom-right" | "bottom-left" | "top-right" | "top-left";
  /** Normalized focus region {x,y,w,h} of what matters in this beat (spec §5.9). */
  focusRegion?: { x: number; y: number; w: number; h: number };
  presenterStartFrom?: number;
  presenterPip?: boolean | { position?: "bottom-right" | "bottom-left" | "top-right" | "top-left"; pipWidthPercent?: number; label?: string };
  presenterLabel?: string;
  splitRatio?: number;
  presenterSide?: "left" | "right";
  // Evidence scenes (types in EVIDENCE_KINDS) and the source line on any sourced image or clip
  evidence?: EvidenceSpec;
  // Imitation app screen with a camera operator (type: "app_scene")
  app?: AppSpec;
  // Maps, charts, numbers and structure cards that build on cue (type: "graphic_scene")
  graphic?: GraphicSpec;
  // A real person speaking on tape (type: "spoken_clip"); lib/sound_design.py adds the voice
  clip?: SpokenClipSpec;
  sourceLabel?: string;
  /** Upright videos: show the clip or picture at full width instead of cutting its sides off. */
  whole_picture?: boolean;
  /** Start this many seconds into the scene, for a cut-down that enters it late (lib/shorts.py). */
  scene_offset_seconds?: number;
  /** [seconds since the cut, seconds inside the scene]; written by lib/localized_version.py. */
  scene_clock?: [number, number][];
}

interface Overlay {
  type: "section_title" | "stat_reveal" | "hero_title" | "provider_chip" | "label" | "hook_title" | "thumbnail" | "signal_star";
  thumbnail?: ThumbnailText;
  // label: free-text overlay placed by a normalized rect (scene-plan layout.overlays)
  kind?: string;
  rect?: { x: number; y: number; w: number; h: number };
  items?: string[];
  in_seconds: number;
  out_seconds: number;
  text?: string;
  subtitle?: string;
  accentColor?: string;
  position?: string;
  // provider_chip
  providers?: string[];
  cycleSeconds?: number;
  label?: string;
}

interface AudioLayer {
  src: string;
  volume?: number;
}

interface AudioConfig {
  narration?: AudioLayer;
  music?: AudioLayer & {
    fadeInSeconds?: number;
    fadeOutSeconds?: number;
    /** Start playback from this offset in seconds (skip quiet intros).
     *  Use the audio_energy tool to find the optimal offset. */
    offsetSeconds?: number;
    /** Loop the music if it's shorter than the video duration. */
    loop?: boolean;
  };
}

export interface ExplainerProps {
  [key: string]: unknown;
  cuts: Cut[];
  overlays?: Overlay[];
  captions?: WordCaption[];
  // Optional caption layout overrides (e.g. bigger, fewer words, raised for 9:16 shorts)
  captionStyle?: {
    wordsPerPage?: number;
    fontSize?: number;
    bottomOffset?: number;
  };
  captionProps?: CaptionProps; // extra CaptionOverlay props, applied last
  audio?: AudioConfig;
  /** "zh": Chinese font, no spaces between caption words, and the scenes' own words in Chinese. */
  language?: string;
}

// ---------------------------------------------------------------------------
// Image Extensions
// ---------------------------------------------------------------------------

const IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"];
const VIDEO_EXTENSIONS = [".mp4", ".mov", ".webm", ".avi", ".mkv"];

function isImage(source: string): boolean {
  const lower = source.toLowerCase();
  return IMAGE_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

function isVideo(source: string): boolean {
  const lower = source.toLowerCase();
  return VIDEO_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

// ---------------------------------------------------------------------------
// Cinematic vignette overlay
// ---------------------------------------------------------------------------

const Vignette: React.FC = () => (
  <AbsoluteFill
    style={{
      background:
        "radial-gradient(ellipse at center, transparent 50%, rgba(0,0,0,0.6) 100%)",
      pointerEvents: "none",
    }}
  />
);

/** A wide picture in an upright frame with nothing cut off: the space above and below is the same picture, blurred and dark. */
const WholePicture: React.FC<{
  background: string;
  opacity: number;
  children: (style: React.CSSProperties) => React.ReactNode;
}> = ({ background, opacity, children }) => (
  <AbsoluteFill style={{ background, overflow: "hidden" }}>
    <AbsoluteFill style={{ opacity }}>
      <AbsoluteFill style={{ transform: "scale(1.15)" }}>
        {children({ width: "100%", height: "100%", objectFit: "cover", filter: "blur(36px) brightness(0.5)" })}
      </AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: "center", paddingBottom: "12%" }}>
        {children({ width: "100%", height: "auto", boxShadow: "0 12px 60px rgba(0,0,0,0.55)" })}
      </AbsoluteFill>
    </AbsoluteFill>
  </AbsoluteFill>
);

// ---------------------------------------------------------------------------
// Enhanced Image Scene — spring physics, parallax, variety
// ---------------------------------------------------------------------------

const ImageScene: React.FC<{ src: string; animation?: string; whole?: boolean }> = ({
  src,
  animation,
  whole,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Smooth spring fade-in
  const fadeIn = spring({ frame, fps, config: { damping: 18, stiffness: 80 } });

  // Fade-out for crossfade effect
  const fadeOutStart = durationInFrames - 8;
  const fadeOut = interpolate(frame, [fadeOutStart, durationInFrames], [1, 0.3], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  let scale = 1;
  let translateX = 0;
  let translateY = 0;
  const anim = animation || "zoom-in";

  // Progress with easing — smoother than linear
  const progress = interpolate(frame, [0, durationInFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  if (anim === "zoom-in") {
    scale = 1 + progress * 0.18;
  } else if (anim === "zoom-out") {
    scale = 1.18 - progress * 0.18;
  } else if (anim === "pan-left") {
    translateX = interpolate(progress, [0, 1], [40, -40]);
    scale = 1.15;
  } else if (anim === "pan-right") {
    translateX = interpolate(progress, [0, 1], [-40, 40]);
    scale = 1.15;
  } else if (anim === "ken-burns" || anim === "ken-burns-slow-zoom") {
    // Cinematic Ken Burns: gentle zoom + diagonal drift
    scale = 1 + progress * 0.22;
    translateX = interpolate(progress, [0, 1], [0, -25]);
    translateY = interpolate(progress, [0, 1], [0, -15]);
  } else if (anim === "parallax") {
    // Subtle parallax — foreground moves faster
    translateY = interpolate(progress, [0, 1], [15, -15]);
    scale = 1.1;
  }
  // "static" or "none" → just display

  if (whole) {
    return (
      <WholePicture background="#0F172A" opacity={fadeIn * fadeOut}>
        {(style) => <Img src={resolveAsset(src)} style={style} />}
      </WholePicture>
    );
  }

  return (
    <AbsoluteFill style={{ overflow: "hidden", background: "#0F172A" }}>
      <Img
        src={resolveAsset(src)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          opacity: fadeIn * fadeOut,
          transform: `scale(${scale}) translate(${translateX}px, ${translateY}px)`,
          willChange: "transform, opacity",
        }}
      />
      <Vignette />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------------------
// Enhanced Video Scene
// ---------------------------------------------------------------------------

const VideoScene: React.FC<{
  src: string;
  startFrom?: number;
  transitionIn?: string;
  transitionOut?: string;
  transitionDuration?: number;
  sceneDurationSeconds: number;
  backgroundColor?: string;
  whole?: boolean;
}> = ({
  src,
  whole,
  startFrom = 0,
  transitionIn,
  transitionOut,
  transitionDuration,
  sceneDurationSeconds,
  backgroundColor = "#0F172A",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const durationInFrames = Math.max(1, Math.round(sceneDurationSeconds * fps));

  const hardIn = ["cut", "none"].includes((transitionIn || "").toLowerCase());
  const hardOut = ["cut", "none"].includes((transitionOut || "").toLowerCase());
  const transitionFrames = Math.max(
    1,
    Math.round((transitionDuration ?? 8 / fps) * fps),
  );
  const fadeIn = hardIn
    ? 1
    : interpolate(frame, [0, transitionFrames], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
  const fadeOutStart = Math.max(0, durationInFrames - transitionFrames);
  const fadeOut = hardOut
    ? 1
    : interpolate(frame, [fadeOutStart, durationInFrames], [1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });

  if (whole) {
    return (
      <WholePicture background={backgroundColor} opacity={fadeIn * fadeOut}>
        {(style) => <OffthreadVideo src={resolveAsset(src)} startFrom={Math.round(startFrom * fps)} style={style} muted />}
      </WholePicture>
    );
  }

  return (
    <AbsoluteFill style={{ background: backgroundColor }}>
      <OffthreadVideo
        src={resolveAsset(src)}
        startFrom={Math.round(startFrom * fps)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          opacity: fadeIn * fadeOut,
        }}
        muted
      />
      <Vignette />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------------------
// Scene renderer — maps cut type / source to the right component
// ---------------------------------------------------------------------------

// Background image layer — renders an AI-generated/stock image behind data components
const BackgroundImageLayer: React.FC<{
  src: string;
  overlayOpacity?: number;
  children: React.ReactNode;
}> = ({ src, overlayOpacity = 0.55, children }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Subtle ken-burns on the background
  const progress = interpolate(frame, [0, durationInFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const bgScale = 1 + progress * 0.08;

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {/* Background image with subtle zoom */}
      <Img
        src={resolveAsset(src)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${bgScale})`,
          willChange: "transform",
        }}
      />
      {/* Dark overlay for readability */}
      <AbsoluteFill
        style={{
          background: `rgba(15, 23, 42, ${overlayOpacity})`,
        }}
      />
      {/* Component content on top */}
      {children}
    </AbsoluteFill>
  );
};

// Background video layer — plays a looping video behind component content with dark overlay
const BackgroundVideoLayer: React.FC<{
  src: string;
  startFrom?: number;
  overlayOpacity?: number;
  children: React.ReactNode;
}> = ({ src, startFrom = 0, overlayOpacity = 0.55, children }) => {
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {/* Background video */}
      <OffthreadVideo
        src={resolveAsset(src)}
        startFrom={Math.round(startFrom * fps)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
        }}
        muted
      />
      {/* Dark overlay for readability */}
      <AbsoluteFill
        style={{
          background: `rgba(15, 23, 42, ${overlayOpacity})`,
        }}
      />
      {/* Component content on top */}
      {children}
    </AbsoluteFill>
  );
};

const SceneRenderer: React.FC<{ cut: Cut; theme: ThemeConfig; captionLook: CaptionProps }> = ({ cut, theme, captionLook }) => {
  // Wrap component with background video or image if specified
  const maybeWrapWithBg = (element: React.ReactElement) => {
    if (cut.backgroundVideo) {
      return (
        <BackgroundVideoLayer
          src={cut.backgroundVideo}
          startFrom={cut.backgroundVideoStart ?? 0}
          overlayOpacity={cut.backgroundOverlay ?? 0.55}
        >
          {element}
        </BackgroundVideoLayer>
      );
    }
    if (cut.backgroundImage) {
      return (
        <BackgroundImageLayer
          src={cut.backgroundImage}
          overlayOpacity={cut.backgroundOverlay ?? 0.55}
        >
          {element}
        </BackgroundImageLayer>
      );
    }
    return element;
  };

  const rawBg = (cut.backgroundImage || cut.backgroundVideo) ? "transparent" : (cut.backgroundColor || theme.surfaceColor);
  const bgColor = (rawBg === theme.backgroundColor || rawBg === "#0F172A" || rawBg === "#0f172a") ? "transparent" : rawBg;
  const textColor = cut.color || theme.textColor;
  const accent = cut.accentColor || theme.accentColor;

  const renderCore = (): React.ReactElement => {
    // 0. Evidence scenes carry their own source label
    if (cut.type && EVIDENCE_KINDS.includes(cut.type) && cut.evidence) {
      return <EvidenceRouter kind={cut.type} spec={cut.evidence} accentColor={accent} headingFont={theme.headingFont} />;
    }

    if (cut.type === "spoken_clip" && cut.clip) {
      return <SpokenClip src={cut.source} clip={cut.clip} label={cut.sourceLabel ?? ""} accentColor={accent} headingFont={theme.headingFont} captions={captionLook} />;
    }

    // 1. Diagram scene (type: "diagram")
    if (cut.type === "diagram" && cut.diagramSpec) {
      return maybeWrapWithBg(
        <DiagramScene
          diagramSpec={cut.diagramSpec}
          continued={cut.diagramContinue}
          accentColor={accent}
          textColor={textColor}
          backgroundColor={bgColor}
        />
      );
    }

    // 2. Presenter Full Screen (type: "presenter_fullscreen")
    if (cut.type === "presenter_fullscreen") {
      return (
        <PresenterFullScreen
          src={cut.presenterVideo || cut.source || ""}
          startFrom={cut.presenterStartFrom ?? cut.source_in_seconds ?? 0}
          title={cut.title || cut.text}
          subtitle={cut.subtitle}
          accentColor={accent}
          textColor={textColor}
          alpha={cut.presenterAlpha}
          backdrop={cut.presenterBackdrop}
          presenterScale={cut.presenterScale}
          backdropColor={theme.backgroundColor || "#0F172A"}
        />
      );
    }

    if (cut.type === "app_scene" && cut.app) {
      return <AppScene app={cut.app} accentColor={accent} />;
    }

    if (cut.type === "graphic_scene" && cut.graphic) {
      return <GraphicScene graphic={cut.graphic} accentColor={accent} headingFont={theme.headingFont} />;
    }

    // Explicit component types — use theme-derived defaults for colors
    if (cut.type === "text_card" && cut.text) {
      return maybeWrapWithBg(
        <TextCard text={cut.text} fontSize={cut.fontSize} color={textColor} backgroundColor={bgColor} />
      );
    }
    if (cut.type === "stat_card" && cut.stat) {
      return maybeWrapWithBg(
        <StatCard stat={cut.stat} subtitle={cut.subtitle} accentColor={accent} backgroundColor={bgColor} />
      );
    }
    if (cut.type === "callout" && cut.text) {
      return maybeWrapWithBg(
        <CalloutBox
          text={cut.text} type={cut.callout_type} title={cut.title}
          borderColor={accent} backgroundColor={cut.backgroundColor || theme.surfaceColor}
          textColor={textColor} containerBackgroundColor={bgColor}
          fontSize={cut.fontSize} titleFontSize={cut.titleFontSize}
        />
      );
    }
    if (cut.type === "comparison" && cut.leftLabel && cut.rightLabel && cut.leftValue && cut.rightValue) {
      return maybeWrapWithBg(
        <ComparisonCard
          leftLabel={cut.leftLabel} rightLabel={cut.rightLabel}
          leftValue={cut.leftValue} rightValue={cut.rightValue}
          title={cut.title} backgroundColor={bgColor} textColor={textColor}
          cardBackgroundColor={cut.cardBackgroundColor || theme.surfaceColor}
        />
      );
    }
    if (cut.type === "hero_title" && cut.text) {
      return maybeWrapWithBg(
        <HeroTitle
          title={cut.text}
          subtitle={cut.heroSubtitle || cut.subtitle}
          accentColor={accent}
          textColor={textColor}
          subtitleColor={theme.mutedTextColor}
          scrimBackground={heroScrim(theme)}
        />
      );
    }
    if (cut.type === "terminal_scene" && cut.steps) {
      return maybeWrapWithBg(
        <TerminalScene
          title={cut.terminalTitle || "Terminal"}
          steps={cut.steps as TerminalStep[]}
          prompt={cut.prompt}
          accentColor={accent}
          backgroundColor={bgColor || theme.backgroundColor}
        />
      );
    }
    if (cut.type === "screenshot_scene" && cut.backgroundImage && cut.screenshotSteps) {
      return (
        <ScreenshotScene
          backgroundImage={cut.backgroundImage}
          backgroundSize={cut.screenshotSize}
          steps={cut.screenshotSteps as ScreenshotStep[]}
          accentColor={accent}
          cursorStartAt={cut.cursorStartAt}
        />
      );
    }

    // --- Chart types — use theme.chartColors as default palette ---
    if (cut.type === "bar_chart" && cut.chartData) {
      return maybeWrapWithBg(
        <BarChart
          data={cut.chartData} title={cut.title} colors={cut.chartColors || theme.chartColors}
          animationStyle={(cut.chartAnimation as any) || "grow-up"}
          showGrid={cut.showGrid} showValues={cut.showValues} backgroundColor={bgColor}
          textColor={textColor}
        />
      );
    }
    if (cut.type === "line_chart" && cut.chartSeries) {
      return maybeWrapWithBg(
        <LineChart
          series={cut.chartSeries} title={cut.title} colors={cut.chartColors || theme.chartColors}
          animationStyle={(cut.chartAnimation as any) || "draw"}
          showGrid={cut.showGrid} showMarkers={cut.showMarkers} showLegend={cut.showLegend}
          xLabel={cut.xLabel} yLabel={cut.yLabel} backgroundColor={bgColor}
          textColor={textColor}
        />
      );
    }
    if (cut.type === "pie_chart" && cut.chartData) {
      return maybeWrapWithBg(
        <PieChart
          data={cut.chartData} title={cut.title} colors={cut.chartColors || theme.chartColors}
          animationStyle={(cut.chartAnimation as any) || "expand"}
          donut={cut.donut} centerLabel={cut.centerLabel} centerValue={cut.centerValue}
          showLegend={cut.showLegend} backgroundColor={bgColor}
          textColor={textColor}
        />
      );
    }
    if (cut.type === "kpi_grid" && cut.chartData) {
      return maybeWrapWithBg(
        <KPIGrid
          metrics={cut.chartData} title={cut.title} columns={cut.columns}
          colors={cut.chartColors || theme.chartColors} animationStyle={(cut.chartAnimation as any) || "count-up"}
          backgroundColor={bgColor}
          cardBackgroundColor={cut.cardBackgroundColor || theme.surfaceColor}
          textColor={textColor}
        />
      );
    }
    if (cut.type === "progress_bar" && cut.progress !== undefined) {
      return maybeWrapWithBg(
        <AbsoluteFill
          style={{
            background: bgColor || theme.surfaceColor,
            display: "flex", alignItems: "center", justifyContent: "center",
            padding: "80px 120px",
          }}
        >
          {cut.title && (
            <div style={{
              position: "absolute", top: 120, fontSize: 48, fontWeight: 700,
              color: textColor, textAlign: "center", width: "100%",
              zIndex: 1,
            }}>
              {cut.title}
            </div>
          )}
          <ProgressBar
            progress={cut.progress} label={cut.progressLabel}
            color={cut.progressColor || accent}
            animationStyle={(cut.progressAnimation as any) || "fill"}
            segments={cut.progressSegments} backgroundColor={cut.backgroundColor || theme.surfaceColor}
          />
        </AbsoluteFill>
      );
    }

    // --- Anime scene (multi-image crossfade + particles) ---
    if (cut.type === "anime_scene" && cut.images && cut.images.length > 0) {
      return (
        <AnimeScene
          images={cut.images}
          animation={(cut.animation as CameraMotion) || "ken-burns"}
          particles={cut.particles}
          particleColor={cut.particleColor}
          particleCount={cut.particleCount}
          particleIntensity={cut.particleIntensity}
          backgroundColor={cut.backgroundColor}
          vignette={cut.vignette ?? true}
          lightingFrom={cut.lightingFrom}
          lightingTo={cut.lightingTo}
          sceneDurationSeconds={cut.out_seconds - cut.in_seconds}
        />
      );
    }

    // --- Media types (image / video fallback) ---
    const animation = cut.animation || cut.transform?.animation;

    if (cut.source && isImage(cut.source)) {
      return maybeWrapWithBg(<ImageScene src={cut.source} animation={animation} whole={cut.whole_picture} />);
    }

    if (cut.source && isVideo(cut.source)) {
      return maybeWrapWithBg(
        <VideoScene
          src={cut.source}
          startFrom={cut.source_in_seconds ?? 0}
          transitionIn={cut.transition_in}
          transitionOut={cut.transition_out}
          transitionDuration={cut.transition_duration}
          sceneDurationSeconds={cut.out_seconds - cut.in_seconds}
          backgroundColor={cut.backgroundColor}
          whole={cut.whole_picture}
        />,
      );
    }

    // Final fallback — try as image if source exists, otherwise show text_card
    if (cut.source) {
      return maybeWrapWithBg(<ImageScene src={cut.source} animation={animation} whole={cut.whole_picture} />);
    }

    // No source, no type — render as text card with cut id as fallback
    return <TextCard text={cut.text || cut.id} color={textColor} backgroundColor={bgColor} />;
  };

  const coreElement = cut.sourceLabel && cut.type !== "spoken_clip" ? (
    <AbsoluteFill>
      {renderCore()}
      <SourceLabel text={cut.sourceLabel} />
    </AbsoluteFill>
  ) : renderCore();

  // If presenter screen split is requested
  if (cut.type === "presenter_screen_split" && cut.presenterVideo) {
    return (
      <PresenterScreenSplit
        presenterSrc={cut.presenterVideo}
        startFrom={cut.presenterStartFrom ?? 0}
        presenterSide={cut.presenterSide || "left"}
        splitRatio={cut.splitRatio || 0.35}
        accentColor={accent}
        alpha={cut.presenterAlpha}
        backdrop={cut.presenterBackdrop}
      >
        {coreElement}
      </PresenterScreenSplit>
    );
  }

  // If PIP presenter overlay is requested on top of this scene
  if (cut.presenterPip && cut.presenterVideo) {
    const pipPos = typeof cut.presenterPip === "object" ? cut.presenterPip.position : cut.presenterPipPosition || "bottom-right";
    const pipW = typeof cut.presenterPip === "object" ? cut.presenterPip.pipWidthPercent : 25;
    const pipLabel = typeof cut.presenterPip === "object" ? cut.presenterPip.label : cut.presenterLabel;
    return (
      <PresenterPip
        presenterSrc={cut.presenterVideo}
        startFrom={cut.presenterStartFrom ?? 0}
        position={pipPos || "bottom-right"}
        pipWidthPercent={pipW || 25}
        accentColor={accent}
        label={pipLabel}
        alpha={cut.presenterAlpha}
      >
        {coreElement}
      </PresenterPip>
    );
  }

  return coreElement;
};

// ---------------------------------------------------------------------------
// Overlay renderer
// ---------------------------------------------------------------------------

// Label overlay: text placed by a normalized rect. Sizes are for 1080p and scale with canvas height; the
// smallest text is 30 px so on-screen credits and chips stay legible.
const LabelOverlay: React.FC<{ overlay: Overlay; theme: ThemeConfig }> = ({ overlay, theme }) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();
  const scale = height / 1080;
  const r = overlay.rect as { x: number; y: number; w: number; h: number };
  const kind = overlay.kind ?? "label";
  const fade = interpolate(frame, [0, Math.round(fps * 0.3)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const big = kind === "title" || kind === "section_title";
  const pill = ["chip", "url_chip", "pinned_label", "label", "chip_stack"].includes(kind);
  const fontSize = Math.round((big ? 72 : kind === "recap_list" ? 42 : 32) * scale);
  const items = overlay.items ?? [];
  return (
    <div
      style={{
        position: "absolute",
        left: `${r.x * 100}%`,
        top: `${r.y * 100}%`,
        width: `${r.w * 100}%`,
        minHeight: `${r.h * 100}%`,
        opacity: fade,
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: Math.round(10 * scale),
        boxSizing: "border-box",
        padding: pill ? `${Math.round(8 * scale)}px ${Math.round(20 * scale)}px` : `${Math.round(6 * scale)}px`,
        borderRadius: pill ? Math.round(12 * scale) : 0,
        background: pill ? "rgba(15,23,42,0.82)" : "rgba(15,23,42,0.55)",
        border: pill ? `2px solid ${theme.accentColor}` : "none",
        color: theme.textColor,
        fontFamily: theme.headingFont || undefined,
        fontSize,
        fontWeight: big ? 800 : 600,
        lineHeight: 1.2,
        zIndex: 20,
      }}
    >
      {items.length > 0
        ? items.map((it, i) => (
            <div
              key={i}
              style={{
                opacity: interpolate(frame, [i * Math.round(fps * 0.8), i * Math.round(fps * 0.8) + Math.round(fps * 0.4)], [0, 1], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                }),
              }}
            >
              {it}
            </div>
          ))
        : overlay.text}
    </div>
  );
};

const OverlayRenderer: React.FC<{ overlay: Overlay; theme: ThemeConfig }> = ({
  overlay,
  theme,
}) => {
  if (overlay.type === "hook_title") {
    return <HookTitle text={overlay.text ?? ""} accentColor={overlay.accentColor || theme.accentColor} fontFamily={theme.headingFont} />;
  }
  if (overlay.type === "signal_star") {
    return <StarSignal corner={overlay.position === "top-left" ? "top-left" : "top-right"} />;
  }
  if (overlay.type === "thumbnail" && overlay.thumbnail) {
    return <Thumbnail {...overlay.thumbnail} panels={overlay.thumbnail.panels?.map((p) => ({ ...p, src: resolveAsset(p.src) }))} fontFamily={theme.headingFont} />;
  }
  if (overlay.type === "section_title") {
    return (
      <SectionTitle
        title={overlay.text ?? ""}
        subtitle={overlay.subtitle}
        accentColor={overlay.accentColor || theme.accentColor}
        textColor={theme.textColor}
        position={(overlay.position as any) || "top-left"}
      />
    );
  }
  if (overlay.type === "stat_reveal") {
    return (
      <StatReveal
        stat={overlay.text ?? ""}
        label={overlay.subtitle}
        accentColor={overlay.accentColor || theme.accentColor}
        textColor={theme.textColor}
        position={(overlay.position as any) || "bottom-right"}
      />
    );
  }
  if (overlay.type === "hero_title") {
    return (
      <HeroTitle
        title={overlay.text ?? ""}
        subtitle={overlay.subtitle}
        accentColor={overlay.accentColor || theme.accentColor}
        textColor={theme.textColor}
        subtitleColor={theme.mutedTextColor}
        scrimBackground={heroScrim(theme)}
      />
    );
  }
  if (overlay.type === "label" && overlay.rect) {
    return <LabelOverlay overlay={overlay} theme={theme} />;
  }
  if (overlay.type === "provider_chip" && overlay.providers) {
    return (
      <ProviderChip
        providers={overlay.providers as string[]}
        cycleSeconds={overlay.cycleSeconds}
        position={(overlay.position as any) || "bottom-right"}
        accentColor={overlay.accentColor}
        label={overlay.label}
      />
    );
  }
  return null;
};

// ---------------------------------------------------------------------------
// Main composition
// ---------------------------------------------------------------------------

/** Plays a scene on another clock: `points` are [seconds since the cut, seconds inside the scene]. Used when a translated voice is slower. */
const SceneClock: React.FC<{ points: [number, number][]; children: React.ReactNode }> = ({ points, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const inside = interpolate(frame / fps, points.map((p) => p[0]), points.map((p) => p[1]), { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <Freeze frame={inside * fps}>
      <Sequence durationInFrames={Math.ceil(points[points.length - 1][1] * fps) + 1}>{children}</Sequence>
    </Freeze>
  );
};

export const Explainer: React.FC<ExplainerProps> = (props) => {
  const { cuts, overlays, captions, audio } = props;
  const { fps, durationInFrames } = useVideoConfig();

  // Resolve theme from props — playbook name, theme name, or custom themeConfig
  const base = resolveTheme(props as Record<string, unknown>);
  const zh = props.language === "zh";
  useChineseFont(props, props.language);
  const theme = zh ? { ...base, headingFont: `${base.headingFont || fontFamily}, ${CJK}`, bodyFont: `${base.bodyFont}, ${CJK}` } : base;
  const captionLook: CaptionProps = {
    wordsPerPage: props.captionStyle?.wordsPerPage ?? 6,
    fontSize: props.captionStyle?.fontSize ?? 42,
    bottomOffset: props.captionStyle?.bottomOffset ?? 80,
    color: theme.textColor,
    highlightColor: theme.captionHighlightColor,
    backgroundColor: theme.captionBackgroundColor,
    ...(zh ? { wordSeparator: "", fontFamily: theme.headingFont } : {}),
    ...props.captionProps,
  };

  return (
    <LanguageContext.Provider value={props.language || "en"}>
    <AbsoluteFill style={{ background: theme.backgroundColor, fontFamily: theme.headingFont || fontFamily }}>
      {/* Layer 0: Animated gradient background — driven by theme */}
      <AnimatedBackground theme={theme} />

      {/* Layer 1: Visual scenes */}
      {cuts.map((cut) => {
        const from = Math.round(cut.in_seconds * fps);
        const duration = Math.round((cut.out_seconds - cut.in_seconds) * fps);

        return (
          <Sequence key={cut.id} from={from} durationInFrames={duration}>
            {cut.scene_clock ? (
              <SceneClock points={cut.scene_clock}>
                <SceneRenderer cut={cut} theme={theme} captionLook={captionLook} />
              </SceneClock>
            ) : cut.scene_offset_seconds ? (
              <Sequence from={-Math.round(cut.scene_offset_seconds * fps)}>
                <SceneRenderer cut={cut} theme={theme} captionLook={captionLook} />
              </Sequence>
            ) : (
              <SceneRenderer cut={cut} theme={theme} captionLook={captionLook} />
            )}
          </Sequence>
        );
      })}

      {/* Layer 2: Overlays (section titles, stat reveals, hero titles) */}
      {overlays?.map((overlay, i) => {
        const from = Math.round(overlay.in_seconds * fps);
        const duration = Math.round(
          (overlay.out_seconds - overlay.in_seconds) * fps
        );

        return (
          <Sequence key={`overlay-${i}`} from={from} durationInFrames={duration}>
            <OverlayRenderer overlay={overlay} theme={theme} />
          </Sequence>
        );
      })}

      {/* Layer 3: Captions (word-by-word highlight) */}
      {captions && captions.length > 0 && (
        <CaptionOverlay
          words={captions}
          {...captionLook}
          stopsMs={cuts.filter((c) => c.type === "spoken_clip").map((c) => c.in_seconds * 1000)}
        />
      )}

      {/* Layer 4: Audio — narration */}
      {audio?.narration?.src && (
        <Audio src={resolveAsset(audio.narration.src)} volume={audio.narration.volume ?? 1} />
      )}

      {/* Layer 4: Audio — music with offset, fade in/out, and optional loop */}
      {audio?.music?.src && (
        <Audio
          src={resolveAsset(audio.music.src)}
          startFrom={Math.round((audio.music.offsetSeconds ?? 0) * fps)}
          loop={audio.music.loop ?? false}
          loopVolumeCurveBehavior="repeat"
          volume={(f) => {
            const baseVol = audio.music!.volume ?? 0.1;
            const fadeInDur = (audio.music!.fadeInSeconds ?? 2) * fps;
            const fadeOutDur = (audio.music!.fadeOutSeconds ?? 3) * fps;
            const totalFrames = durationInFrames;

            // Fade in
            const fadeIn = interpolate(f, [0, fadeInDur], [0, baseVol], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            // Fade out
            const fadeOut = interpolate(
              f,
              [totalFrames - fadeOutDur, totalFrames],
              [baseVol, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            );
            return Math.min(fadeIn, fadeOut);
          }}
        />
      )}
    </AbsoluteFill>
    </LanguageContext.Provider>
  );
};
