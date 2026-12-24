# Publish Director — topic-tutorial v3

**Read first:** `skills/pipelines/explainer/publish-director.md`. Model tier: fast.

## topic-tutorial deltas

- Publish = **local bundle only** (no upload): master MP4, subtitles (SRT/VTT), thumbnail, metadata.
- Build the list with `lib/attributions.build_attributions(asset_manifest)` / `format_attributions`.
- Write `sources.json` into the bundle from `lib/evidence.build_sources(asset_manifest)`; it holds the same labels the video shows, plus archive links and retrieval times.
- Description includes **chapter timestamps** from the scene plan and an **attributions list** built from every asset's `rights_status`/`license`/`source_url`/`attribution` (required for `sourced_*` assets; also credit self-captured sites by URL).
- **Three thumbnails and three titles** (`lib/thumbnails.py`): write options that differ in idea, not in wording (for example the cause, the contrast, the number). Make it look grown-up: prefer real footage, photos and satellite pictures to a model scene with toy-like shapes, and make one point that is clear in a second. For a contrast use `split` (two real pictures, one word on each, the subject across both). Set `subject` to what the video is about, in the viewer's words; every thumbnail and every title must name it, because a viewer often sees only one of the two. On a thumbnail the subject is among the largest words, never small print under a number. `package_problems` must return `[]`; `render_thumbnails` draws them from the video's own scenes at 1280x720, and at `COVER` (3:4) for RedNote. Shift the view with `content` so the subject sits beside the words, and look at each one at phone size. Offer them with `lib/approval_page.pick_section`, one section for thumbnails and one for titles; `picked` reads the answer.
- **RedNote post:** Chinese title (20 characters at most), body and 3-10 tags; `lib/localized_version.rednote_post_problems` must return `[]`. Tell the owner to switch on RedNote's AI-content label: the voice is synthetic.
- If the video has AI pictures, say so in the description.
- Include no private data: never bundle anything from the presenter profile `raw/` folder.
- Write `artifacts/publish_log.json`.

## Review focus / success criteria
Deliverables bundled; attributions complete for every sourced asset.
