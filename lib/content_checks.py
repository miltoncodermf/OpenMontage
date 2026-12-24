"""Checks on a finished script and scene plan: variety between videos, a dated source for every number, phrasing, twin policy.

Every ``*_problems`` function returns plain sentences; ``[]`` means the check passed. Limits live in
``config/topic-tutorial/content_policy.yaml``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

import yaml

POLICY = Path(__file__).resolve().parents[1] / "config/topic-tutorial/content_policy.yaml"
VARIETY_KEYS = ("look", "hook_type", "opening_shot", "music")
TWIN_VISUALS = {"presenter_fullscreen", "presenter_pip", "presenter_screen_split"}


def load_policy(path: Path | str = POLICY) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- variety between videos

def fingerprint(cuts: list[dict[str, Any]], *, look: str, hook_type: str, music: str) -> dict[str, str]:
    """What a regular viewer would recognise. The opening shot is read from the first cut."""
    first = min(cuts, key=lambda c: c["in_seconds"])
    opening = (first.get("graphic") or first.get("app") or {}).get("template") or first.get("type") or "image"
    return {"look": look, "hook_type": hook_type, "opening_shot": str(opening), "music": Path(music).name if music else "none"}


def variety_problems(new: dict[str, str], ledger: list[dict[str, Any]], video_id: str = "",
                     policy: dict[str, Any] | None = None) -> list[str]:
    """``ledger`` is the list kept by ``lib.footage``; videos made before this check have no fingerprint and are skipped."""
    rules = (policy or load_policy())["variety"]
    problems = [f"{key}: missing" for key in VARIETY_KEYS if not new.get(key)]
    if new.get("hook_type") and new["hook_type"] not in rules["hook_types"]:
        problems.append(f"hook_type: {new['hook_type']!r} is not one of {', '.join(rules['hook_types'])}")
    earlier = [v for v in ledger if v.get("video") != video_id and v.get("fingerprint")]
    for v in earlier[-int(rules["compare_with_last_videos"]):]:
        same = [k for k in VARIETY_KEYS if new.get(k) and new[k] == v["fingerprint"].get(k)]
        if len(same) > int(rules["max_shared"]):
            problems.append(f"too close to '{v['video']}': same {', '.join(k.replace('_', ' ') for k in same)}")
    return problems


def record_fingerprint(path: Path | str, video_id: str, new: dict[str, str]) -> None:
    """Remember a finished video, next to the footage it used."""
    from lib.footage import load_ledger

    ledger = load_ledger(path)
    entry = next((v for v in ledger if v.get("video") == video_id), None)
    if entry is None:
        ledger.append(entry := {"video": video_id, "source_keys": []})
    entry["fingerprint"] = new
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(ledger, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- numbers

_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"hundred": 100, "thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
_FRACTIONS = {"half": 1 / 2, "third": 1 / 3, "quarter": 1 / 4, "fifth": 1 / 5, "tenth": 1 / 10}
_MONTHS = "january february march april may june july august september october november december".split()
_ORDINALS = {w: i + 1 for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth "
    "seventeenth eighteenth nineteenth twentieth twenty-first twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth "
    "twenty-seventh twenty-eighth twenty-ninth thirtieth thirty-first".split())}
_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|%|[^\W\d_]+(?:[-'’][^\W\d_]+)*")
_MORE = re.compile(r"(more than|over|at least|above|>)\s*(?:an?\s+)?$", re.I)
_LESS = re.compile(r"(less than|under|below|up to|nearly|almost)\s*(?:an?\s+)?$", re.I)
_ABOUT = re.compile(r"(about|around|roughly|some|close to)\s*(?:an?\s+)?$", re.I)


def find_numbers(text: str) -> list[dict[str, Any]]:
    """Numbers in digits or words: ``{said, value, percent, decimals, near}``.

    ``percent`` is True, False or None (a spoken fraction such as "a quarter" can be 25 % or 0.25). Counting words below
    ten ("all three", "one patch") are left out unless a scale word follows, because they rarely state a fact.
    """
    tokens = [(m.group().lower().replace("’", "'"), m.start(), m.end()) for m in _TOKEN.finditer(text)]
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        word, start, end = tokens[i]
        j, value, decimals, percent = i + 1, None, 0, False
        if word[0].isdigit():
            digits = word.rstrip(",").replace(",", "")
            value, decimals = float(digits), len(digits.partition(".")[2])
            while j < len(tokens) and tokens[j][0] in _SCALES:
                value *= _SCALES[tokens[j][0]]
                j += 1
        elif word in _ORDINALS and _is_date(tokens, i):
            value = float(_ORDINALS[word])
        elif word in _FRACTIONS and (i and tokens[i - 1][0] in {"a", "one", "by"} or word == "half"):
            value, percent = _FRACTIONS[word], None
        elif word in ("a", "an") and j < len(tokens) and tokens[j][0] in _SCALES or _word_value(word) is not None:
            j, value = _read_words(tokens, i)
            if value is not None and value < 10:
                value = None
        if value is None:
            i += 1
            continue
        end = tokens[j - 1][2]
        if percent is False and j < len(tokens) and tokens[j][0] in ("%", "percent"):
            percent, end = True, tokens[j][2]
            j += 1
        before = text[:start]
        near = "more" if _MORE.search(before) else "less" if _LESS.search(before) else "about" if _ABOUT.search(before) else ""
        if text[end:end + 1] == "+":
            near = "more"
        out.append({"said": text[start:end], "value": value, "percent": percent, "decimals": decimals, "near": near})
        i = j
    return out


def _is_date(tokens: list[tuple[str, int, int]], i: int) -> bool:
    after = [t[0] for t in tokens[i + 1:i + 3]]
    return after[:1] == ["of"] and after[1:2] != [] and after[1] in _MONTHS or i > 0 and tokens[i - 1][0] in _MONTHS


def _word_value(word: str) -> int | None:
    if word in _UNITS or word in _TENS:
        return _UNITS.get(word, _TENS.get(word))
    tens, _, unit = word.partition("-")
    return _TENS[tens] + _UNITS[unit] if tens in _TENS and unit in _UNITS else None


def _read_words(tokens: list[tuple[str, int, int]], i: int) -> tuple[int, float | None]:
    total, current, j = 0.0, 0.0, i
    if tokens[j][0] in ("a", "an"):
        current, j = 1.0, j + 1
    while j < len(tokens):
        word = tokens[j][0]
        plain = _word_value(word)
        if plain is not None:
            current += plain
        elif word == "hundred":
            current *= 100
        elif word in _SCALES:
            total, current = total + current * _SCALES[word], 0.0
        elif not (word == "and" and j + 1 < len(tokens) and tokens[j - 1][0] in _SCALES and _word_value(tokens[j + 1][0]) is not None):
            break
        j += 1
    return j, total + current


def _supports(fact: dict[str, Any], said: dict[str, Any]) -> bool:
    known, value = fact["value"], said["value"]
    if said["percent"] is None:  # a spoken fraction: "a quarter" fits 25.29 % and 0.25
        return abs(known / 100 - value) <= 0.015 if fact["percent"] else fact["percent"] is None or abs(known - value) < 1e-9
    if bool(fact["percent"]) != bool(said["percent"]):
        return False
    if said["near"] == "more":
        return value <= known <= value * 1.25
    if said["near"] == "less":
        return value * 0.8 <= known <= value
    if said["near"] == "about":
        return abs(known - value) <= 0.1 * abs(value)
    return abs(known - value) <= 0.5 * 10 ** -said["decimals"] + 1e-9 if said["decimals"] or known != int(known) else known == value


def number_problems(texts: Iterable[tuple[str, str]], fact_sheet: dict[str, Any]) -> list[str]:
    """``texts`` are ``(where, words)`` pairs: narration lines and the words on screen (``screen_texts``).

    A number passes when a fact in the sheet states it and that fact has a source and a date. The date is
    ``published_at``, or ``retrieved_at`` for a page that carries none.
    """
    facts = [(f, find_numbers(f.get("claim", ""))) for f in fact_sheet.get("facts", [])]
    problems = []
    for where, words in texts:
        for said in find_numbers(words):
            backing = [f for f, numbers in facts if any(_supports(n, said) for n in numbers)]
            if not backing:
                problems.append(f"{where}: no fact backs {said['said']!r}")
            elif not any((f.get("source_ref") or f.get("source_url")) and (f.get("published_at") or f.get("retrieved_at")) for f in backing):
                problems.append(f"{where}: {said['said']!r} has no dated source ({', '.join(f['fact_id'] for f in backing)})")
    return problems


def screen_texts(cuts: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Words with numbers that graphics put on screen. Quotes are left out: they are copied from their source."""
    out = []
    for cut in cuts:
        graphic = cut.get("graphic") or {}
        template, c = graphic.get("template"), graphic.get("content") or {}
        words = [c.get("title"), c.get("claim"), c.get("reason")] if template != "big_number" else [
            f"{'more than ' if c.get('suffix') == '+' else ''}{c['value']:,.{c.get('decimals') or 0}f}{str(c.get('suffix') or '').replace('+', '')}",
            c.get("label"), (c.get("compare") or {}).get("text")]
        if template in ("bar_chart", "scale"):
            words += [f"{i['value']:.{c.get('decimals') or 0}f}{c.get('unit') or ''} {i['label']}" for i in c.get("bars") or c.get("items") or []
                      if not (template == "scale" and c.get("unit") == "%" and i["value"] == 100)]  # the whole, not a claim
        words += [x.get("label") for key in ("areas", "arrows", "countries", "points", "marks") for x in c.get(key) or []]
        words += [s["text"] if isinstance(s, dict) else s for s in c.get("steps") or []]
        words += [x["text"] for key in ("known", "unknown") for x in c.get(key) or []]
        out += [(str(cut.get("id")), str(w)) for w in words if w]
    return out


