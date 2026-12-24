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
- Tried live: NASA clips and photos; Internet Archive search. See "Open" for the rest.

## 2. Tap-to-approve sheets

`lib/approval_page.py` builds a phone page: clips play, quotes are marked, each card has Use it / Reject (or Pick this one).
Answers are saved in the page's private database, readable and writable by the owner only, and carry the hash of the file
shown. `apply_decisions` ignores an answer when the file has changed since.
