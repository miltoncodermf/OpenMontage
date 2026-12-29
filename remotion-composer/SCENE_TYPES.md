# Remotion Composer — Scene & Overlay Cheat Sheet

Authoritative list of `cut.type` and `overlay.type` values the `Explainer` composition accepts. Each row maps to a dispatch case in `src/Explainer.tsx`.

When you add a new component, append it here and in `src/components/index.ts`.

---

## Cut types (`cut.type`)

| `type` | Component | Required fields | Common fields | Purpose |
|---|---|---|---|---|
| *(none — video)* | `OffthreadVideo` | `source` (path to mp4) | `source_in_seconds`, `animation` (zoom-in, ken-burns), `in_seconds`, `out_seconds` | Play an MP4 clip directly |
| *(none — image)* | `Img` | `source` (path to png/jpg) | `animation`, `in_seconds`, `out_seconds` | Play a still with Ken Burns |
| `text_card` | `TextCard` | `text` | `fontSize`, `backgroundVideo`, `backgroundOverlay`, `color` | Large-typography beat |
| `hero_title` | `HeroTitle` | `text` | `heroSubtitle`, `backgroundVideo`, `backgroundOverlay` | Title/end card |
| `stat_card` | `StatCard` | `stat` | `subtitle`, `accentColor`, `backgroundVideo` | A single big number |
| `callout` | `CalloutBox` | `text` | `callout_type` (info/warning/tip/quote), `title`, `backgroundVideo`, `fontSize`, `titleFontSize` | Boxed message with bullets |
| `comparison` | `ComparisonCard` | `leftLabel`, `leftValue`, `rightLabel`, `rightValue` | `title`, `backgroundColor` | Side-by-side compare |
| `bar_chart` | `BarChart` | `chartData` | `chartAnimation`, `showValues`, `showGrid`, `backgroundVideo` | Animated bars |
| `line_chart` | `LineChart` | `chartSeries` | `chartAnimation`, `xLabel`, `yLabel`, `showMarkers` | Animated line |
| `pie_chart` | `PieChart` | `chartData` | `donut`, `centerLabel`, `centerValue`, `showLegend` | Pie / donut |
| `kpi_grid` | `KPIGrid` | `chartData` | `title`, `columns`, `chartAnimation` | 2–4 column KPI grid |
| `progress_bar` | `ProgressBar` | `progress` | `progressLabel`, `progressColor`, `progressSegments` | Animated progress |
| `anime_scene` | `AnimeScene` | `images` (list) | `particles`, `lightingFrom`, `lightingTo`, `vignette` | Still-image anime scene with particles + camera motion |
| **`terminal_scene`** | **`TerminalScene`** | **`steps`** (list of cmd/out/pause/pill) | **`terminalTitle`, `prompt`, `accentColor`** | **Synthetic terminal animation — NO real capture needed. See [`.agents/skills/synthetic-screen-recording/SKILL.md`](../.agents/skills/synthetic-screen-recording/SKILL.md)** |
| **`screenshot_scene`** | **`ScreenshotScene`** | **`backgroundImage`** (path in `public/`), **`screenshotSteps`** (list of overlays) | **`screenshotSize` (natural px w/h), `cursorStartAt`, `accentColor`** | **Approach-1 synthetic UI — drop any screenshot, animate scripted overlays on top (cursor, click_pulse, type_into, bubble_append, typing_dots, highlight_box, callout_balloon). Viewer-indistinguishable from a real recording for 15–30s focused demos. Coordinates are normalized (0–1) against the contain-fit rect. See [`.agents/skills/synthetic-ui-recording/SKILL.md`](../.agents/skills/synthetic-ui-recording/SKILL.md) (planned).** |

### Evidence scenes (online material, always with a source label)

All five take one `evidence` object, built from the asset record by `lib/evidence.evidence_props`; do not write it by hand. In a scene plan, set `visual_type` and name the asset in `asset_requirements`.

