"""Everything YouTube Studio asks for besides the video and its thumbnail: title, description with chapters and sources, tags,
and English and Chinese subtitle files.

The agent writes the words, this module takes the times from the video, adds the sources and refuses what YouTube would
reject or what the video does not say. No AI service is called.

    spec = {"subject": "El Niño", "title": "...",
            "intro": "Two or three short paragraphs. The first 150 characters show in search and must name the subject.",
            "chapters": [{"cut": "c00", "title": "Three disasters, one cause"}, ...],   # the scene each chapter starts on
            "tags": ["El Niño", "El Nino 2026", ...], "hashtags": ["#ElNino", ...],
            "source_names": {"example.org": "Example Institute"},                       # optional; a fact's own `outlet` is used otherwise
            "sources": ["NOAA winter outlook: https://..."],                             # optional, shown but not in the fact sheet
            "credits": ["Globe: NASA Blue Marble"], "notes": ["The narration is an AI voice."],
            "photos_in_comment": True,                                                   # optional, when many photos make the description too long
            "translation": ["...", ...],                                                 # one entry per spoken sentence
            "clips": {"clip-senate": "..."}}                                             # translation of each spoken clip, by scene id
    write_package(props, spec, "projects/<id>/exports/youtube", asset_manifest, fact_sheet)

``shorts.sentences(props["captions"])`` numbers the sentences to translate. In Chinese, ``|`` marks where a new subtitle
begins. For a short, pass the kept sentences' translations and no chapters. For a video narrated in Chinese the translation
is the English one, and ``spans`` (from ``localized_version.speak``) says when each sentence is spoken.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from lib.evidence import _short_date, asset_type, is_online, outlet_from_url, source_label
from lib.spoken_clips import rights
from lib.localized_version import _LATIN_OK, _numbers_kept, _width
from lib.shorts import sentences
from lib.thumbnails import _known_numbers, _numbers, names_subject
from tools.subtitle.subtitle_gen import SubtitleGen

# YouTube's own limits (support.google.com/youtube/answer/9884579, developers.google.com/youtube/v3/docs/videos).
MAX_TITLE, MAX_DESCRIPTION, MAX_TAGS, MAX_TAG, MAX_COMMENT = 100, 5000, 500, 100, 10000
MIN_CHAPTERS, MIN_CHAPTER_SECONDS = 3, 10
# Ours: what a phone shows without cutting or hurrying.
SEARCH_PREVIEW, MAX_CHAPTER_TITLE, MAX_HASHTAGS = 150, 50, 5
LINE, MAX_CUE_SECONDS, MIN_CUE_SECONDS, LINGER = 42, 7.0, 1.0, 0.6
MAX_ZH_WIDTH = 20
READING_SPEED = {"en": 25, "zh": 11}  # characters a second
FILES = {"en": "subtitles.en.srt", "zh": "subtitles.zh-Hans.srt"}


# --------------------------------------------------------------------------- subtitles

# A subtitle that ends on one of these leaves the reader hanging.
_LOOSE = set("a an the of to in on at by for from and or but is are was were has have that this its their with as one up more less ".split())


def _halves(words: list[Any], text=str) -> int:
    """Where to break ``words`` in two: near the middle, after punctuation if there is some, never after "the" or "of"."""
    total, done, best = len(" ".join(map(text, words))), 0, (float("inf"), 1)
    for i, w in enumerate(words[:-1], 1):
        done += len(text(w)) + 1
        off = abs(done - total / 2) / total - (0.3 if text(w)[-1] in ",;:." else 0) + (0.3 if text(w).lower() in _LOOSE else 0)
        best = min(best, (off, i))
    return best[1]


def _split(words: list[Any], fits, text=str) -> list[list[Any]]:
    if len(words) < 2 or fits(words):
        return [words]
    i = _halves(words, text)
    return _split(words[:i], fits, text) + _split(words[i:], fits, text)


def _lines(text: str) -> str:
    """One line, or two of about the same length."""
    if len(text) <= LINE or len(text.split()) < 2:
        return text
    words = text.split()
    i = min(range(1, len(words)), key=lambda k: max(len(" ".join(words[:k])), len(" ".join(words[k:]))))
    return " ".join(words[:i]) + "\n" + " ".join(words[i:])


def _parts(sentence: str) -> list[str]:
    """The subtitles of one Chinese sentence, without the commas and full stops at their ends."""
    return [p for p in (p.strip().strip("，。；：、 ") for p in sentence.split("|")) if p]


def _spoken(captions: list[dict[str, Any]], language: str) -> list[dict[str, Any]]:
    """Cues for the language that is spoken, on the words' own times."""
    if language == "zh":
        pages: list[list[dict[str, Any]]] = [[]]
        for w in captions:
            pages[-1].append(w)
            if w.get("pageBreakAfter"):
                pages.append([])
        groups = [p for p in pages if p]
    else:
        text = lambda w: str(w["word"])
        fits = lambda ws: len(" ".join(map(text, ws))) <= 2 * LINE and ws[-1]["endMs"] - ws[0]["startMs"] <= MAX_CUE_SECONDS * 1000
        groups, at = [], 0
        for s in sentences(captions):
            size = len(s["text"].split(" "))
            groups += _split(captions[at: at + size], fits, text)
            at += size
    return [{"start": g[0]["startMs"] / 1000, "end": g[-1]["endMs"] / 1000, "text": ("" if language == "zh" else " ").join(str(w["word"]) for w in g)}
            for g in groups]


