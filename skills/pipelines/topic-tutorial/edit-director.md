# Edit Director — topic-tutorial v3

**Read first:** `skills/pipelines/explainer/edit-director.md` and `skills/pipelines/screen-demo/edit-director.md`. Model tier: standard. Schema: `schemas/artifacts/edit_decisions.schema.json`.

## topic-tutorial deltas

- **Frame math at 30 fps** from the *conditioned* narration audio: `frames = round(duration_seconds × 30)`; frame durations sum to total video duration.
- **Captions:** word captions `{word, startMs, endMs}` from the forced alignment; monotonic and inside audio bounds. State `alignment_method`. Show captions from the first word to the last, not only in the opening, and set `pageBreakAfter` on the last word of each sentence so a caption never mixes two sentences. Check that no caption covers a label or a chart axis.
- **Layer stack (bottom → top):** background visual (diagram / capture / screenshot / sourced media) → **presenter layer with alpha** (never baked in) → captions → overlays/callouts. Use each beat's normalized layout and `focus_region`; compute pixels from the canvas, not hard-coded values.
- **Canvas & aspect seam (§5.9):** compile with `ScenePlanAdapter.compile(..., canvas={width,height})` (default 1920×1080). Layout is normalized (`lib/layout.py` ↔ `remotion-composer/src/layouts/`); `focus_region` is validated, the presenter PIP is moved to a corner that does not cover it, and a `presenter_matte` asset is preferred (`presenterAlpha: true`). Diagrams with > 7 nodes are split into progressive-reveal beats. 9:16 is only the placeholder `layouts/portrait.ts` — do not render it in v3.
- **Clips of people speaking:** in a finished set of props, `lib/spoken_clips.insert_clips(props, clips, voice, out)` opens the gaps in picture, captions and narration together; never lay a clip over a running narration by hand. Put it where a scene ends anyway.
- **End card:** once the scenes are final, `lib/end_card.build_credits(props, asset_manifest, fact_sheet, outlets=...)` lists every source and clip the video really uses, and `add_end_card` puts them on a closing screen. It refuses a clip without a record and a website whose publisher is not named; name it in the fact's `outlet` or in `outlets`, never guess. The narration ends before the card, so let the music run on under it. For a translated version add the card after `localize`, with its `strings`. For a short, pass the `fact_ids` it uses. For a long video, `second_sources=False` leaves pages that only confirm a fact to the description; with more than 12 sources or photos the card switches to small type by itself and names the photographers together, one list per licence. A cropped copy of a photo needs its own entry in the manifest, with the same credit.
- **Capture sync:** use the capture step log (timestamps) to place callouts and zooms on the real action.
- Keep `render_runtime` exactly as locked at proposal; no silent swaps.
- **No fixtures:** edit decisions must not reference `TEST_ONLY_` or `tests/fixtures` paths.

## Review focus / success criteria
Mirror the manifest: exact 30 fps frame counts, caption timing matches word timings, cut/transition durations; frame durations sum to the total.
