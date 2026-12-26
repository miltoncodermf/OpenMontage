"""A second-language version of a finished video: every word on screen, the captions and the narration.

Full length unless the owner asks for less: start from the props of the main video, not from the short.

1. ``strings_to_translate`` lists each distinct text the viewer can read and ``shorts.sentences`` the narration.
2. The agent translates them (no extra AI service). ``|`` in a narration sentence marks where a caption page ends.
3. ``translation_problems`` finds what was missed, numbers that changed and captions that are too long.
4. ``speak`` records the narration in a few directed takes and joins them. The voice sets the pace.
5. ``localize`` returns the new props, with the scenes stretched to follow the voice. ``lib/shorts.vertical`` gives the phone layout.

People speaking in a spoken clip keep their own voice and get translated captions. Leave silence for them with ``pauses``.
"""

from __future__ import annotations

import copy
import difflib
import hashlib
import re
from pathlib import Path
from typing import Any, Callable, Iterator

from lib.content_checks import find_numbers
from lib.pronunciation import spoken
from lib.shorts import sentences

MAX_PAGE_WIDTH = 12.5  # caption page width in Chinese characters at the vertical size; digits and Latin count about half
LEAD_IN = 0.15
MIN_PACE, MAX_PACE = 1.6, 5.2  # syllables a second, pauses inside the sentence included
# Values under these keys are never words for the viewer.
_NOT_WORDS = {"by", "id", "type", "source_path", "image", "src", "path", "url", "template", "kind", "tone", "status", "target", "within", "animation",
              "language", "lang", "icon", "backgroundImage", "backgroundVideo", "presenterVideo", "color", "accentColor", "backgroundColor", "sky",
              "word", "record"}
_LATIN_OK = re.compile(r"https?://\S+|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+|(?<![A-Za-z])(?:NASA|NOAA|IFFO|WMO|JPL|GSFC|CC BY(?:-SA)?|CC0|CC|AI|GDP|CO2|USB|API)(?![A-Za-z])", re.I)


def _texts(props: dict[str, Any]) -> Iterator[tuple[Any, Any, str]]:
    """(container, key, text) for every readable text in the scenes and overlays."""
    def walk(node: Any, parent: str) -> Iterator[tuple[Any, Any, str]]:
        for key, value in list(node.items() if isinstance(node, dict) else enumerate(node)):
            if isinstance(value, (dict, list)):
                yield from walk(value, key if isinstance(key, str) else parent)
            elif isinstance(value, str) and re.search(r"[^\W\d_]", value) and key not in _NOT_WORDS:
                if parent == "countries" and key == "name" or re.fullmatch(r"#[0-9a-fA-F]{3,8}", value) or re.search(r"\.(png|jpe?g|mp4|webm|mov|wav|mp3)$", value):
                    continue
                yield node, key, value

    for cut in props["cuts"]:
        for key, value in cut.items():
            if isinstance(value, (dict, list)):
                yield from walk(value, key)
            elif key in ("text", "title", "subtitle", "stat", "sourceLabel", "leftLabel", "rightLabel", "leftValue", "rightValue", "heroSubtitle",
                         "progressLabel", "centerLabel", "xLabel", "yLabel", "presenterLabel", "terminalTitle") and isinstance(value, str) and value:
                yield cut, key, value
    for overlay in props.get("overlays") or []:
        for key in ("text", "subtitle", "label"):
            if overlay.get(key):
                yield overlay, key, overlay[key]


def strings_to_translate(props: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(text for _, _, text in _texts(props)))


def _width(text: str) -> float:
    return sum(1 if ord(c) > 0x2E7F else 0.55 for c in text)


_SCALE = {"万": 1e4, "亿": 1e8, "千": 1e3, "百": 100, "": 1}
_CN = {c: i for i, c in enumerate("零一二三四五六七八九十")} | {"两": 2, "半": 0.5}


