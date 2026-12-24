# Visual upgrade, Phase 2: plan and status

Recovered on 23 December 2026 from the approved plan. The full report and the Phase 1 code (render metrics, sound,
looks, hooks) are on `feat/tutorial-visual-upgrade` on the owner's Mac and are **not on GitHub yet**. Phase 2 is built
from GitHub `main`, so it only adds files and self-contained blocks, to merge cleanly with that branch later. Anything
that needs Phase 1 (the render gate, looks, music bed) waits for the merge.

## Order

| Step | What | Status |
|---|---|---|
| WS4 | Web evidence with source labels, vetting sheet, stricter photo choice | Built; first real captures made, 20-URL test still to do |
| WS5 | Screen scenes that move, app imitations | Built |
| WS7 | Stock and archive footage through the no-key connectors | Built; tried on NASA only |
| WS6 | Maps, chart builds, counting numbers, chapter cards | Built |
| Test render | New topic: this year's El Niño and its impact | Accepted by the owner on 24 December 2026 |
| WS10 | Variety, fact and policy checks | Built |

WS8 (AI images) and WS9 (news and science modes) are deferred.

## Owner decisions

- Third-party material is allowed if cited: short, muted, labelled, and approved one by one.
- The hidden browser reads public pages only, with no logins and an empty profile.
- New npm packages allowed: `shiki`, `@remotion/three`. No street-level maps.
- Mark a video as AI-altered when realistic AI scenes or the twin appear. No twin on finance, legal or health topics.
- Photos must be on point and current. A picture that needs the narration to make sense is refused.
- After the new-topic render, the render gate becomes blocking (`gate.mode` in the Phase 1 `render_targets.yaml`).

## Acceptance

**WS4.** At least 90 % of a 20-URL public test set captured with banners dismissed; the highlight on the quoted sentence
in at least 90 %; every online asset labelled on screen, in the description and in `sources.json`; every one approved
before composition; real-world evidence at least 15 % of runtime.

**WS5.** Camera follows the cursor or typing; focus box with dim; click ripples, arrows, keycaps, step badges, speed tags;
before-and-after split. At least 6 templates (chat, code editor, browser, GitHub page, dashboard, floating windows, single
control) filled with true content. At least 15 changes a minute inside captures; no still stretch over 7 s; every
sequence ends on a frame where the key command or output is readable; captures 30–40 % of runtime.

**WS7.** At least 80 % of 50 auto-picked clips judged on topic by the owner; every clip labelled with its licence; no clip
reused within a video or across the last 5; audio muted; clips 2–4 s; `config/topic-tutorial/rights_policy.yaml` switch
(`strict` or `cited`); real-world assets 15–25 % of runtime together with WS4.

**WS6.** Offline map scene from `world-atlas`; charts that build on cue words (within 0.25 s) and change at least every
3 s; big number, scale reference, chapter card, roadmap tracker, claim-status card; every chart and map has a source line;
no still stretch over 7 s.

**Phase 2 exit.** The new-topic render meets the Phase 1 targets (≤ 4 s per change, ≥ 10 strong changes a minute, ≥ 15
changes by 30 s, text on ≤ 40 % of frames, brightness ≥ 80, colourfulness ≥ 30, −12 to −18 dB between words) plus: ≥ 4
hard cuts a minute, motion ≥ 8.6, static share ≤ 0.25, edge density ≥ 0.06, palette variety ≥ 62, captures 30–40 %,
real-world assets 15–25 %, designed graphics ≤ 25 % of runtime.

**WS10.** No two of the last 5 videos share look, hook type, opening shot and music; every number carries a source and
date; at most one "it's not X, it's Y" a minute; the twin is blocked on finance, legal and health topics.

## WS4 parts

- `tools/capture/web_evidence.py`: headless capture of a public page or PDF, cropped to an exact quote.
- `lib/evidence.py`: record, on-screen label, vetting sheet, approvals bound to the file's hash, `sources.json`.
- `lib/visual_match.py`: refuses photos that are off point, outdated, too small or not free to use.
- `remotion-composer/src/components/evidence/`: page, document, article, quote and post scenes, and the source label.

Simplified from the plan: cookie banners and page metadata are handled by a few lines of script instead of the
autoconsent and Readability packages. Revisit if the 20-URL test falls short.

## WS5 parts

- `remotion-composer/src/components/capture/`: nine templates and the camera, focus box, pointer, keycaps and tags.
- `lib/app_scene.py`: refuses missing targets, still stretches over 7 s, a slow pace and a scene that ends without its receipt.

