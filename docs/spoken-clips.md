# Real people speaking

A few seconds of a hearing, interview, talk or podcast, in the person's own voice, between two sentences of the narration.
Rules are in `config/topic-tutorial/rights_policy.yaml` under `spoken`, the code in `lib/spoken_clips.py` and `tools/video/spoken_clip.py`.

## What the viewer gets

The whole picture in a frame (never cropped, wide or upright), marked "REAL RECORDING", with the name, the job on that day, the event,
the date, and the exact words as captions. A sound-only recording shows a photo of the person with the voice as moving bars. The narrator
is silent, the music stops, and the source is on screen, on the end card and in the description. In a Chinese version the person keeps
their voice and gets Chinese captions.

## Which recordings

| `license` in the record | Used for | Condition |
|---|---|---|
| `public domain`, `CC0` | US federal government recordings: NASA, hearings on a committee's own site | credit; no hint that the agency backs the video |
| `CC BY ...`, `CC BY-SA ...` | recordings the owner released | the credit on screen |
| `fair-use excerpt` | interviews, talks, news, podcasts | the owner allowed fair use, the narration comments on it, 12 s at most |
| none of these | | put the words on a card (`as_quote`), the narrator reads them |

Always: the owner's own copy, never a stranger's upload. YouTube, TikTok and similar sites bar downloads, so look for the same recording on
the speaker's or broadcaster's own site, in the podcast feed (the `enclosure` address), or in an official archive. If a site refuses the
download, use the card. Never: films, music, sport, a child who can be recognised, or a voice or face made by AI to stand in for a real person.

Senate hearings: the committee's page embeds a player whose address holds `comm=` and `filename=`; the stream behind it is an `.m3u8`, of
which the tool fetches only the needed minutes. The official transcript is on govinfo.gov. Quote what is said on tape: written testimony
often has sentences that nobody spoke.

## Steps

1. **Find it.** `spoken_clip` with `action: find`, the words, and a `transcript` with times or the `recording`. It returns the time and
   the minute before and after. Read that minute: does the short piece still say what the person meant?
2. **Fill in the record** (below). Look for a second source with the same words, and for anything the person said or did since.
3. **Cut it.** `action: cut` with `start` and `record`. The tool cuts in the quiet beside the sentence, listens to the finished clip and
   compares it with the quote. `data["problems"]` must be `[]`. `end` moves the end when the last word was cut short, or to keep the laughter after it. Look at the clip and listen to it.
4. **Write around it.** The sentence before says who is about to speak and why it matters, the one after says what it means. A clip never
   repeats what the narrator has just said, and `supports_line` is the sentence it proves.
5. **Approval.** `approval_page.vetting_section` puts each clip on the page with its sound, the right to use it, what was said around it
   and the checks. Nothing is used without the owner's yes, and a changed file needs a new one.
6. **Place it.** `insert_clips(props, [{"after": 4, "asset": record}], voice, out)` opens a gap after sentence 4 in the picture, the
   captions and the narration. In a scene plan, give the clip a section of its own with one `spoken_clip` beat. For a sound-only recording
   pass a `photo` record (or name it beside the clip in `asset_requirements`).
7. **Check the video.** `spoken_clip_problems(props, manifest, project_dir)` must be `[]` before rendering: length, words, name, share of
   the runtime, no narrator over the clip, the comment on a fair-use clip still in the script, and every approval.
8. **Sound.** `sound_design.mix` adds the voices at the narrator's loudness and takes the music out. Mix again after moving a clip.

## The record

| Field | Meaning |
|---|---|
| `speaker`, `speaker_role` | name, and the job on the day of the recording |
| `event`, `place`, `said_on` | where and when (`YYYY-MM-DD`); if only the publication day is known, name the publication as the event |
| `recording_kind` | `hearing`, `interview`, `talk`, `podcast`, `news` or `statement` |
| `quote` | the words as spoken, with full stops; a swear word as `s**t`, and covered in the sound with `bleep` |
| `source_url`, `file_url`, `official_copy` | the page, the file's address, and how you know the copy is the owner's |
| `attribution`, `license`, `rights_note` | who is credited, and why the clip may be used |
| `corroborated_by` | addresses of an independent report or an official transcript with the same words |
| `in_context` | one sentence: why the short piece says what the person meant |
| `later` | what changed since, or "nothing found" and the day you looked |
| `before`, `after` | what was said around it; the tool fills these in by listening, an official transcript is better |
| `wording_note` | only if the software heard something else: what you hear when you listen |
| `supports_line`, `shows_children` | the sentence of the narration it proves; must be `false` |

## Notes

- `find` on a whole recording takes about 5 minutes for an hour of speech on four cores. A transcript makes it instant.
- The speech model downloads itself on first use. Behind a firewall that allows only huggingface.co, set `HF_HUB_DISABLE_XET=1`.
- Software mishears names and similar words ("weak breaks" for "weak brakes"), so listen before you write a `wording_note`.