def _translated(texts: list[str], spans: list[tuple[float, float]], language: str) -> list[dict[str, Any]]:
    """Cues for the other language: each sentence keeps the time of the spoken one, its parts share it by length."""
    cues = []
    for text, (start, end) in zip(texts, spans):
        parts = _parts(text) if language == "zh" else [" ".join(p) for p in _split(text.split(), lambda ws: len(" ".join(ws)) <= 2 * LINE)]
        sizes = [_width(p) for p in parts]
        at = start
        for part, size in zip(parts, sizes):
            stop = at + (end - start) * size / sum(sizes)
            cues.append({"start": at, "end": stop, "text": part})
            at = stop
    return cues


def _clips(props: dict[str, Any]) -> list[dict[str, Any]]:
    """Each spoken clip with its words on the video's clock, the speaker's name first."""
    out = []
    for cut in props["cuts"]:
        if cut.get("type") == "spoken_clip":
            at = round((cut["in_seconds"] - float(cut.get("scene_offset_seconds") or 0)) * 1000)
            words = [{**w, "startMs": w["startMs"] + at, "endMs": w["endMs"] + at} for w in cut["clip"]["words"]]
            name = f"{cut['clip']['speaker']}{'：' if props.get('language') == 'zh' else ':'}"
            out.append({"id": cut["id"], "quote": cut["clip"]["quote"], "span": (words[0]["startMs"] / 1000, words[-1]["endMs"] / 1000),
                        "words": [{"word": name, "startMs": words[0]["startMs"], "endMs": words[0]["startMs"]}, *words]})
    return out


def _tidy(cues: list[dict[str, Any]], language: str, total: float) -> list[dict[str, Any]]:
    """Join a word that is gone in a blink to its neighbour, let each subtitle stay a little, never let two overlap."""
    out: list[dict[str, Any]] = []
    for cue in sorted(cues, key=lambda c: c["start"]):
        fits = out and len(out[-1]["text"]) + len(cue["text"]) < (MAX_ZH_WIDTH if language == "zh" else 2 * LINE) and out[-1].get("who") == cue.get("who")
        if fits and (out[-1]["end"] - out[-1]["start"] < 0.7 or cue["end"] - cue["start"] < 0.7):
            last = out[-1]
            out[-1] = {**last, "start": min(last["start"], cue["start"]), "end": max(last["end"], cue["end"]), "text": f"{last['text']} {cue['text']}"}
        else:
            out.append(dict(cue))
    for i, cue in enumerate(out):
        cue["start"] = max(cue["start"], out[i - 1]["end"] if i else 0.0)
        limit = out[i + 1]["start"] if i + 1 < len(out) else total
        cue["end"] = max(cue["start"], min(limit, max(cue["end"] + LINGER, cue["start"] + MIN_CUE_SECONDS)))
        cue["index"] = i + 1
        if language == "en":
            cue["text"] = _lines(cue["text"])
    return out


def subtitles(props: dict[str, Any], translation: list[str], spans: list[tuple[float, float]] | None = None,
              clips: dict[str, str] | None = None) -> dict[str, list[dict[str, Any]]]:
    """``{"en": cues, "zh": cues}``, each cue ``{"index", "start", "end", "text"}``. ``clips`` translates the spoken clips, by scene id."""
    spoken = "zh" if props.get("language") == "zh" else "en"
    other = "en" if spoken == "zh" else "zh"
    spans = spans or [(s["start"], s["end"]) for s in sentences(props["captions"])]
    total, said, meant = _length(props), _spoken(props["captions"], spoken), _translated(translation, spans, other)
    for clip in _clips(props):
        said += [{**c, "who": clip["id"]} for c in _spoken(clip["words"], spoken)]
        meant += [{**c, "who": clip["id"]} for c in _translated([(clips or {})[clip["id"]]], [clip["span"]], other)]
    return {spoken: _tidy(said, spoken, total), other: _tidy(meant, other, total)}


