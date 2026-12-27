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
/** The chapters as photo strips: `name` on the strip, `title` on the open one. Without `current` each strip opens at its `at`; with it that chapter opens at `at` and the finished ones are ticked. */
export interface AgendaContent { title?: string; chapters: { name: string; title?: string; src: string; focus?: [number, number]; at?: number }[]; current?: number; at?: number }
/** A plan in steps. `level` (0 to 1) is how much is left; a step without `at` is still to come and only outlined. At `backAt` the marker goes one step back and on again. */
export interface StairsContent { title?: string; steps: { label: string; text: string; level: number; amount?: string; at?: number }[]; backAt?: number }
export interface RoadmapContent { title?: string; steps: string[]; current: number; at: number }
export type ClaimStatus = "confirmed" | "likely" | "disputed" | "false";
export interface ClaimContent { claim: string; status: ClaimStatus; at: number; reason?: string }

/** News: what is confirmed and what is not, at a stated date. */
export interface StatusBoardContent { asOf: string; known: { text: string; at: number }[]; unknown: { text: string; at: number }[] }
/** Science: each step causes the next. `loopAt`: the last one feeds the first again. */
export interface CauseChainContent { title?: string; steps: { text: string; at: number }[]; loopAt?: number }

/** One clip in a pretend feed: a photo with shouted words. `mark` is a red circle: x, y and radius, 0 to 1 of the screen. */
export interface FeedClip { at: number; src: string; kind?: "loud" | "dull" | "great"; text?: string; seconds?: number; focus?: [number, number]; mark?: [number, number, number] }
export interface FeedContent {
  /** Each clip is swiped in at `at`; the first one is already there. */
  clips: FeedClip[];
  /** Dark room with neon light; `quietAt` turns it into calm paper. */
  loud?: boolean;
  quietAt?: number;
  /** The narrator speaks over the loud room, so the phone leaves room for the captions. */
  captioned?: boolean;
  /** The arm and lamps of a slot machine, pulled at every swipe. */
  lever?: boolean;
  /** The screen goes dark. */
  offAt?: number;
  /** Words or a photo beside the phone. */
  lines?: { text: string; at: number; tone?: "dull" | "great" | "small" }[];
  photo?: { src: string; at: number; focus?: [number, number] };
}

/** Two to four photo cards. `strong` prints the note in the accent colour; `spotlight` lets the other cards step back. */
export interface CardsContent {
  title?: string;
  cards: { name: string; at: number; src?: string; focus?: [number, number]; note?: string; noteAt?: number; strong?: boolean; number?: number }[];
  spotlight?: { card: number; at: number }[];
}

/** One photo, whole, as a print on the paper. `ratio` is its width divided by its height. */
export interface PrintContent { src: string; ratio: number; focus?: [number, number]; lines?: { text: string; at: number }[] }

/** `count` small videos fill a wall while the counter runs. */
export interface WallContent { count: number; label: string; images: { src: string }[]; at: number; seconds: number; note?: { text: string; at: number } }

/** Things that come to an end, beside a feed that does not. `words` puts text into the photo, for example on a cinema screen. */
export interface EndingsContent {
  things: { src: string; name: string; end: string; at: number; focus?: [number, number]; words?: { text: string; x: number; y: number; size: number } }[];
  feed: { images: { src: string }[]; name: string; end: string; at: number };
}

/** The job of a memory study on its screen: `target` words need the third key, pressed at `press`. */
export interface WordTestContent {
  words: { text: string; at: number; word?: boolean; target?: boolean; press?: number; ok?: boolean }[];
  keys: [string, string, string];
  /** Share of the target words that got the right key, in percent. */
  score?: { share: number; label: string; at: number; low?: boolean };
}

/** Two recordings of the same message. `levels` is the loudness and `melody` the pitch in Hz (null where there is none), both measured by lib/voice_shape.py. */
interface VoiceShape { name: string; text: string; levels: number[]; melody: (number | null)[]; at: number; seconds: number }
export interface VoicesContent { loud: VoiceShape; calm: VoiceShape; notes?: { text: string; at: number; x: number }[] }

/** The viewer's job: clap when the blue star shows up. The star itself is the overlay `signal_star`. */
export interface StarContent { at: number; lines: { text: string; at: number }[] }

/** A real average brain in a see-through head. `yaw` 0 shows the side with the face to the right, 60 looks at it from the front right. */
export interface BrainContent {
  views: { at: number; yaw: number; pitch?: number; zoom?: number; seconds?: number }[];
  /** The prefrontal cortex lights up. */
  front?: { at: number; label?: string };
  /** An age line; the front fills up until `done`, the ages at which it is finished. */
  ages?: { at: number; seconds: number; from: number; to: number; done: [number, number]; label: string };
  /** Places inside the brain that start to glow, in mm of the MNI space (right, front, up). */
  spots?: { points: [number, number, number][]; at: number; seconds: number };
  lines?: { text: string; at: number }[];
  head?: boolean;
}

/** Closing screen, filled by lib/end_card.py. `by` names the maker and is never translated. */
export interface CreditRow { name: string; by?: string; detail?: string; picture?: { src: string; seconds: number } }
export interface CreditsContent { sections: { kind: "sources" | "media"; rows: CreditRow[] }[]; dense?: boolean; note?: string }

export type GraphicSpec = {
  source?: string;
  /** Set by lib/thumbnails.py only: the video itself shows the source. */
  thumbnail?: boolean;
} & (
  | { template: "status_board"; content: StatusBoardContent }
  | { template: "cause_chain"; content: CauseChainContent }
  | { template: "feed"; content: FeedContent }
  | { template: "brain"; content: BrainContent }
  | { template: "cards"; content: CardsContent }
  | { template: "print"; content: PrintContent }
  | { template: "wall"; content: WallContent }
  | { template: "endings"; content: EndingsContent }
  | { template: "word_test"; content: WordTestContent }
  | { template: "voices"; content: VoicesContent }
  | { template: "star"; content: StarContent }
  | { template: "map"; content: MapContent }
  | { template: "globe"; content: GlobeContent }
  | { template: "ocean_section"; content: OceanSectionContent }
  | { template: "line_chart"; content: LineChartContent }
  | { template: "bar_chart"; content: BarChartContent }
  | { template: "big_number"; content: BigNumberContent }
  | { template: "scale"; content: ScaleContent }
  | { template: "chapter"; content: ChapterContent }
  | { template: "roadmap"; content: RoadmapContent }
  | { template: "agenda"; content: AgendaContent }
  | { template: "stairs"; content: StairsContent }
  | { template: "claim"; content: ClaimContent }
  | { template: "credits"; content: CreditsContent }
);