| `type` | Shows | Needs |
|---|---|---|
| `evidence_scene` | The captured web page; the camera pushes in and a highlighter runs along the quoted sentence | `image`, `boxes`, `label` |
| `document_page` | The same, for a PDF page on a desk | `image`, `boxes`, `label` |
| `article_card` | Outlet, headline, author and date re-set large, beside the page | `headline`, `outlet`, `label` |
| `quote_card` | One quotation, word by word (also for a right of reply), with a photo of the speaker when there is one | `quote`, `label`, `mark` (a phrase to mark), `photo{src, focus, label}` |
| `social_post` | A post re-set as a card | `quote`, `author`, `label` |

Optional: `highlightAt` (seconds), `zoom`, `handle`. Any `sourced_image` or `sourced_clip` cut shows `sourceLabel` in the same place. With `whole_picture: true` it is shown at full width over a blurred copy of itself, for upright videos where the sides matter.

### A real person speaking

`type: "spoken_clip"` with `clip`, built from the asset record by `lib/spoken_clips.clip_cut` (or `insert_clips`); do not write it by hand. It shows the whole recording in a frame with the name, role, event, date and the exact words as captions, or a photo with moving voice bars for a sound-only recording. The picture is silent: `lib/sound_design.mix` adds the voice and stops the music. How to find, cut and approve one: `docs/spoken-clips.md`.

### App scenes (imitation screens with a camera operator)

`type: "app_scene"` with `app: {template, content, steps}`. Every time is `at`, in seconds from the start of the scene, so an action can sit exactly on its cue word. The camera follows typing and streaming text on its own. Fill the content with **true** output, code and files, never invented results. `lib/app_scene.app_problems(app, duration)` must return `[]`. Types: `src/components/capture/types.ts`.

| `template` | `content` | Targets for steps |
|---|---|---|
| `chat` | `title`, `messages[{role, text, at, seconds}]`; user text is typed before `at`, assistant text streams from `at` | `message:N`, `composer` |
| `editor` | `file`, `files[]`, `language`, `code` (17 lines of 68 characters), `type{from, to, at, seconds}` | `line:N`, `file:NAME` |
| `terminal` | `title`, `prompt`, `lines[{kind: cmd or out, text, at, seconds}]` | `line:N` |
| `browser` | `url`, `title`, `image`, `regions{name: rect 0-1}`, `typeAt` | `address`, `page`, region names |
| `repo` | `owner`, `repo`, `description`, `stars`, `files[{name, note, dir}]`, `readme[]` | `repo`, `description`, `stars`, `code_button`, `files`, `file:NAME`, `readme` |
| `dashboard` | `title`, `tiles[{label, value, at}]`, `bars[{label, value, at}]`, `barsTitle` | `tile:N`, `bars`, `bar:N` |
| `windows` | `windows[{title, at, image or lines, x, y, w, h}]` (0-1 of the frame) | `window:N` |
| `control` | `control` (`toggle`, `button`, `field`), `label`, `value`, `at` | `control` |
| `before_after` | `before`, `after`, `beforeLabel`, `afterLabel`, `at`, `seconds` | `before`, `after` |

| Step | Effect |
|---|---|
| `focus` `{target, seconds, label, zoom}` | Pushes in, draws a box and dims the rest |
| `click` `{target}` | The pointer glides there and clicks at `at` |
| `keys` `{keys[]}` | Keycaps, for shortcuts |
| `badge` `{n, text}` | Step number and name |
| `note` `{target, text}` | Pointer label under a target |
| `speed` `{text}` | A tag such as "▶▶ 4×" for sped-up work |
| `wide` | Pulls back |

End on the receipt: the last `focus` holds the key line or result until the scene ends.

### Motion graphics

`type: "graphic_scene"` with `graphic: {template, content, source}`. Every `at` is in seconds from the start of the scene. `source` is printed on screen and required for everything but `chapter`, `roadmap`, `agenda`, `stairs`, `cards`, `print`, `feed`, `endings`, `voices`, `star` and `credits`. All templates also have an upright layout. `lib/graphic_scene.graphic_problems(graphic, duration)` must return `[]`. `tone` is `warm`, `cool`, `wet`, `dry` or `accent`. Types: `src/components/graphics/types.ts`. The bottom fifth of the frame is kept free for captions and the source line.

