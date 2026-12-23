/** App scenes: imitation screens driven by a timeline. All times are seconds from the start of the scene. */

export type Rect = { x: number; y: number; w: number; h: number };

export type AppStep =
  | { kind: "focus"; at: number; target: string; seconds?: number; label?: string; zoom?: number }
  | { kind: "click"; at: number; target: string }
  | { kind: "keys"; at: number; keys: string[]; seconds?: number }
  | { kind: "badge"; at: number; n: number; text: string; seconds?: number }
  | { kind: "note"; at: number; target: string; text: string; seconds?: number }
  | { kind: "speed"; at: number; text: string; seconds?: number }
  | { kind: "wide"; at: number };

export type ChatContent = { title?: string; messages: { role: "user" | "assistant"; text: string; at: number; seconds?: number }[] };
export type EditorContent = { file: string; files?: string[]; language?: string; code: string; type?: { from: number; to: number; at: number; seconds: number } };
export type TerminalContent = { title?: string; prompt?: string; lines: { kind: "cmd" | "out"; text: string; at: number; seconds?: number }[] };
export type BrowserContent = { url: string; title?: string; image: string; regions?: Record<string, Rect>; typeAt?: number };
export type RepoContent = { owner: string; repo: string; description?: string; stars?: string; branch?: string; files: { name: string; note?: string; dir?: boolean }[]; readme?: string[] };
export type DashboardContent = { title: string; tiles: { label: string; value: string; at?: number }[]; bars?: { label: string; value: number; at?: number }[]; barsTitle?: string };
export type WindowsContent = { windows: { title: string; at: number; image?: string; lines?: string[]; x: number; y: number; w: number; h: number }[] };
export type ControlContent = { control: "toggle" | "button" | "field"; label: string; value?: string; at: number };
export type BeforeAfterContent = { before: string; after: string; beforeLabel?: string; afterLabel?: string; at: number; seconds?: number };

export type AppSpec = { steps?: AppStep[] } & (
  | { template: "chat"; content: ChatContent }
  | { template: "editor"; content: EditorContent }
  | { template: "terminal"; content: TerminalContent }
  | { template: "browser"; content: BrowserContent }
  | { template: "repo"; content: RepoContent }
  | { template: "dashboard"; content: DashboardContent }
  | { template: "windows"; content: WindowsContent }
  | { template: "control"; content: ControlContent }
  | { template: "before_after"; content: BeforeAfterContent }
);

/** Where things are at time `t`, in a fixed 1920x1080 space. `follow` is what the camera tracks when no step says otherwise. */
export type Layout = { targets: Record<string, Rect>; follow?: Rect };