def undated_source_problems(cuts: list[dict[str, Any]]) -> list[str]:
    """Graphics that state a number must print a source with its year."""
    problems = []
    for cut in cuts:
        graphic = cut.get("graphic") or {}
        states = graphic.get("template") in ("big_number", "bar_chart", "line_chart", "scale") or any(find_numbers(w) for _, w in screen_texts([cut]))
        if graphic and states and not re.search(r"\b(19|20)\d\d\b", str(graphic.get("source") or "")):
            problems.append(f"{cut.get('id')}: the source line has no date: {graphic.get('source')!r}")
    return problems


# --------------------------------------------------------------------------- phrasing

_NOT_X_BUT_Y = re.compile(
    r"\b(?:not|\w+n['’]t)\b[^.?!;]{1,80}?(?:,\s*but\b|[,.;:–—-]+\s*(?:it|that|this|they|he|she|we|you)(?:['’](?:s|re)|\s+(?:is|are|was|were))\b)", re.I)


def phrasing_problems(text: str, seconds: float, policy: dict[str, Any] | None = None) -> list[str]:
    allowed = max(1, int((policy or load_policy())["phrasing"]["not_x_but_y_per_minute"] * seconds / 60))
    found = [m.group().strip() for m in _NOT_X_BUT_Y.finditer(text)]
    return [f"'not X, it's Y' used {len(found)} times, at most {allowed}: " + " | ".join(found)] if len(found) > allowed else []