def chinese_numbers(text: str) -> set[float]:
    found = {float(d.replace(",", "")) * _SCALE[s] * (_SCALE[t] if s else 1) for d, s, t in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*多?(百|千|万|亿|)(万|亿|)", text)}
    for low, high in re.findall(r"([二三四五六七八九十])分之([一二两三四五六七八九])", text):
        found |= {_CN[high] / _CN[low], 100 * _CN[high] / _CN[low]}
    found |= {_CN[n] * _SCALE[a] * _SCALE[b] for n, a, b in re.findall(r"([一二两三四五六七八九])(百|千|万|亿)(万|亿|)", text)}
    found |= {_CN[n] for n in re.findall(r"[十半]", text) if n in _CN}
    return found


def numbers_in_words(text: str) -> str:
    """The narration as it is said: a voice may read 1950年 as a quantity. Years digit by digit, the rest as numbers below 10,000."""
    digits = "零一二三四五六七八九"

    def number(n: int) -> str:
        out, gap = "", False
        for unit, name in ((1000, "千"), (100, "百"), (10, "十"), (1, "")):
            d = n // unit % 10
            if d:
                out += ("零" if gap and out else "") + (digits[d] if name in ("", "十") or d != 2 else "两") + name
            gap = not d
        return re.sub("^一十", "十", out) or "零"

    def say(m: re.Match[str]) -> str:
        whole, _, part = m[0].replace(",", "").partition(".")
        if len(whole) > 4:
            raise ValueError(f"write {m[0]} with 万 or 亿")
        return number(int(whole)) + ("点" + "".join(digits[int(c)] for c in part) if part else "")

    text = re.sub(r"(?<!\d)(?:1[5-9]|20)\d\d(?=年)", lambda m: "".join(digits[int(c)] for c in m[0]), text)
    return re.sub(r"\d[\d,]*(?:\.\d+)?", say, text)


def _numbers_kept(original: str, translated: str) -> list[str]:
    have = chinese_numbers(translated)
    missing = []
    for n in find_numbers(original):
        options = {n["value"], n["value"] * 100} if n["percent"] is None else {n["value"]}
        if not any(abs(o - h) < 1e-6 * max(1, abs(o)) for o in options for h in have):
            missing.append(n["said"])
    return missing


def translation_problems(props: dict[str, Any], strings: dict[str, str], narration: list[str]) -> list[str]:
    """Everything that would leave the Chinese version wrong or partly in English."""
    problems = []
    quotes = {str((c.get("evidence") or {}).get("quote")): str((c.get("evidence") or {}).get("label")) for c in props["cuts"] if c.get("evidence")}
    for text in strings_to_translate(props):
        zh = strings.get(text, "")
        if not zh.strip():
            problems.append(f"not translated: {text!r}")
            continue
        if left := re.findall(r"[A-Za-z]{2,}", _LATIN_OK.sub(" ", zh)):
            problems.append(f"still has {', '.join(left)}: {zh!r}")
        if lost := _numbers_kept(text, zh):
            problems.append(f"{', '.join(lost)} missing from {zh!r} ({text!r})")
        if text in quotes and "译" not in strings.get(quotes[text], ""):
            problems.append(f"the source label of a translated quote must say it is a translation (译): {quotes[text]!r}")
    clips = [strings.get(c["clip"]["quote"], "") for c in props["cuts"] if c.get("type") == "spoken_clip"]
    problems += [f"clip caption too long, add a '|': {page!r}" for zh in clips for page in _pages(zh) if _width(page) > MAX_PAGE_WIDTH]
    lines = sentences(props.get("captions") or [])
    if len(lines) != len(narration):
        problems.append(f"{len(narration)} narration sentences for {len(lines)} in the original")
    for line, zh in zip(lines, narration):
        if lost := _numbers_kept(line["text"], zh):
            problems.append(f"sentence {line['n']}: {', '.join(lost)} missing from {zh!r}")
        if left := re.findall(r"[A-Za-z]{2,}", _LATIN_OK.sub(" ", zh)):
            problems.append(f"sentence {line['n']} still has {', '.join(left)}")
        problems += [f"sentence {line['n']}: caption too long, add a '|': {page!r}" for page in _pages(zh) if _width(page) > MAX_PAGE_WIDTH]
    return problems


def _pages(sentence: str) -> list[str]:
    pages = [p.strip().strip("，。！？；：、,.!?;: ") for p in sentence.split("|")]
    return [p for p in pages if p]


def _tokens(sentence: str) -> list[list[str]]:
    return [re.findall(r"[\d.,%+°A-Za-z/-]+|\S| ", p) for p in _pages(sentence)]


def _caption_words(sentence: str, start: float, end: float, heard: list[tuple[str, float, float]] | None = None) -> list[dict[str, Any]]:
    """Captions of one sentence. ``heard`` is what a speech recogniser made of the recording, as (text, start, end) from the
    start of the sentence: words it got right are placed exactly, the others between them. Without it, time is shared by length."""
    pages = _tokens(sentence)
    pause = 1.2  # a comma or full stop between pages takes about as long as this many syllables
    weights = [[max(1.0, _width(w) * 1.4) if len(w) > 1 else 0.0 if w == " " else 1.0 for w in p] for p in pages]
    unit = (end - start) / (sum(map(sum, weights)) + pause * (len(pages) - 1))
    marks, at = [], 0.0
    for share in weights:
        for w in share:
            marks.append([at, at + w * unit])
            at += w * unit
        at += pause * unit
    words = [w for p in pages for w in p]
    if heard:
        marks = _place(words, marks, heard, end - start)
    out, i = [], 0
    for page in pages:
        for word in page:
            out.append({"word": word, "startMs": round((start + marks[i][0]) * 1000), "endMs": round((start + marks[i][1]) * 1000)})
            i += 1
        out[-1]["pageBreakAfter"] = True
    return out


def _characters(heard: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    out = []
    for text, a, b in heard:
        text = re.sub(r"[^\w%]", "", text)
        out += [(c, a + (b - a) * k / len(text), a + (b - a) * (k + 1) / len(text)) for k, c in enumerate(text)]
    return out


def _place(words: list[str], guess: list[list[float]], heard: list[tuple[str, float, float]], length: float) -> list[list[float]]:
    chars = _characters(heard)
    owner = [(c, i) for i, w in enumerate(words) for c in w if re.match(r"[\w%]", c)]
    exact: dict[int, list[float]] = {}
    for m in difflib.SequenceMatcher(None, [c for c, _ in owner], [c for c, _, _ in chars], autojunk=False).get_matching_blocks():
        for k in range(m.size):
            i, (_, a, b) = owner[m.a + k][1], chars[m.b + k]
            exact[i] = [min(exact.get(i, [a])[0], a), max(exact.get(i, [0, b])[1], b)]
    if not exact:
        return guess
    # A word that was not recognised keeps its share of the gap between its recognised neighbours.
    known = sorted(exact)
    before = [(guess[i][0], exact[i][0]) for i in known]
    ends = [(guess[i][1], exact[i][1]) for i in known]
    points = sorted({(0.0, 0.0), *before, *ends, (max(length, guess[-1][1]), length)})
    placed = [exact.get(i) or [_warp(points, guess[i][0]), _warp(points, guess[i][1])] for i in range(len(words))]
    for left, right in zip(placed, placed[1:]):  # never backwards, never overlapping
        right[0] = max(right[0], left[0])
        left[1] = min(max(left[1], left[0]), right[0])
        right[1] = max(right[1], right[0])
    return placed


def _warp(points: list[tuple[float, float]], x: float) -> float:
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (max(x, x0) - x0) / (x1 - x0) if x1 > x0 else y1
    return points[-1][1]


def speak(narration: list[str], say: Callable[[int, str, Path], Any], out: Path | str, *, voice: str = "", together: list[int] | None = None,
          pauses: list[float] | None = None, breath: float = 0.0, hear: Callable[[Path], list[tuple[str, float, float]]] | None = None) -> dict[str, Any]:
    """Make the narration track at the voice's own pace; ``localize`` then lets the scenes follow it.

    ``together`` is how many sentences go in each recording, for example ``[5, 7]``. Longer recordings sound like one person
    telling a story; sentences recorded one by one jump in pitch and mood. ``say(k, text, wav_path)`` makes recording ``k``
    with its own direction (feeling, pace, where to pause). ``voice`` names the voice and the directions, so a recording that
    did not change is not made again. ``pauses`` are the seconds of silence after each recording.
    ``breath`` is extra silence between the sentences inside a recording: voices hurry from one to the next, narrators do not.
    ``hear(wav_path)`` is a speech recogniser with word times: it finds the sentences in a recording, places the captions and
    catches a wrong reading. It is needed when a recording holds more than one sentence.
    Returns ``{"spans", "heard", "seconds", "problems"}``; the file is written only when nothing is wrong.
    """
    import numpy as np
    import soundfile as sf

    out, together = Path(out), together or [1] * len(narration)
    if sum(together) != len(narration):
        raise ValueError(f"together: {sum(together)} sentences, the narration has {len(narration)}")
    pauses = pauses or [0.6] * len(together)
    if len(pauses) != len(together):
        raise ValueError("pauses: one for each recording")
    if max(together) > 1 and hear is None:
        raise ValueError("hear: needed to find the sentences inside a recording")
    work = out.parent / f"{out.stem}-recordings"
    work.mkdir(parents=True, exist_ok=True)
    spans, heard, problems, pieces, at, rate, n = [], [], [], [], LEAD_IN, 0, 0
    for k, count in enumerate(together):
        lines = narration[n: n + count]
        n += count
        text = "".join(line.replace("|", "") for line in lines)
        said, _ = spoken(text, "chinese")  # the voice tool does the same; here it makes a changed pronunciation a new recording
        wav = work / f"{hashlib.sha256(f'{voice}|{k}|{said}'.encode()).hexdigest()[:16]}.wav"
        if not wav.is_file():
            say(k, text, wav)
        audio, rate = sf.read(str(wav), dtype="float32")
        audio = audio if audio.ndim == 1 else audio.mean(axis=1)
        loud = np.flatnonzero(np.abs(audio) > 0.01)
        if not len(loud):
            problems.append(f"recording {k}: silent")
            continue
        first = max(0, loud[0] - rate // 50)
        audio = audio[first: loud[-1] + rate // 12]
        length = len(audio) / rate
        syllables = len(re.findall(r"[\u4e00-\u9fff]|\d+", text))
        if not MIN_PACE <= syllables / length <= MAX_PACE:
            problems.append(f"recording {k}: {syllables / length:.1f} syllables a second, natural narration has {MIN_PACE:g} to {MAX_PACE:g}; record it again")
        words = [(w, max(0.0, a - first / rate), min(length, b - first / rate)) for w, a, b in hear(wav)] if hear else None
        if words is not None:
            said = "".join(re.findall(r"\w", "".join(w for w, _, _ in words)))
            if difflib.SequenceMatcher(None, "".join(re.findall(r"\w", text)), said, autojunk=False).ratio() < 0.7:
                problems.append(f"recording {k}: heard {said!r} for {text!r}")
        times = _sentence_times(lines, words, length)
        if breath and len(times) > 1:
            audio, words, times = _breathe(audio, rate, words, times, breath)
            length = len(audio) / rate
        for a, b in times:
            spans.append((round(at + a, 3), round(at + b, 3)))
            heard.append(None if words is None else [(w, x - a, y - a) for w, x, y in words if y > a - 0.05 and x < b + 0.05])
        pieces.append((at, audio))
        at += length + pauses[k]
    if not problems:
        track = np.zeros(int(at * rate) + 1, dtype="float32")
        for start, audio in pieces:
            a = int(start * rate)
            track[a: a + len(audio)] += audio[: len(track) - a]
        sf.write(str(out), track, rate)
    return {"spans": spans, "heard": heard, "seconds": round(at, 3), "problems": problems}


def _breathe(audio, rate: int, words: list, times: list, breath: float):
    """Open every gap between two sentences by ``breath`` seconds, at its quietest point."""
    import numpy as np

    cuts, step = [], max(1, rate // 100)
    for (_, end), (start, _) in zip(times, times[1:]):
        a, b = int(max(0, end - 0.15) * rate), int((start + 0.15) * rate)
        level = [float(np.square(audio[i: i + 4 * step]).mean()) for i in range(a, max(a + 1, b - 4 * step), step)]
        cuts.append((a + int(np.argmin(level)) * step + 2 * step) / rate)
    later = lambda t: t + breath * sum(t >= c for c in cuts)
    parts, done = [], 0
    for c in cuts:
        parts += [audio[done: int(c * rate)], np.zeros(int(breath * rate), dtype="float32")]
        done = int(c * rate)
    moved = []
    for word, a, b in words:
        shift = later((a + b) / 2) - (a + b) / 2
        moved.append((word, a + shift, b + shift))
    shifts = [breath * k for k in range(len(times))]
    return np.concatenate(parts + [audio[done:]]), moved, [(a + s, b + s) for (a, b), s in zip(times, shifts)]


def _sentence_times(lines: list[str], words: list[tuple[str, float, float]] | None, length: float) -> list[tuple[float, float]]:
    if len(lines) == 1:
        return [(0.0, length)]
    placed = _caption_words("|".join(lines), 0.0, length, words)
    out, i = [], 0
    for line in lines:
        size = sum(map(len, _tokens(line)))
        out.append((placed[i]["startMs"] / 1000, placed[i + size - 1]["endMs"] / 1000))
        i += size
    return out


def follow_voice(props: dict[str, Any], spans: list[tuple[float, float]], seconds: float) -> dict[str, Any]:
    """Stretch or tighten the scenes so that each sentence keeps the pictures it had. ``scene_clock`` tells a scene which of its
    own moments to show, so labels and movements still come on their words."""
    out, lines = copy.deepcopy(props), sentences(props["captions"])
    total = max(c["out_seconds"] for c in props["cuts"])
    points = [(0.0, 0.0)]
    for line, span in list(zip(lines, spans))[1:]:  # a recogniser can give a very short sentence a start after the next one's
        if line["start"] > points[-1][0] + 0.05:
            points.append((line["start"], span[0]))
    for cut in props["cuts"]:
        if cut.get("type") == "spoken_clip":  # a person's own voice: the scene keeps its length, in the silence left for it
            n = sum(line["end"] <= cut["in_seconds"] + 0.05 for line in lines) - 1
            start = cut["in_seconds"] + (spans[n][1] - lines[n]["end"] if n >= 0 else 0)
            stop = start + cut["out_seconds"] - cut["in_seconds"]
            if n + 1 < len(spans) and stop > spans[n + 1][0] + 0.05:
                raise ValueError(f"{cut['id']}: leave {stop - spans[n][1] if n >= 0 else stop:.1f} s of silence after sentence {n} for this clip (pauses)")
            points += [(cut["in_seconds"], start), (cut["out_seconds"], stop)]
    points = [*sorted(points), (total, max(seconds, max(p[1] for p in points)))]
    for cut, old in zip(out["cuts"], props["cuts"]):
        a, b, skipped = old["in_seconds"], old["out_seconds"], float(old.get("scene_offset_seconds") or 0)
        cut["in_seconds"], cut["out_seconds"] = round(_warp(points, a), 3), round(_warp(points, b), 3)
        inside = [a, *(x for x, _ in points if a + 0.05 < x < b - 0.05), b]
        cut["scene_clock"] = [[round(_warp(points, x) - cut["in_seconds"], 3), round(x - a + skipped, 3)] for x in inside]
        cut.pop("scene_offset_seconds", None)
    for overlay in out.get("overlays") or []:
        overlay["in_seconds"], overlay["out_seconds"] = (round(_warp(points, overlay[k]), 3) for k in ("in_seconds", "out_seconds"))
    return out


def localize(props: dict[str, Any], strings: dict[str, str], narration: list[str], voice: dict[str, Any], narration_src: str) -> dict[str, Any]:
    """``voice`` is what ``speak`` returned. Music has to be cut again: the piece now lasts ``voice["seconds"]``."""
    if problems := translation_problems(props, strings, narration) + voice["problems"]:
        raise ValueError("; ".join(problems[:8]))
    out = follow_voice(props, voice["spans"], voice["seconds"])
    for container, key, text in list(_texts(out)):
        container[key] = strings[text]
    for clip in (c["clip"] for c in out["cuts"] if c.get("type") == "spoken_clip"):
        clip["words"] = _caption_words(clip["quote"], clip["words"][0]["startMs"] / 1000, clip["words"][-1]["endMs"] / 1000)
        clip["quote"] = clip["quote"].replace("|", "")
    out["language"] = "zh"
    out["captions"] = [w for s, (a, b), h in zip(narration, voice["spans"], voice["heard"]) for w in _caption_words(s, a, b, h)]
    out["captionStyle"] = {**(out.get("captionStyle") or {}), "wordsPerPage": 14}  # the "|" marks decide the pages
    out["audio"] = {**(out.get("audio") or {}), "narration": {**((out.get("audio") or {}).get("narration") or {}), "src": narration_src}}
    return out


# --------------------------------------------------------------------------- the RedNote post

def rednote_post_problems(post: dict[str, Any]) -> list[str]:
    """``{"subject", "title", "body", "tags", "ai_label"}``; the title names the subject. RedNote cuts titles at 20 characters and holds back AI-made posts that are not marked."""
    problems = []
    title, body, tags = str(post.get("title") or ""), str(post.get("body") or ""), post.get("tags") or []
    if not title or _width(title) > 20:
        problems.append(f"title: 1 to 20 characters, this has {_width(title):.0f}")
    subject = str(post.get("subject") or "")
    if not subject or subject not in title:
        problems.append(f"title: must name the subject {subject!r}")
    if not body or len(body) > 1000:
        problems.append(f"body: 1 to 1000 characters, this has {len(body)}")
    if not 3 <= len(tags) <= 10:
        problems.append("tags: 3 to 10")
    if post.get("ai_label") is not True:
        problems.append("ai_label: set it to true and switch on RedNote's AI-content label when posting; the voice is synthetic")
    for name, text in (("title", title), ("body", body), *(("tag", t) for t in tags)):
        if left := re.findall(r"[A-Za-z]{2,}", _LATIN_OK.sub(" ", text)):
            problems.append(f"{name} still has {', '.join(left)}")
    return problems
