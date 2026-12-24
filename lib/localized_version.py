"""A second-language version of a finished video: every word on screen, the captions and the narration.

1. ``strings_to_translate`` lists each distinct text the viewer can read and ``shorts.sentences`` the narration.
2. The agent translates them (no extra AI service). ``|`` in a narration sentence marks where a caption page ends.
3. ``translation_problems`` finds what was missed, numbers that changed and captions that are too long.
4. ``speak`` makes one sound file per sentence and fits it in the time of the original, so scenes and cues stay in step.
5. ``localize`` returns the new props. ``lib/shorts.vertical`` gives them the phone layout.
"""

from __future__ import annotations

import copy
import hashlib
import re
from pathlib import Path
from typing import Any, Callable, Iterator

from lib.content_checks import find_numbers
from lib.shorts import sentences

MAX_PAGE_WIDTH = 12.5  # caption page width in Chinese characters at the vertical size; digits and Latin count about half
GAP, MAX_SPEED, MIN_FILL = 0.12, 1.25, 0.55
# Values under these keys are never words for the viewer.
_NOT_WORDS = {"id", "type", "source_path", "image", "src", "path", "url", "template", "kind", "tone", "status", "target", "within", "animation",
              "language", "lang", "icon", "backgroundImage", "backgroundVideo", "presenterVideo", "color", "accentColor", "backgroundColor", "sky"}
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
    found = {float(d.replace(",", "")) * _SCALE[s] * (_SCALE[t] if s else 1) for d, s, t in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(百|千|万|亿|)(万|亿|)", text)}
    for low, high in re.findall(r"([二三四五六七八九十])分之([一二两三四五六七八九])", text):
        found |= {_CN[high] / _CN[low], 100 * _CN[high] / _CN[low]}
    found |= {_CN[n] * _SCALE[a] * _SCALE[b] for n, a, b in re.findall(r"([一二两三四五六七八九])(百|千|万|亿)(万|亿|)", text)}
    found |= {_CN[n] for n in re.findall(r"[十半]", text) if n in _CN}
    return found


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


def _caption_words(sentence: str, start: float, end: float) -> list[dict[str, Any]]:
    """Captions share the sentence's time by length: Mandarin syllables are close to equally long."""
    pages = [re.findall(r"[\d.,%+°A-Za-z/-]+|\S| ", p) for p in _pages(sentence)]
    pause = 1.2  # a comma or full stop between pages takes about as long as this many syllables
    weights = [[max(1.0, _width(w) * 1.4) if len(w) > 1 else 0.0 if w == " " else 1.0 for w in p] for p in pages]
    unit = (end - start) / (sum(map(sum, weights)) + pause * (len(pages) - 1))
    out, at = [], start
    for page, share in zip(pages, weights):
        for word, w in zip(page, share):
            out.append({"word": word, "startMs": round(at * 1000), "endMs": round((at + w * unit) * 1000)})
            at += w * unit
        out[-1]["pageBreakAfter"] = True
        at += pause * unit
    return out


def speak(props: dict[str, Any], narration: list[str], say: Callable[[str, Path, float], Any], out: Path | str, voice: str = "") -> dict[str, Any]:
    """Make the narration track. ``say(text, wav_path, speed)`` writes one sentence; ``voice`` names it, so
    sentences that did not change are not spoken again.

    Each sentence starts when the original one does. One that is too long is spoken faster, up to 1.25 times; beyond that
    it has to be shortened. Returns ``{"spans", "problems"}``; the file is written only when nothing is wrong.
    """
    import numpy as np
    import soundfile as sf

    lines, out = sentences(props["captions"]), Path(out)
    total = max(c["out_seconds"] for c in props["cuts"])
    work = out.parent / f"{out.stem}-sentences"
    work.mkdir(parents=True, exist_ok=True)
    spans, problems, takes, rate = [], [], [], 0

    def take(i: int, speed: float):
        text = narration[i].replace("|", "")
        wav = work / f"{hashlib.sha256(f'{voice}|{speed:.3f}|{text}'.encode()).hexdigest()[:16]}.wav"
        if not wav.is_file():
            say(text, wav, speed)
        audio, sr = sf.read(str(wav), dtype="float32")
        audio = audio if audio.ndim == 1 else audio.mean(axis=1)
        loud = np.flatnonzero(np.abs(audio) > 0.01)
        return (audio[max(0, loud[0] - sr // 50): loud[-1] + sr // 20] if len(loud) else audio), sr

    for i, line in enumerate(lines):
        room = (lines[i + 1]["start"] if i + 1 < len(lines) else total) - line["start"] - GAP
        audio, rate = take(i, 1.0)
        if (need := len(audio) / rate / room) > 1:
            if need <= MAX_SPEED:
                audio, rate = take(i, min(MAX_SPEED, need * 1.03))
                if len(audio) / rate > room:  # voices do not follow the speed exactly
                    audio, rate = take(i, MAX_SPEED)
            if len(audio) / rate > room + 0.05:
                problems.append(f"sentence {i} needs {len(audio) / rate:.1f} s and has {room:.1f} s: shorten {narration[i]!r}")
        elif need < MIN_FILL and room > 2:
            problems.append(f"sentence {i} fills only {need:.0%} of its {room:.1f} s: say a little more in {narration[i]!r}")
        takes.append((line["start"], audio))
        spans.append((round(line["start"], 3), round(line["start"] + len(audio) / rate, 3)))
    if not problems:
        track = np.zeros(int(total * rate) + 1, dtype="float32")
        for start, audio in takes:
            a = int(start * rate)
            piece = audio[: len(track) - a]
            track[a: a + len(piece)] += piece
        sf.write(str(out), track, rate)
    return {"spans": spans, "problems": problems}


def localize(props: dict[str, Any], strings: dict[str, str], narration: list[str], spans: list[tuple[float, float]], narration_src: str) -> dict[str, Any]:
    if problems := translation_problems(props, strings, narration):
        raise ValueError("; ".join(problems[:8]))
    out = copy.deepcopy(props)
    for container, key, text in list(_texts(out)):
        container[key] = strings[text]
    out["language"] = "zh"
    out["captions"] = [w for s, (a, b) in zip(narration, spans) for w in _caption_words(s, a, b)]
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