# --------------------------------------------------------------------------- digital twin and disclosure

def twin_problems(visual_types: Iterable[str], script: dict[str, Any], *, ai_altered: bool, realistic_ai: bool = False,
                  policy: dict[str, Any] | None = None) -> list[str]:
    """``ai_altered`` says whether the upload will be marked as AI-altered; realistic AI scenes and the twin require it."""
    twin = bool(TWIN_VISUALS & set(visual_types))
    problems = ["mark the video as AI-altered: it shows the twin or realistic AI scenes"] if (twin or realistic_ai) and not ai_altered else []
    if not twin:
        return problems
    areas = (policy or load_policy())["twin"]["blocked_areas"]
    area = str((script.get("metadata") or {}).get("topic_area") or "").lower()
    if not area:
        problems.append("script.metadata.topic_area is missing, so the twin cannot be cleared")
    elif area in areas:
        problems.append(f"the twin does not present {area} topics; use voice-over only")
    text = " ".join([script.get("title", ""), *(s["text"] for s in script.get("sections", []))]).lower()
    for name, words in areas.items():
        hits = [w for w in words if re.search(rf"\b{re.escape(w)}\b", text)]
        if name != area and len(hits) >= 2:
            problems.append(f"this reads like a {name} topic ({', '.join(hits)}); ask the owner before the twin appears")
    return problems
