# Pronunciation list

`config/pronunciation.yaml` says how names and terms sound. Every narration tool that runs on this machine reads it by itself:
`mlx_tts` (Kokoro and the presenter's own voice), `voxcpm_tts`, `qwen3_tts` and `kokoro_zh_tts`. Captions, word times
and the speech check keep the written form.

A name that a voice gets wrong is fixed once:

| Field | Voice | Example |
|---|---|---|
| `ipa` | Kokoro, English | `NOAA: nˈOə` (it spelled out N-O-A-A) |
| `say` | the presenter's own voice, English | `Kiribati: Kirri-bass` |
| `zh` | all Mandarin voices | `鳀: 提` (the character was skipped) |

- List only what a voice gets wrong. Chatterbox, the engine behind the presenter's voice, says El Niño, NOAA and ENSO correctly
  from the written word, so they have no `say`.
- For one script only: `pronunciations: {"Qdrant": "kwadrant"}` on `mlx_tts` or `voxcpm_tts`. It wins over the list.
- `lib/pronunciation.unlisted(text)` (add `"chinese"` for a Mandarin script) names what nobody has checked yet. Record those in one
  short line, listen, then add each to `terms` or `checked`.
- A changed entry makes a new recording of the Mandarin passages that contain it; the others are reused.
- Where kokoro-mlx does not run, `kokoro_sounds(text)` gives the same sounds for kokoro-onnx (`is_phonemes=True`), also
  where its dictionary (misaki) cannot be installed. Plain `create(text)` does not read the list.

The list is public: no private names in it.
