# Feature round 3: status

Approved by the owner on 24 December 2026. Order: footage sources, tap-to-approve sheets, faster renders, shorts, RedNote
version in Chinese, thumbnails and titles, news and science modes, AI images last. Calls to AI models are kept to what a
functional test needs. As in Phase 2, code is additive so it merges with the Mac branch in January.

## 1. More footage sources

- `footage_scout` takes photo briefs (`kind: "photo"`) besides clips, with the same checks, sheet and rights record.
- Internet Archive: the search now covers every collection but only films whose uploader states a public domain, CC BY or
  CC BY-SA licence, and takes the sharpest version under 150 MB instead of the site's 480p copy. "Flood" went from 1 usable
  licence among the hits to several hundred candidates. The licence is the uploader's own claim, so each clip carries a
  warning to check who made it.
- Tried live from the cloud machine on 24 December 2026: NASA clips and photos work from search to finished cut. Internet Archive
  search works; its downloads come from changing `*.archive.org` hosts that this network does not allow. Openverse answered
  that the day's 10 anonymous searches for this shared address were used up (a free client id lifts that). Mixkit shows a bot
  check, noaa.gov refuses the search (403) and the Library of Congress did not answer within 30 s. None of these is worked
  around; try them again from the Mac.

## 2. Tap-to-approve sheets

`lib/approval_page.py` builds a phone page: clips play, quotes are marked, each card has Use it / Reject (or Pick this one).
Answers are saved in the page's private database, readable and writable by the owner only, and carry the hash of the file
shown. `apply_decisions` ignores an answer when the file has changed since.

## 3. Faster renders

`video_compose` takes `scene_cache_dir`. The Explainer timeline is split where scenes start; a part is rendered again only if
something visible in it changed (scene, caption page, overlay, file contents, theme, position or renderer code). Sound is a
separate track. An interrupted render continues where it stopped. On a nine-second, three-scene piece of the El Niño video:
all scenes 69 s, one changed label 15 s, sound or nothing changed about 1 s; the picture matches a full render (49 dB PSNR).
Moving a scene in time re-renders it and everything after it.

## 4. Shorts from each video

`lib/shorts.py`: `cut_down(props, keep)` keeps the chosen narration sentences with their scenes, captions and sounds;
`cut_audio` cuts the finished narration and music the same way; `vertical(props, headline)` gives 1080x1920, larger captions low in the frame
and an opening headline. No new voice, footage or model call. Motion graphics, quote cards and app
scenes have an upright layout (all 35 El Niño scenes were checked). The drawn ocean always shows both countries, globes show the
whole disc, and flat maps keep the width of the wide video. Clips fill the frame; name the ones whose sides matter in `whole` and
they are shown at full width over a blurred copy of themselves.

## 5. RedNote version, all Chinese

The RedNote version is as long as the main video by default: every sentence and scene, on an upright canvas (`shorts.vertical` without
`cut_down`), with the end card. A short Chinese version is made only when the owner asks for one.

`lib/localized_version.py` turns an English piece into a Mandarin one without touching the scenes:
`strings_to_translate` lists every text the viewer reads, the agent translates them and the narration, and
`translation_problems` refuses what is left in English, changed numbers and dates, long captions, and a translated quote that
is not labelled as a translation. `speak` records the narration in a few long, directed takes, a speech
recogniser places the captions and catches wrong readings, and the scenes stretch to follow the voice (`scene_clock`). `rednote_post_problems`
checks the post. The voice is `voxcpm_tts` (VoxCPM2, Apache-2.0): free, local, 5 GB
once, about 4 times slower than real time on four cloud cores. The narrator is calm and plain, like a Chinese documentary, at about 230
characters a minute. Two earlier voices were rejected: Kokoro as flat and rushed, a directed Qwen3-TTS (`qwen3_tts`) as dramatic.
Map and globe names come from the map data in Chinese; the font (Noto Sans SC, OFL) is bundled as an npm package.

Someone who reads Mandarin should check the translation: the checks find omissions, not awkward wording.
RedNote has limited the reach of AI-made posts that are not labelled since February 2026, so the post always carries the label.

## 6. Three thumbnails and titles

`lib/thumbnails.py` draws thumbnails from the video's own scenes with a few large words, so no picture is generated and none
shows what the video does not contain. Four layouts: headline, figure, versus and split (two real pictures); 16:9 and RedNote's 3:4 cover. Every
thumbnail and title names the video's subject. A number that
the video never says, a long text, two alike options or an unlabelled stand-in picture are refused. Three thumbnails in both
sizes take about 25 s. The owner picks on the tap-to-approve page.

## 7. News and science modes

`config/topic-tutorial/video_modes.yaml` sets parts, length, pace, shot length and source rules for each mode;
`lib/video_modes.py` checks script, facts and scenes. News: key facts at most a week old, from two independent outlets, looked
up again on the day, and a board that says what is not known. Science: half of the facts from primary sources and the mechanism
shown as a moving graphic. New scenes: `status_board` and `cause_chain`, wide and upright.

## 8. AI illustrations

`lib/ai_illustration.py`. Only for an idea, a process, the future, the distant past or what is too small to see, only after two
failed searches for a real picture, and only in a drawn style. The picture is made once, labelled "AI-made illustration, not a
photo" on screen, approved like any other asset, and does not count as real-world footage. Checked with a stand-in for the
image model; no real image has been generated yet, because the cloud machine has no model or key.
