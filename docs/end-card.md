# Source end card

`lib/end_card.py` makes the closing screen that lists every source and every clip or picture credit.

- It starts from the finished scenes, not from the asset list: rejected or unused clips are left out, two shots of one film are one
  credit, and a clip without a record stops the card.
- Sources come from three places: captured pages, the source lines printed on graphics, and the fact sheet. The fact sheet matters:
  a fact that is only spoken never appears in a source line. The same publisher is one row with all its dates.
- A website's publisher has to be named (`outlet` on the fact, or `outlets`); the address alone is refused.
- Clips show a small picture of the shot used, the maker and the licence.
- Wide videos get two columns, upright ones one list that stays above the phone app's buttons. Long lists continue on a second screen.
- Chinese: titles, outlets and dates are translated through the usual checks. The maker's name stays as the licence states it.
- `end_card_problems` finds a source or clip that was added after the card was made. The list with links belongs in the description (`lib/youtube_package.py`).

The card is silent. Music that was cut to the length of the video has to be made 4 to 8 seconds longer.

## Adding it to a video that is already rendered

Render only the card and join it, without rendering or encoding the video again:

1. Encode the card with the settings of the finished file (pixel format, colour range, CRF, time base) until `ffprobe -show_data_hash md5
   -show_entries stream=extradata_hash` gives the same value for both. Then ffmpeg's `concat` with `-c:v copy` joins them safely.
2. Make the sound again with `sound_design.mix` over the longer video, with the same effects. The music rises by itself under the card.
