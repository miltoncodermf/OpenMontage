# YouTube upload package

`lib/youtube_package.py` turns a finished video into what YouTube Studio asks for, ready to paste or upload:

| File | Goes into |
|---|---|
| `title.txt` | Title |
| `description.txt` | Description: intro, chapters, sources, footage credits, AI note, hashtags |
| `tags.txt` | Tags, separated by commas |
| `subtitles.en.srt`, `subtitles.zh-Hans.srt` | Subtitles, "With timing" |

The agent writes the words (`spec`, see the module docstring). The module takes chapter times from the scenes and subtitle
times from the narration, and lists as sources only pages and clips that are in the video, plus the fact sheet. It calls no AI service.

It writes nothing while one of these is left:

- YouTube's limits: title 100 characters, description 5,000, tags 500 as YouTube counts them, no `<` or `>`, at least three
  chapters of 10 seconds or more, the first at 00:00 ([chapters](https://support.google.com/youtube/answer/9884579),
  [text limits](https://developers.google.com/youtube/v3/docs/videos)).
- The title, the start of the description and a tag name the subject; no number that the video does not say or show.
- No chapter starts in the middle of a sentence. Shorts have no chapters.
- Every sentence is translated with its numbers, and no subtitle is too long or too quick to read.

Someone who reads Mandarin should check the translation: the checks find omissions, not awkward wording. The subtitles of the
second language keep the time of each spoken sentence; inside a long sentence its parts share that time by length.

Tried on the El Niño video: 8 chapters, 10 source links, 4 clip credits, 50 English and 63 Chinese subtitles.
Its picture already has English captions: Chinese subtitles are kept to one line so that they should fit below them.
