# Review Director — topic-tutorial v3

**Read first:** `skills/meta/reviewer.md` and `skills/pipelines/explainer/compose-director.md` (final self-review). Model tier: `qa.frame_review` = fast for frame inspection; verdict by the main session.

## topic-tutorial deltas

1. Probe the master with `ffprobe`: 1920×1080, 30 fps, h264 + aac.
2. Loudness: **−14 LUFS ±1**, true peak **≤ −1 dBTP**.
3. Black/frozen frames: none unexplained. Run `python -m lib.motion_check <film> <props.json>`; fix every line it prints or explain it. A big number that flickers while it counts: start it close to its value (`from`).
4. Caption sync: timestamps monotonic, inside audio bounds, matching speech.
5. Diagram legibility via the validator (≥ 28 px labels, ≥ 44 px titles, ≥ 4.5:1, ≤ 7 nodes).
6. **No-fixture check:** no asset path with `TEST_ONLY_` or `tests/fixtures`; presenter assets are beautified-twin assets or the presenter is honestly absent.
7. **Online material:** `lib/evidence.vetting_problems(asset_manifest, project_dir)` returns `[]`, and the source label is readable on a frame of every evidence, photo and clip scene.
   Clips of people speaking: `lib/spoken_clips.spoken_clip_problems(props, asset_manifest, project_dir)` returns `[]`; no music or narrator is heard under them, and the captions are the words you hear.
8. **Content checks** (`lib/content_checks`, limits in `config/topic-tutorial/content_policy.yaml`): `number_problems` for the narration and for `screen_texts(cuts)`, `undated_source_problems(cuts)`, `phrasing_problems`, `variety_problems` and `twin_problems` all return `[]`. After the owner accepts the video, call `record_fingerprint` next to `record_use`. `lib/end_card.end_card_problems(props, credits)`, with the credits built again from the final scenes, must return `[]` too.
9. Write `artifacts/final_review.json` honestly. If a check was not run, say "not run". Never override a failing status.