| `template` | `content` |
|---|---|
| `map` | `centerLon` (180 for the Pacific), `views[{at, lon, lat, zoom}]`, `areas[{bounds: [w, s, e, n], tone, at, label, until, to{bounds, at, seconds}}]`, `arrows[{from, to, at, label, until, weak}]`, `countries[{name, tone, at, label}]`, `points[{lon, lat, label, at}]` |
| `globe` | A real 3D Earth (`@remotion/three`). `views`, `arrows` as for the map (zoom 0.7 to 2.2); `areas` colour the water, or part of one country with `within`; `countries[{name, tone, at, label, lon, lat}]`; `names: false` hides the continent names. Use it, not `map`, whenever viewers must recognise where they are |
| `ocean_section` | 3D slice of an ocean: `west`, `east`, `warm[{at, x, width, seconds}]` (x from -1 to 1; cloud and rain follow it), `marks[{kind, at, until, label}]` with kind `warm`, `winds`, `rise`, `cloud`, `rain`, `cold`, `fish`, `dry_west`, `wet_east`, `views[{at, x, zoom}]` (wide videos only: an upright one always shows both sides) |
| `line_chart` | `title`, `unit`, `yMin`, `yMax`, `yTicks`, `xTicks[[x, text]]`, `series[{name, points, at, seconds, tone, quiet}]`, `threshold{y, label, at}`, `marks[{x, y, label, at}]` |
| `bar_chart` | `title`, `unit`, `decimals`, `bars[{label, value, at, tone}]` (from zero) |
| `big_number` | `value`, `from`, `decimals`, `prefix`, `suffix`, `label`, `at`, `seconds`, `compare{text, at}` |
| `scale` | `title`, `unit`, `items[{label, value, at, tone}]` as circles with true areas |
| `chapter` | `number`, `total`, `title` |
| `roadmap` | `title`, `steps[]`, `current`, `at` |
| `agenda` | The chapters as photo strips: `title`, `chapters[{name, title, src, focus, at}]` (2 to 6), each opening at its `at`. With `current` the same board comes back before a chapter: that strip opens wide with its full `title` at `at`, the finished ones are ticked. For long videos: once near the start, then before every chapter |
| `stairs` | A plan in steps that goes down to zero (or up): `title`, `steps[{label, text, level, amount, at}]` with `level` 0 to 1 for how much is left; a step without `at` is only outlined, so the scene can come back with one step more. `backAt` sends the marker one step back and on again |
| `claim` | `claim`, `status` (`confirmed`, `likely`, `disputed`, `false`), `at`, `reason` |
| `status_board` | News: `asOf` (date), `known[{text, at}]`, `unknown[{text, at}]`, 1 to 3 lines each |
| `cause_chain` | Science: `title`, `steps[{text, at}]` (3 to 5), `loopAt` when the last step feeds the first |
| `cards` | Two to four cards with a photo each, such as the people a chapter is about or the steps of a plan: `title`, `cards[{name, src, note, at, noteAt, number, focus, strong}]`, `spotlight[{card, at}]` dims the others |
| `print` | One photo shown whole, as a print on paper: `src`, `ratio` (width divided by height), `lines[{text, at}]` with up to 3 words or short phrases |
| `feed` | A pretend feed of short videos on a phone, made of real photos: `clips[{at, src, kind, text, seconds, focus, mark}]` with kind `loud` (shouted words, `*yellow*`, red circle), `dull` or `great`; `loud` for a dark neon room and `quietAt` to turn it into paper; `lever` puts the arm and lamps of a slot machine on the phone; `lines[{text, at, tone}]` or `photo{src, at}` beside it; `offAt` switches the screen off; `captioned` keeps a loud phone clear of the captions. No real app is imitated, and swipes under 0.4 s apart are refused because they flicker |
| `wall` | `count` small videos fill a wall while the number runs: `label`, `images[{src}]`, `at`, `seconds`, `note{text, at}` |
| `endings` | `things[{src, name, end, at, focus, words{text, x, y, size}}]` (one or two) whose bars fill up, beside `feed{images, name, end, at}` that never gets there |
| `word_test` | The computer job of a memory study: `words[{text, at, word, target, press, ok}]`, `keys[3]`, `score{share, label, at, low}` |
| `voices` | The same message said twice, `loud` and `calm`, drawn from the recordings by `lib/voice_shape.voice_shape` (loudness bars and the melody of the voice), with `notes[{text, at, x}]` |
| `brain` | A real average brain (152 MRI scans) that turns in a see-through head: `views[{at, yaw, pitch, zoom}]`, `front{at, label}` lights the prefrontal cortex, `ages{at, seconds, from, to, done, label}` fills it, `spots{points, at, seconds}` glow inside (mm, MNI space), `lines[{text, at}]` |
| `star` | The viewer's small job, "blue star = one clap": `at`, `lines[{text, at}]`. The star to spot later is the overlay `signal_star`. Let the narrator say what it is for ("a small memory test"), or viewers wonder what the star means |
| `credits` | Closing screen with every source and clip credit. Not written by hand: `lib/end_card.py` builds it from the scenes, the asset manifest and the fact sheet |

