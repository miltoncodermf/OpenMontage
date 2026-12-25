# Sound design

`lib/sound_design.py` adds the sound to a finished picture. The picture is not rendered again.

- **Music under the voice.** 20 dB below the voice while somebody speaks, with a small dip around 2.8 kHz where consonants live. It rises
  by up to 9 dB when nobody speaks: a little in a breath, fully in a pause of 1.2 s or more, and it is down again before the next word.
- **Effects.** Counters tick and land, bars grow, charts swell in, quotes get a highlighter, and at most one scene change in
  fifteen seconds gets a soft whoosh. Map labels are silent. Everything sits 3 dB below the kit's own level (`effects_db`). Each sound's own peak meets the moment on screen. Scenes that show or mention people being hurt get none.
- **Result.** One file at -14 LUFS with voice, music and effects. `sound_problems` refuses music or effects that are too loud for the voice.
- **Music without a track.** `lib/music_bed.py` makes a bed from scratch in three moods; `seed` changes key and pattern.

## Where the sounds come from

The 15 files in `assets/sfx` are from [SFX Kit by Wyzowl](https://wyzowl.com/sfx-kit/) 1.0.0, CC0 1.0: free for any use, no credit needed.
Its page says every sound was made from scratch with code, with no samples from other libraries. They were taken from the npm package
`@fastmotion/sfx` 0.7.0, which carries the kit as FLAC with its licence. Hashes, sync points and levels are in `assets/sfx/sounds.json`.
`effect_records` puts them in the asset manifest, so the kit is credited with the other sources.
