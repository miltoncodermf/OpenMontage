# Script Director — topic-tutorial v3

**Read first:** `skills/pipelines/explainer/script-director.md` (script structure, timestamps, enhancement cues). Model tier: deep (plus `critic.script` = deep review pass).

## topic-tutorial deltas

- **Pace:** 140–160 WPM (≈ 2.4–2.6 words/s) for 4–8 minutes typical.
- **Structure:** hook ≤ 15 s → why it matters → steps with proof → recap → CTA. Every step that makes a technical claim has a planned proof (diagram, capture, screenshot).
- **Fact linking:** every factual claim carries a `fact_id` into `fact_sheet.json`; claims with `untrusted_source: true` must be cross-checked or reworded.
- **Presenter marks:** mark each section's lines as intended for **presenter full-screen** (hook, section intros, outro) or **voice-over** (everything else — presenter PIP is a scene-director decision). Presenter lines should be conversational and short; the twin lip-syncs them.
- Write narration for the **locked voice** (`voice_profile`): no unpronounceable tokens; spell out symbols and code identifiers as they should be spoken; avoid literal punctuation the TTS would read aloud.
- **Names:** run `lib/pronunciation.unlisted(narration)` (with `"chinese"` for a Mandarin script). Record what it returns in one short test line, listen, and add each name to `config/pronunciation.yaml` before the narration is made (`docs/pronunciation.md`). Keep the written form in the script: the voice tools apply the list themselves.
- Output `artifacts/script.json` with scene IDs (`s1`, `s2`, …), narration text, estimated durations, presenter marks.
- Run the `critic.script` pass (deep tier) before checkpointing: pacing, claim sourcing, hook strength.
- **Numbers:** every number, also in words ("a quarter", "two million"), needs a fact in `fact_sheet.json` that states it, with a source and `published_at`. `lib/content_checks.number_problems` must return `[]` for the narration.
- **News and science modes:** set `metadata.mode` and `metadata.roles` (`{section id: part}`) and write the parts in the order given in `config/topic-tutorial/video_modes.yaml`. News: the event in the first sentence, who says so, then plainly what nobody knows yet; no guesses about causes or blame. Science: one question, one mechanism told as cause and effect, the evidence for it, and where it stops being true. `lib/video_modes.mode_problems(script, fact_sheet)` must return `[]`.
- **Real voices:** where a real person speaks (`docs/spoken-clips.md`), introduce them in one sentence (who, and why they would know), then stop: the clip says it, the narrator does not repeat it. The next sentence says what it means for the viewer. A fair-use clip needs that comment. Mark the place and the length (12 s at most, all clips together at most a quarter of the runtime).
- **Phrasing:** at most one "it's not X, it's Y" a minute (`phrasing_problems`).
- Set `metadata.hook_type` (`consequence`, `question`, `number`, `myth`, `demo`, `story`, `contrast`, `prediction`) and `metadata.topic_area` (for example `software`, `science`, `finance`, `legal`, `health`). Read `projects/footage_ledger.json` first and pick a hook type the last four videos did not use.
- **Three openings** (`lib/hooks.py`): write three first lines that differ in idea (for example the consequence, the number, the contrast), each a complete sentence a narrator would say plainly. Say the subject and the point within 5 seconds, state something a fact in `fact_sheet.json` says, and never tease what is being withheld. Name the later section that delivers on it in `payoff`. `package_problems(package, fact_sheet, script)` must return `[]`; rewrite a refused line instead of loosening a rule. It cannot judge meaning: check yourself that the cited facts really say what the line says, cause and effect included. Build the script with the best-scored line (`ranked`, `use_hook`) and carry on. Offer all three on the tap-to-approve page (`pick_options`, `approval_page.pick_section`) together with the scene plan, so there is no extra stop, and apply the owner's pick before any voice is recorded. The first scene must show what the line says. For a Chinese version write three Chinese lines of their own, not translations, with an `english` gloss for the owner, and settle the pick before `speak`.

## Review focus / success criteria
Mirror the manifest: logical flow, 140–160 WPM, claims linked to sources, every scene has narration and an estimated duration.
