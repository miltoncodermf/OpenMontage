# Compose Director — topic-tutorial v3  🛑 gate

**Read first:** `skills/pipelines/explainer/compose-director.md`; then `skills/pipelines/topic-tutorial/review-director.md` for QA. Model tier: standard (frame review: fast).

## topic-tutorial deltas

- **Before rendering**, `lib/evidence.vetting_problems(asset_manifest, project_dir)` must return `[]`. Any entry blocks the render: get the owner's approval or replace the asset.
- **Clips:** `lib/footage.footage_problems(cuts, asset_manifest, ledger=load_ledger("projects/footage_ledger.json"), video_id=<project>)` must also return `[]` (2-4 s each, silent, allowed licence, no footage repeated here or in the last five videos). `real_world_share` should be 0.15-0.25. After the owner accepts the final video, call `record_use`.
- Route by `edit_decisions.render_runtime` as locked at proposal (`remotion` recommended for tutorials; `hyperframes` only if the owner chose it) at **1920×1080, 30 fps**. Blockers follow AGENT_GUIDE ("Escalate Blockers Explicitly"); no silent runtime swap.
- **Faster renders:** pass `scene_cache_dir: projects/<id>/render-cache` to `video_compose` on every Remotion render. Only scenes that changed are drawn again; use the same folder for every revision.
- **Mode and AI pictures:** `lib/video_modes.mode_problems(script, fact_sheet, cuts)` and `lib/ai_illustration.share_problems(cuts, asset_manifest)` must return `[]`.
- **Shorts:** after the owner accepts the main video, list `lib/shorts.sentences(captions)` and choose sentences that make one complete story of 30-60 s: a surprising fact first, then its cause, then an ending that needs nothing from the long video. Then `cut_down`, `cut_audio` (narration, and music with a 0.15 s fade), `vertical(props, headline)`, and render with its own `scene_cache_dir`. Look at a frame of every scene upright: labels, numbers and faces must be inside the frame.
- **RedNote version (all Chinese):** follow the steps at the top of `lib/localized_version.py` on the short or the full props. Translate meaning, not words: short spoken sentences, numbers unchanged, `|` where a caption page ends. A translated quote says 中文翻译 in its label. Write the narration for the ear: short clauses, contrast, a question or a turn now and then. Voice: `qwen3_tts`, recorded in one to three long takes (`speak(together=...)`), each with an `instruct` in Chinese that walks through it: feeling, pace, pauses, which words weigh more. Sentence-by-sentence takes jump in pitch and sound stitched. Let explaining lines move and grave lines breathe. Record two or three seeds and keep the one the recogniser reads best. Never squeeze the voice into the English timing: the scenes follow it. `kokoro_zh_tts` is only for a rough draft, it sounds flat. Never publish it before someone who reads Mandarin has checked it.
- **Mastering:** EBU R128 two-pass with `lib/loudness.master_two_pass(src, dst)` to **−14 LUFS ±1, true peak ≤ −1 dBTP**; `final_review.checks.loudness` re-measures the delivered file (`edit_decisions.metadata.loudness_target_lufs`).
- **QA** (see review-director): black/freeze frames, caption sync, **diagram legibility** via `lib/diagram_legibility.validate_cuts(cuts, canvas)` (labels ≥ 28 px, titles ≥ 44 px at 1080p scaled by canvas height, contrast ≥ 4.5:1, ≤ 7 nodes per beat), and the **no-fixture check** — `video_compose` runs the honesty guard; a `TEST_ONLY_`/`tests/fixtures` asset forces `final_review.status = "fail"`.
- Produce a **contact sheet** and the render report for the gate. Never present a `revise`/`fail` review as complete. Checkpoint `awaiting_human` and **end your turn**.
- Never run Remotion concurrently with lip-sync or captures.

## Review focus / success criteria
Mirror the manifest: render at target resolution/fps, A/V in sync, no frozen/black frames; schema-valid `render_report`, final MP4 passes ffprobe.