---

## Overlay types (`overlay.type`)

| `type` | Component | Required fields | Common fields | Purpose |
|---|---|---|---|---|
| `section_title` | `SectionTitle` | `text` | `accentColor`, `position` (top-left, etc.) | Tiny section label |
| `stat_reveal` | `StatReveal` | `text` | `subtitle`, `accentColor`, `position` | Corner stat badge |
| `hero_title` | `HeroTitle` (as overlay) | `text` | `subtitle` | Full-frame title overlay |
| **`provider_chip`** | **`ProviderChip`** | **`providers`** (list of strings) | **`cycleSeconds`, `position`, `accentColor`, `label`** | **Rotating badge that cycles through provider names — used in AI-generated-motion scenes to show which model produced the clip** |

`signal_star` (`position`: `top-right` or `top-left`) is the blue star that viewers have to spot; it comes without a sound. `hook_title` (`text`) is the headline a vertical video opens with. `thumbnail` is drawn by `lib/thumbnails.py` only.

Props for other versions: `language: "zh"` switches built-in words, map names and the font to Chinese; `canvas: {width, height}` sets the size; `scene_offset_seconds` on a cut starts its scene part-way in, for shorts; `scene_clock` plays a scene on the clock of a slower voice.

---

## Adding a new scene type

1. Create the React component in `src/components/MyScene.tsx`. Use `interpolate(frame, [inFrame, outFrame], [from, to])` and `spring(...)` for motion. Read `useCurrentFrame()` and `useVideoConfig()`.
2. Export it in `src/components/index.ts`.
3. Add the `type` to the `Cut` interface in `src/Explainer.tsx` (and any new prop fields).
4. Add a dispatch case in `SceneRenderer`:
   ```tsx
   if (cut.type === "my_scene" && cut.mySceneData) {
     return maybeWrapWithBg(<MyScene ... />);
   }
   ```
5. Document it in this file. That's what makes it discoverable to the next agent.

## Existing synthetic-UI components

Currently only `TerminalScene` exists. The pattern generalizes — likely candidates to add next, if a pipeline needs them:

- `ChatTranscript` — Claude/Cursor/GPT chat-bubble timeline with typing animation
- `EditorScene` — VS Code-style code editor with syntax highlight + cursor motion
- `PrReview` — GitHub PR diff view with inline-comment reveals
- `SlackThread` — Slack thread with avatars + reaction pops
- `TicketBoard` — Jira / Linear card moving across columns

Pattern: follow `TerminalScene.tsx` — a `steps` list of timeline primitives, cursor-advancing durations, spring-based reveals, optional non-blocking pills/badges.
