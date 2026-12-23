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

export type GraphicSpec = { source?: string } & (
  | { template: "map"; content: MapContent }
  | { template: "line_chart"; content: LineChartContent }
  | { template: "bar_chart"; content: BarChartContent }
  | { template: "big_number"; content: BigNumberContent }
  | { template: "scale"; content: ScaleContent }
  | { template: "chapter"; content: ChapterContent }
  | { template: "roadmap"; content: RoadmapContent }
  | { template: "claim"; content: ClaimContent }
);