def _length(props: dict[str, Any]) -> float:
    return max(c["out_seconds"] for c in props["cuts"])


# --------------------------------------------------------------------------- description

def chapters(props: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The chosen chapters with the second at which their scene starts, as ``export_bundle`` takes them."""
    starts = {c["id"]: c["in_seconds"] for c in props["cuts"]}
    return [{"start_seconds": round(starts[c["cut"]]), "title": c["title"].strip()} for c in spec.get("chapters") or []]


def _clock(seconds: int) -> str:
    h, rest = divmod(seconds, 3600)
    return (f"{h}:" if h else "") + f"{rest // 60:02d}:{rest % 60:02d}"


def _shown(props: dict[str, Any], manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Online assets that are really in this video, by file name."""
    cuts = json.dumps(props["cuts"], ensure_ascii=False)
    files = lambda a: {Path(str(a[k])).name for k in ("path", "page_image_path") if a.get(k)}
    return [a for a in manifest.get("assets", []) if is_online(a) and any(json.dumps(f, ensure_ascii=False)[1:-1] in cuts for f in files(a))]


def sources(props: dict[str, Any], spec: dict[str, Any], manifest: dict[str, Any], facts: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(where the facts come from, whose pictures are shown), one line for each address."""
    names, said, media, clips = spec.get("source_names") or {}, {}, {}, set()
    for a in _shown(props, manifest):
        url = str(a.get("source_url") or "")
        if asset_type(a) in ("web_evidence", "spoken_quote"):
            said.setdefault(url, f"{source_label(a)}: {url}")
        else:
            title = str(a.get("title") or "Untitled")
            title = f"“{title if len(title) <= 80 else title[:79].rstrip() + '…'}”"
            if asset_type(a) == "spoken_clip":
                title = f"{a.get('speaker')}, {_short_date(a.get('said_on'))}"
                clips.add(url)
            media.setdefault(url, f"{title}, {a.get('attribution') or outlet_from_url(url)} ({a.get('license') or 'licence not recorded'}): {url}")
    for f in facts.get("facts", []):
        ref = f.get("source_ref")
        url = f.get("source_url") or (ref.get("url") if isinstance(ref, dict) else "") or ""
        if url and url not in clips:  # a recording that is both source and footage is listed once, with its clip
            host = outlet_from_url(url)
            named = source_label({"asset_type": "web_evidence", "outlet": names.get(host) or f.get("outlet") or host, "published_at": f.get("published_at")})
            said.setdefault(url, f"{named}: {url}")
    return [*said.values(), *(spec.get("sources") or [])], [*media.values(), *(spec.get("credits") or [])]


def first_comment(props: dict[str, Any], manifest: dict[str, Any]) -> str:
    """The makers of the photos, for the owner to post and pin under the video when ``photos_in_comment`` is set."""
    return "\n".join(["Photos in this video", *_photo_lines(props, manifest)]) + "\n"


def _photo_lines(props: dict[str, Any], manifest: dict[str, Any]) -> list[str]:
    return sources(props, {}, {"assets": [a for a in manifest.get("assets", []) if asset_type(a) == "sourced_image"]}, {})[1]


def description(props: dict[str, Any], spec: dict[str, Any], manifest: dict[str, Any] | None = None, facts: dict[str, Any] | None = None) -> str:
    said, media = sources(props, spec, manifest or {}, facts or {})
    if spec.get("photos_in_comment"):  # built without the photos: a photo and a clip can come from the same page
        rest = [a for a in (manifest or {}).get("assets", []) if asset_type(a) != "sourced_image"]
        media = [*sources(props, spec, {"assets": rest}, {})[1], "Photos: who took them, their licences and links are in the first comment."]
    if any(asset_type(a) == "spoken_clip" and rights(a) == "fair_use" for a in _shown(props, manifest or {})):
        media.append("Fair-use excerpts are short pieces shown for comment and education; they belong to their owners.")
    parts = [spec["intro"].strip()]
    for heading, lines in (("Chapters", [f"{_clock(c['start_seconds'])} {c['title']}" for c in chapters(props, spec)]), ("Sources", said),
                           ("Footage and pictures", media)):
        if lines:
            parts.append("\n".join([heading, *lines]))
    parts += ["\n".join(spec.get("notes") or []), " ".join(spec.get("hashtags") or [])]
    return "\n\n".join(p for p in parts if p) + "\n"


def tags_length(tags: list[str]) -> int:
    """As YouTube counts: a separator between tags, and two quotation marks around a tag with a space."""
    return sum(len(t) + 2 * (" " in t) for t in tags) + max(0, len(tags) - 1)


# --------------------------------------------------------------------------- checks

def _chapter_problems(props: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    wanted, ids = spec.get("chapters") or [], {c["id"] for c in props["cuts"]}
    canvas, total = props.get("canvas") or {}, _length(props)
    if canvas.get("height", 0) > canvas.get("width", 1) or total < MIN_CHAPTERS * MIN_CHAPTER_SECONDS:
        return ["chapters: leave them out, YouTube shows none on a short"] if wanted else []
    if unknown := [c["cut"] for c in wanted if c["cut"] not in ids]:
        return [f"chapters: no scene {', '.join(unknown)}"]
    marks, problems = chapters(props, spec), []
    if len(marks) < MIN_CHAPTERS:
        return [f"chapters: YouTube needs at least {MIN_CHAPTERS}"]
    if marks[0]["start_seconds"] != 0:
        problems.append("chapters: the first must start at 00:00")
    ends = [c["start_seconds"] for c in marks[1:]] + [total]
    problems += [f"chapter {c['title']!r}: {end - c['start_seconds']:.0f} s, YouTube needs {MIN_CHAPTER_SECONDS} s in rising order"
                 for c, end in zip(marks, ends) if end - c["start_seconds"] < MIN_CHAPTER_SECONDS]
    problems += [f"chapter {c['title']!r}: 1 to {MAX_CHAPTER_TITLE} characters" for c in marks if not 1 <= len(c["title"]) <= MAX_CHAPTER_TITLE]
    if len({c["title"].casefold() for c in marks}) < len(marks):
        problems.append("chapters: two have the same title")
    if props.get("language") != "zh":  # Chinese captions carry no full stops to find the sentences by
        for c in marks:
            if cut := next((s for s in sentences(props["captions"]) if s["start"] + 0.7 < c["start_seconds"] < s["end"] - 0.7), None):
                problems.append(f"chapter {c['title']!r}: starts in the middle of {cut['text']!r}")
    return problems


def _subtitle_problems(props: dict[str, Any], translation: list[str], spans: list[tuple[float, float]] | None, clips: dict[str, str]) -> list[str]:
    zh_spoken, problems = props.get("language") == "zh", []
    if zh_spoken and not spans:
        return ["subtitles: a Chinese narration needs `spans`, the times of its sentences"]
    lines = sentences(props["captions"])
    count = len(spans) if spans else len(lines)
    if len(translation) != count or not all(t.strip() for t in translation):
        return [f"subtitles: {sum(bool(t.strip()) for t in translation)} translated sentences for {count} spoken"]
    people = _clips(props)
    if missing := [c["id"] for c in people if not str(clips.get(c["id"]) or "").strip()]:
        return [f"subtitles: no translation of the spoken clip {', '.join(missing)} (clips)"]
    if zh_spoken:
        everything = "".join(str(w["word"]) for w in props["captions"])
        problems += [f"subtitles: {', '.join(lost)} in {t!r} is not in the narration" for t in translation if (lost := _numbers_kept(t, everything))]
    else:
        pairs = [(f"sentence {n}", line["text"], zh) for n, (line, zh) in enumerate(zip(lines, translation))]
        for where, original, zh in pairs + [(c["id"], c["quote"], clips[c["id"]]) for c in people]:
            if lost := _numbers_kept(original, re.sub("多(?=[万亿])", "", zh)):  # 200多万 is "more than two million"
                problems.append(f"subtitle {where}: {', '.join(lost)} missing from {zh!r}")
            if left := re.findall(r"[A-Za-z]{2,}", _LATIN_OK.sub(" ", zh)):
                problems.append(f"subtitle {where}: still has {', '.join(left)}")
            problems += [f"subtitle {where}: too long, add a '|': {p!r}" for p in _parts(zh) if _width(p) > MAX_ZH_WIDTH]
    if problems:
        return problems
    for language, cues in subtitles(props, translation, spans, clips).items():
        for c in cues:
            size, seconds = _width(c["text"]) if language == "zh" else len(c["text"]), c["end"] - c["start"]
            if seconds <= 0 or size / seconds > READING_SPEED[language]:
                problems.append(f"{language} subtitle {c['index']}: too much to read in {seconds:.1f} s: {c['text']!r}")
    return problems


def problems_in(props: dict[str, Any], spec: dict[str, Any], manifest: dict[str, Any] | None = None, facts: dict[str, Any] | None = None,
                spans: list[tuple[float, float]] | None = None) -> list[str]:
    """Plain sentences; ``[]`` means YouTube will take the package and it says nothing the video does not."""
    subject, title, intro = str(spec.get("subject") or ""), str(spec.get("title") or ""), str(spec.get("intro") or "").strip()
    tags, hashtags = spec.get("tags") or [], spec.get("hashtags") or []
    problems = [] if subject else ["subject: say what the video is about"]
    if not 1 <= len(title) <= MAX_TITLE:
        problems.append(f"title: 1 to {MAX_TITLE} characters, this has {len(title)}")
    if subject:
        problems += [f"{where}: must name the subject {subject!r}" for where, text in (("title", title), (f"first {SEARCH_PREVIEW} characters of the intro", intro[:SEARCH_PREVIEW]))
                     if not names_subject(text, subject)]
        if not any(names_subject(t, subject) for t in tags):
            problems.append(f"tags: none names the subject {subject!r}")
    found = _chapter_problems(props, spec)
    problems += found
    if not found:
        text = description(props, spec, manifest, facts)
        if len(text) > MAX_DESCRIPTION:
            many = " (photos_in_comment moves the photo credits to the first comment)" if len(_photo_lines(props, manifest or {})) > 12 and not spec.get("photos_in_comment") else ""
            problems.append(f"description: {len(text)} characters, YouTube takes {MAX_DESCRIPTION}{many}")
        if spec.get("photos_in_comment") and (n := len(first_comment(props, manifest or {}))) > MAX_COMMENT:
            problems.append(f"first comment: {n} characters, YouTube takes {MAX_COMMENT}")
        problems += [f"{where}: YouTube refuses < and >" for where, t in (("title", title), ("description", text)) if re.search("[<>]", t)]
        known = _known_numbers(props)
        for where, t in (("title", title), ("intro", intro), *((f"chapter {c['title']!r}", c["title"]) for c in spec.get("chapters") or [])):
            if extra := [f"{n:g}" for n in _numbers(t) if not any(abs(n - k) < 1e-6 * max(1, abs(n)) for k in known)]:
                problems.append(f"{where}: {', '.join(extra)} is not in the video")
    if tags_length(tags) > MAX_TAGS:
        problems.append(f"tags: {tags_length(tags)} characters as YouTube counts them, it takes {MAX_TAGS}")
    if len({t.casefold() for t in tags}) < len(tags):
        problems.append("tags: two are the same")
    problems += [f"tag {t!r}: 2 to {MAX_TAG} characters, without commas or < >" for t in tags if not 2 <= len(t) <= MAX_TAG or re.search("[,<>]", t)]
    if len(hashtags) > MAX_HASHTAGS or any(not re.fullmatch(r"#\w+", h) for h in hashtags):
        problems.append(f"hashtags: at most {MAX_HASHTAGS}, each # and one word")
    return problems + _subtitle_problems(props, spec.get("translation") or [], spans, spec.get("clips") or {})


def write_package(props: dict[str, Any], spec: dict[str, Any], out_dir: Path | str, manifest: dict[str, Any] | None = None,
                  facts: dict[str, Any] | None = None, spans: list[tuple[float, float]] | None = None) -> dict[str, Path]:
    """Five files (six with ``photos_in_comment``), each to paste or upload as it is. Nothing is written while a problem is left."""
    if problems := problems_in(props, spec, manifest, facts, spans):
        raise ValueError("; ".join(problems))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    texts = {"title.txt": spec["title"] + "\n", "description.txt": description(props, spec, manifest, facts), "tags.txt": ", ".join(spec["tags"]) + "\n"}
    if spec.get("photos_in_comment"):
        texts["first-comment.txt"] = first_comment(props, manifest or {})
    for language, cues in subtitles(props, spec["translation"], spans, spec.get("clips")).items():
        texts[FILES[language]] = SubtitleGen()._render_srt(cues)
    for name, text in texts.items():
        (out / name).write_text(text, encoding="utf-8")
    return {name: out / name for name in texts}