New files on purpose: `TerminalScene` and `ScreenshotScene` were reworked in Phase 1 on the Mac, so they are left alone here.
Not built: the window beside a presenter card (the existing presenter split can hold an app scene) and passing real
keystrokes from a sandbox recording.

## First run on real sites (23 December 2026)

- NOAA Climate Prediction Center, web page and PDF: 4 of 4 quotes found and highlighted.
- climate.gov answers automated visits with HTTP 403. The tool reports that and does not try to get around it.
- The Internet Archive's newest copy can predate a page that is rewritten in place; such a copy is no longer cited.
- Wikimedia Commons: image searches used a filter Commons does not know and found nothing, and a "too busy" answer was
  read as "no results", which sent the search on to one vague word. Both are fixed. For the privacy line, the check now
  refuses love padlocks on a bridge and keeps laptops with a lock.
- Commons limits this cloud machine's searches heavily, so photo picks for the El Niño video are still open.

## What WS7 built

- `tools/video/footage_scout.py`: `look` lays the steady shots of matching films out on one numbered sheet per narration
  line; `cut` turns the chosen shots into muted 1080p clips of up to 4.2 s, each with its rights record.
- `lib/footage.py` and `config/topic-tutorial/rights_policy.yaml`: licence rules (`strict` or `cited`), clip length, no
  repeats within a video or across the last five, share of real-world footage.
- Why two steps: the first version cut clips straight from the description. Of 8 clips, 4 had captions burned in and 1
  showed a satellite for a line about drought. Searching by description finds the film; only looking finds the shot.
- Uploads to the Internet Archive that state no licence are refused. They used to be recorded as "Public Domain / CC",
  including re-posted social media clips.
- Still to do: the 50-clip check by the owner, and Wikimedia Commons once it accepts searches from this machine.

## What WS6 built

- `remotion-composer/src/components/graphics/`: `graphic_scene` with eight templates (map, line chart, bar chart, big
  number, true-to-scale circles, chapter card, roadmap, claim verdict). The map is drawn offline from `world-atlas`.
- `lib/graphic_scene.py`: refuses a scene without a source, with a gap of more than 3 s in a chart or 7 s elsewhere,
  with a value off the axis, or still building when it ends. `cue_problems` checks the 0.25 s cue rule.
- 3D scenes (`@remotion/three`): `globe`, a textured Earth with named continents, and `ocean_section`, a slice of the
  Pacific that shows why rain follows warm water. The owner could not recognise the continents in a NASA clip and could
  not tell what a storm clip meant; both were replaced by these. On a server without a graphics chip they render at
  about half a second a frame; `video_compose` picks the right WebGL mode.

## El Niño test render, first cut (23 December 2026)

2:52, 35 scenes, stand-in voice, synthesised music, captions throughout. Measured with simple stand-ins for the Phase 1 metrics:

| Target | Result |
|---|---|
| At most 4 s per change, at least 10 changes a minute | 2.5 s, 24 a minute |
| At least 15 changes by 30 s | 12, missed |
| At least 4 hard cuts a minute | 12 |
| Brightness at least 80, colourfulness at least 30 | 130, 58 |
| Static share at most 0.25; no still stretch over 7 s | 0.12; none over 3 s |
| Real-world assets 15 to 25 % | 22 % |
| Captures 30 to 40 % | 13 % (quotes and one browser scene), missed |
| Designed graphics at most 25 % | 76 % with the 3D scenes and maps, missed |

The last two were set for software tutorials; a subject with no screens to capture needs its own mix. Text share, edge
density, palette variety and the level between words were not measured, because those tools are not on GitHub yet.

## What WS10 built

- `lib/content_checks.py` and `config/topic-tutorial/content_policy.yaml`. The script, scene and review directors call it.
- Numbers: reads digits and words ("a quarter", "more than sixty") in the narration and on screen, and looks for a fact that
  states them, with a source and a date. "A quarter" passes for 25.29 %, "a third" does not. It matches the number, not
  the meaning, so a person still reads the script.
- Variety: "no two of the last five videos share look, hook type, opening shot and music" is read as at most one of the
  four in common, which is stricter than refusing only a full match.
- Twin: blocked for finance, legal and health; it asks when a script reads like one of those but is labelled otherwise.
- On the El Niño video it found two graphics whose source line had no date, one of them citing only the Earth picture for
  a rice figure. Both are fixed.

Left for January, because it needs the Mac: merge with Phase 1, the render gate set to blocking, the owner's voice, the
50-clip check and the 20-page capture test.
