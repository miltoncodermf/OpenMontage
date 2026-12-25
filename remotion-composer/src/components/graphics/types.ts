/** Motion graphics (`type: "graphic_scene"`). Every `at` is in seconds from the start of the scene. */

export type Tone = "warm" | "cool" | "wet" | "dry" | "accent";

export interface MapView { at: number; lon: number; lat: number; zoom: number; seconds?: number }
/** [west, south, east, north] in degrees; west may be larger than east across the date line. */
export type Bounds = [number, number, number, number];

export interface MapContent {
  /** Longitude in the middle of the map; 180 puts the Pacific there. */
  centerLon?: number;
  views: MapView[];
  areas?: { bounds: Bounds; tone: Tone; at: number; label?: string; until?: number; to?: { bounds: Bounds; at: number; seconds: number } }[];
  arrows?: { from: [number, number]; to: [number, number]; at: number; label?: string; until?: number; weak?: boolean }[];
  countries?: { name: string; tone: Tone; at: number; label?: string }[];
  points?: { lon: number; lat: number; label: string; at: number }[];
}

/** Same idea as the map, on a 3D Earth. Country labels need a position. */
export interface GlobeContent extends Pick<MapContent, "views" | "arrows"> {
  /** Coloured water by default; with `within`, a coloured part of that country instead. */
  areas?: (NonNullable<MapContent["areas"]>[number] & { within?: string })[];
  countries?: { name: string; tone: Tone; at: number; label?: string; lon: number; lat: number }[];
  /** Names of continents and oceans; on unless set to false. */
  names?: boolean;
}

export type SectionMark = "warm" | "winds" | "rise" | "cloud" | "rain" | "cold" | "fish" | "dry_west" | "wet_east";
/** A 3D slice through the ocean along the equator. `x` runs from -1 (west coast) to 1 (east coast). */
export interface OceanSectionContent {
  west: string;
  east: string;
  /** Where the warm water sits; later entries move it, and the cloud and rain with it. */
  warm: { at: number; x: number; width: number; seconds?: number }[];
  marks?: { kind: SectionMark; at: number; until?: number; label?: string }[];
  views?: { at: number; x: number; zoom: number; seconds?: number }[];
  sky?: "day" | "dark";
}

export interface LineChartContent {
  title: string;
  unit?: string;
  yMin: number;
  yMax: number;
  yTicks: number[];
  xTicks: [number, string][];
  series: { name: string; points: [number, number][]; at: number; seconds: number; tone?: Tone; quiet?: boolean }[];
  threshold?: { y: number; label: string; at: number };
  marks?: { x: number; y: number; label: string; at: number }[];
}

export interface BarChartContent {
  title: string;
  unit?: string;
  decimals?: number;
  bars: { label: string; value: number; at: number; tone?: Tone }[];
}

export interface BigNumberContent {
  value: number;
  from?: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  label: string;
  at: number;
  seconds?: number;
  /** A second line that gives the number its meaning, e.g. "a normal year: 0". */
  compare?: { text: string; at: number };
}

export interface ScaleContent { title: string; unit?: string; items: { label: string; value: number; at: number; tone?: Tone }[] }
export interface ChapterContent { number: number; total: number; title: string }
export interface RoadmapContent { title?: string; steps: string[]; current: number; at: number }
export type ClaimStatus = "confirmed" | "likely" | "disputed" | "false";
export interface ClaimContent { claim: string; status: ClaimStatus; at: number; reason?: string }

/** News: what is confirmed and what is not, at a stated date. */
export interface StatusBoardContent { asOf: string; known: { text: string; at: number }[]; unknown: { text: string; at: number }[] }
/** Science: each step causes the next. `loopAt`: the last one feeds the first again. */
export interface CauseChainContent { title?: string; steps: { text: string; at: number }[]; loopAt?: number }

/** Closing screen, filled by lib/end_card.py. `by` names the maker and is never translated. */
export interface CreditRow { name: string; by?: string; detail?: string; picture?: { src: string; seconds: number } }
export interface CreditsContent { sections: { kind: "sources" | "media"; rows: CreditRow[] }[]; note?: string }

export type GraphicSpec = {
  source?: string;
  /** Set by lib/thumbnails.py only: the video itself shows the source. */
  thumbnail?: boolean;
} & (
  | { template: "status_board"; content: StatusBoardContent }
  | { template: "cause_chain"; content: CauseChainContent }
  | { template: "map"; content: MapContent }
  | { template: "globe"; content: GlobeContent }
  | { template: "ocean_section"; content: OceanSectionContent }
  | { template: "line_chart"; content: LineChartContent }
  | { template: "bar_chart"; content: BarChartContent }
  | { template: "big_number"; content: BigNumberContent }
  | { template: "scale"; content: ScaleContent }
  | { template: "chapter"; content: ChapterContent }
  | { template: "roadmap"; content: RoadmapContent }
  | { template: "claim"; content: ClaimContent }
  | { template: "credits"; content: CreditsContent }
);
