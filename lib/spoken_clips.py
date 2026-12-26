"""Real people speaking on tape: short clips with their own sound, used as evidence (docs/spoken-clips.md).

    asset = SpokenClip().execute({"action": "cut", ...}).data["asset"]   # tools/video/spoken_clip.py: the file and its record
    clip_problems(asset)                                                 # five checks on the record; must be []
    insert_clips(props, [{"after": 12, "asset": asset}], "voice.wav", "voice-with-gaps.wav")
    spoken_clip_problems(props, asset_manifest, project_dir)             # before rendering; must be [], and includes the owner's yes
    as_quote(asset, "assets/quotes")                                     # the same words on a card, when the clip cannot be used

The narrator pauses while the person speaks. The clip's words stay in its own scene, so the narration keeps its own
sentences for shorts and translations. ``lib/sound_design.mix`` puts the clip's sound in the gap and stops the music.
"""

from __future__ import annotations

import copy
import re
import time
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from lib.content_checks import _word_value
from lib.evidence import _short_date, asset_id, asset_type, outlet_from_url, source_label, vetting_problems
from lib.footage import load_policy, rights_class
from lib.research_contract import REFERENCE_ONLY_TOOLS, _origin_tools
from lib.shorts import SLIVER, sentences

CONTEXT_SECONDS = 60
FAIR_USE = "fair-use excerpt"
_FILLERS = {"uh", "um", "er", "erm", "ah", "hmm", "mm", "mhm"}
_TURN = re.compile(r"^\W*(but|however|although|though|except|unless|yet|that said|having said|on the other hand)\b", re.I)
_REPORTED = re.compile(r"\b(some (?:people )?(?:say|think|argue)|people say|they say|critics (?:say|argue)|i(?:['’]m| am) not saying|"
                       r"the (?:argument|myth|claim) (?:is|goes)|imagine)\b[^.?!]*$", re.I)


# --------------------------------------------------------------------------- words

def _tokens(text: str) -> list[str]:
    """Words as they sound: no case, no punctuation, no "um", a repeated word once, numbers in digits."""
    out: list[str] = []
    for raw in re.sub(r"[—–…]|\.\.\.", " ", str(text).lower().replace("’", "'").replace("%", " percent")).split():
        word = re.sub(r"[^\w*'-]", "", raw).strip("-'").replace("'", "")
        for part in [word] if _word_value(word) is not None else word.split("-"):
            value = _word_value(part)
            part = part if value is None else str(value)
            if part and part not in _FILLERS and (not out or out[-1] != part):
                out.append(part)
    return out


def _unmask(wanted: list[str], heard: list[str]) -> list[str]:
    """``s**t`` stands for the word that was heard."""
    known = lambda w: next((h for h in heard if re.fullmatch(re.escape(w).replace(r"\*", r"\w"), h)), w)
    return [known(w) if "*" in w else w for w in wanted]


def wording_differences(quote: str, heard: str) -> list[str]:
    """Where the caption and the recording part, in plain words; ``[]`` when they say the same."""
    have = _tokens(heard)
    want, out = _unmask(_tokens(quote), have), []
    for tag, a, b, c, d in SequenceMatcher(None, want, have, autojunk=False).get_opcodes():
        if tag != "equal" and "".join(want[a:b]) != "".join(have[c:d]):
            out.append(f"the caption has {' '.join(want[a:b]) or 'nothing'!r} where {' '.join(have[c:d]) or 'nothing'!r} is heard")
    return out


def read_transcript(path: Path | str) -> list[dict[str, Any]]:
    """Words with times (``word``, ``start``, ``end`` in seconds) from .vtt, .srt or the transcriber's .json."""
    import json

    text = Path(path).read_text(encoding="utf-8-sig")
    if Path(path).suffix.lower() == ".json":
        data = json.loads(text)
        return data["word_timestamps"] if isinstance(data, dict) else data
    clock = r"((?:\d+:)?\d\d:\d\d[.,]\d{3})"
    seconds = lambda t: sum(float(x) * 60 ** i for i, x in enumerate(reversed(t.replace(",", ".").split(":"))))
    out = []
    for a, b, body in re.findall(rf"{clock}\s*-->\s*{clock}[^\n]*\n(.*?)(?=\n\s*\n|\Z)", text.replace("\r\n", "\n"), re.S):
        words, start, end = re.sub(r"<[^>]*>|^\s*-\s", "", body, flags=re.M).split(), seconds(a), seconds(b)
        for i, w in enumerate(words):  # a subtitle has one time for all its words, so each gets an equal share
            out.append({"word": w, "start": start + (end - start) * i / len(words), "end": start + (end - start) * (i + 1) / len(words)})
    if not out:
        raise ValueError(f"{Path(path).name}: no timed words found")
    return out


def find_words(transcript: list[dict[str, Any]], wanted: str, limit: int = 3) -> list[dict[str, Any]]:
    """Where these words are spoken, best match first: ``{first, last, start, end, text, score, before, after}``."""
    have = [(t, i) for i, w in enumerate(transcript) for t in _tokens(w["word"])]
    want = _tokens(wanted)
    if not want or not have:
        return []
    names, n, bag = [t for t, _ in have], len(want), Counter(want)
    rough = sorted(range(max(1, len(names) - n + 1)), key=lambda i: -sum((Counter(names[i:i + n]) & bag).values()))
    found: list[dict[str, Any]] = []
    for i in rough[:60]:
        if any(i < f["_b"] and i + n > f["_a"] for f in found):
            continue
        matcher, best = SequenceMatcher(None, None, want, autojunk=False), (0.0, i, i + n)
        for a in range(max(0, i - 6), min(len(names), i + 7)):
            for b in range(max(a + 1, i + n - 6), min(len(names), i + n + 6) + 1):
                matcher.set_seq1(names[a:b])
                best = max(best, (matcher.ratio(), a, b))
        score, a, b = best
        first, last = have[a][1], have[b - 1][1]
        found.append({"_a": a, "_b": b, "first": first, "last": last, "score": round(score, 3)})
        if len(found) == limit:
            break
    say = lambda words: " ".join(str(w["word"]).strip() for w in words)
    out = []
    for f in sorted(found, key=lambda f: -f["score"]):
        first, last = f["first"], f["last"]
        start, end = transcript[first]["start"], transcript[last]["end"]
        out.append({"first": first, "last": last, "start": round(start, 2), "end": round(end, 2), "score": f["score"], "text": say(transcript[first:last + 1]),
                    "before": say(w for w in transcript[:first] if w["start"] >= start - CONTEXT_SECONDS),
                    "after": say(w for w in transcript[last + 1:] if w["end"] <= end + CONTEXT_SECONDS)})
    return out


def time_words(quote: str, heard: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The exact words of the quote, for the captions, at the times a speech recogniser heard them.

    A word the recogniser got wrong takes the time between its neighbours.
    """
    words = quote.split()
    have = [(t, j) for j, h in enumerate(heard) for t in _tokens(h["word"])]
    want = [(t, i) for i, w in enumerate(words) for t in _unmask(_tokens(w), [t for t, _ in have])]
    if not have or not want:
        raise ValueError("no words to time")
    spans: list[tuple[float, float] | None] = [None] * len(words)
    for block in SequenceMatcher(None, [t for t, _ in want], [t for t, _ in have], autojunk=False).get_matching_blocks():
        for k in range(block.size):
            i, h = want[block.a + k][1], heard[have[block.b + k][1]]
            old = spans[i] or (h["start"], h["end"])
            spans[i] = (min(old[0], h["start"]), max(old[1], h["end"]))
    i = 0
    while i < len(words):
        j = i
        while j < len(words) and spans[j] is None:
            j += 1
        if j > i:
            a = spans[i - 1][1] if i else heard[0]["start"]
            step = (max(a, spans[j][0] if j < len(words) else heard[-1]["end"]) - a) / (j - i)
            spans[i:j] = [(a + k * step, a + (k + 1) * step) for k in range(j - i)]
        i = j + 1
    out: list[dict[str, Any]] = []
    for word, (a, b) in zip(words, spans):
        start = max(round(a * 1000), out[-1]["startMs"] if out else 0)
        if out:
            out[-1]["endMs"] = min(out[-1]["endMs"], start)
        out.append({"word": word, "startMs": start, "endMs": max(start, round(b * 1000))})
    return out


# --------------------------------------------------------------------------- the record and its checks

def rights(asset: dict[str, Any]) -> str:
    """``free`` (nobody's permission is needed), ``licence`` (allowed with credit), ``fair_use``, or ``""`` when it is none of them."""
    text = str(asset.get("license") or "")
    if re.search(r"\bfair[ -]use\b", text, re.I):
        return "fair_use"
    return {"public_domain": "free", "attribution": "licence", "stock": "licence"}.get(rights_class(text), "")


def when_where(asset: dict[str, Any]) -> str:
    """``U.S. Senate hearing, Washington, 14 Feb 2023``"""
    return ", ".join(str(x) for x in (asset.get("event"), asset.get("place"), _short_date(asset.get("said_on"))) if x)


def title(asset: dict[str, Any]) -> str:
    """The clip in one line, for credits: who, where, when."""
    return f"{asset.get('speaker')}, {when_where(asset)}"


def context_warnings(quote: str, before: str, after: str) -> list[str]:
    """Signs that the words around the clip change what it says. They go on the approval page for the owner to judge."""
    out = []
    if m := _TURN.search(after):
        out.append(f"The next sentence begins with “{m[1]}”: read what follows before you approve.")
    if _REPORTED.search(before):
        out.append("The words just before may introduce somebody else's view, not the speaker's own.")
    if before and not re.search(r"[.?!][\"'”’)]*$", before):
        out.append("The clip starts in the middle of a sentence.")
    if not re.search(r"[.?!][\"'”’)]*$", quote.strip()):
        out.append("The clip ends in the middle of a sentence.")
    return out


def clip_problems(asset: dict[str, Any], policy: dict[str, Any] | None = None) -> list[str]:
    """What the record still lacks before the owner sees it: whose copy, exact words, context, person and date, second source."""
    rules, card, out = (policy or load_policy())["spoken"], asset_type(asset) == "spoken_quote", []

    def need(field: str, why: str) -> None:
        if not str(asset.get(field) or "").strip():
            out.append(f"{field}: {why}")

    need("quote", "the exact words")
    need("source_url", "the page where anyone can check it")
    # Right person, right time.
    need("speaker", "who speaks")
    need("speaker_role", "their job on that day, not today's")
    need("event", "where it was said")
    if len(str(asset.get("said_on") or "")) < 10 or not (day := _short_date(asset["said_on"])) or str(asset["said_on"])[:10] > time.strftime("%Y-%m-%d", time.gmtime()):
        out.append(f"said_on: the day it was said, as YYYY-MM-DD, not {asset.get('said_on')!r}")
    need("later", "what the person said or did since that changes this, or 'nothing found' and the day you looked")
    # Not twisted.
    need("before", "what is said in the minute before")
    need("after", "what is said in the minute after")
    need("in_context", "one sentence on why this short piece says what the person meant")
    # Second source.
    own = {outlet_from_url(str(asset.get(k) or "")) for k in ("source_url", "file_url")}
    if not {outlet_from_url(str(u)) for u in asset.get("corroborated_by") or []} - own - {""}:
        out.append("corroborated_by: a report or transcript from somebody else that has the same words")
    if card:
        need("outlet", "who printed or published these words")
        return [f"{asset_id(asset)}: {p}" for p in out]
    # Original only.
    need("official_copy", "whose own copy this file is, and how you know")
    need("file_url", "the address the file came from")
    host = outlet_from_url(str(asset.get("file_url") or ""))
    if any(host == h or host.endswith(f".{h}") for h in rules["refused_hosts"]):
        out.append(f"file_url: never cut from {host}; use the owner's own site, podcast feed or an official archive, or put the words on a card")
    if tools := _origin_tools(asset) & REFERENCE_ONLY_TOOLS:
        out.append(f"made with {', '.join(sorted(tools))}, which is for studying other videos only")
    if asset.get("recording_kind") not in rules["recording_kinds"]:
        out.append(f"recording_kind: one of {', '.join(rules['recording_kinds'])}, not {asset.get('recording_kind')!r}")
    if asset.get("shows_children") is not False:
        out.append("shows_children: say false after looking; a clip in which a child can be recognised is not used")
    if (right := rights(asset)) not in rules["rights"]:
        out.append(f"license: {asset.get('license') or 'none given'!r} does not allow this; it must be free, openly licensed or a {FAIR_USE}")
    need("attribution", "who made the recording")
    if right == "fair_use":
        need("supports_line", "the narration line that talks about the clip; without comment it is not fair use")
    # Word for word.
    lo, hi = rules["clip_seconds"]["min"], rules["clip_seconds"]["max"]
    if not lo - 0.05 <= float(asset.get("duration_seconds") or 0) <= hi + 0.05:
        out.append(f"runs {float(asset.get('duration_seconds') or 0):.1f} s, allowed {lo:g} to {hi:g} s")
    if not asset.get("has_audio"):
        out.append("has no sound")
    if " ".join(w["word"] for w in asset.get("words") or []) != " ".join(str(asset.get("quote") or "").split()):
        out.append("words: the timed captions are not the quote")
    if (gaps := wording_differences(str(asset.get("quote") or ""), str(asset.get("heard") or ""))) and not str(asset.get("wording_note") or "").strip():
        out += [*gaps, "wording_note: listen, correct the quote, or say here why the caption is right"]
    return [f"{asset_id(asset)}: {p}" for p in out]


def clip_notes(asset: dict[str, Any]) -> list[str]:
    """What the owner reads under a clip or quote on the approval page."""
    right, short = rights(asset), lambda text, n: " ".join(text.split()[-n:] if n > 0 else text.split()[:-n])
    risk = {"free": "Free to use.", "licence": f"Open licence ({asset.get('license')}): allowed with the credit the video shows.",
            "fair_use": "Fair use: a short piece that the narration comments on. The owner could still object, and YouTube could then block the video or "
                        "keep its ad money until that is settled."}
    others = [outlet_from_url(str(u)) for u in asset.get("corroborated_by") or []]
    heard = " (as software heard it)" if asset.get("context_source") == "speech recognition" else ""
    rows = (("Who", f"{asset.get('speaker')}, {asset.get('speaker_role')}"), ("Where and when", when_where(asset)),
            ("Right to use", "Only the words are used: they stand on a card with this source, and the narrator reads them." if asset_type(asset) == "spoken_quote" else
             " ".join(x for x in (risk.get(right, "NOT CLEARED."), asset.get("rights_note")) if x)),
            ("Original", asset.get("official_copy")), (f"Just before{heard}", short(str(asset.get("before") or ""), 35) and f"“… {short(str(asset['before']), 35)}”"),
            (f"Just after{heard}", short(str(asset.get("after") or ""), -35) and f"“{short(str(asset['after']), -35)} …”"),
            ("In context", asset.get("in_context")), ("Since then", asset.get("later")), ("Same words at", ", ".join(dict.fromkeys(o for o in others if o))),
            ("Wording", asset.get("wording_note")))
    return [f"{name}: {text}" for name, text in rows if text]


def as_quote(asset: dict[str, Any], out_dir: Path | str, *, outlet: str = "") -> dict[str, Any]:
    """The same words on a card, for a recording that may not be used or is not to be had; the narrator reads them.

    ``outlet`` is who published the words. The small text file is what the owner approves: change a word and the yes is void.
    """
    aid, outlet = asset_id(asset), outlet or str(asset.get("outlet") or asset.get("attribution") or "")
    path = Path(out_dir) / f"{aid}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"“{asset['quote']}”\n{asset['speaker']}, {asset['speaker_role']}\n{when_where(asset)}\n{outlet}: {asset['source_url']}\n", encoding="utf-8")
    kept = ("speaker", "speaker_role", "event", "place", "said_on", "quote", "source_url", "before", "after", "context_source", "in_context", "later", "corroborated_by", "supports_line")
    return {"asset_id": aid, "id": aid, "asset_type": "spoken_quote", "type": "spoken_quote", "path": str(path), "outlet": outlet,
            **{k: asset[k] for k in kept if asset.get(k)}, "title": title(asset), "rights_status": "quotation", "license": "short quotation",
            "attribution": outlet, "retrieved_at": asset.get("retrieved_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


# --------------------------------------------------------------------------- the scene and its place in the video

def _picture_size(path: str) -> dict[str, int]:
    from PIL import Image

    with Image.open(path) as im:
        (w, h), turned = im.size, im.getexif().get(274, 1) >= 5  # a phone photo stored on its side
    return {"width": h, "height": w} if turned else {"width": w, "height": h}


def clip_cut(asset: dict[str, Any], cut_id: str, at: float = 0.0, project_dir: Path | str | None = None, photo: dict[str, Any] | None = None) -> dict[str, Any]:
    """The scene for one clip, as long as the clip. ``photo`` is a ``sourced_image`` record to show with a sound-only recording."""
    def full(a: dict[str, Any]) -> str:
        p = Path(str(a["path"]))
        return str(p if p.is_absolute() or not project_dir else (Path(project_dir) / p).resolve())

    clip = {"id": asset_id(asset), "speaker": asset["speaker"], "role": asset.get("speaker_role"),
            "event": ", ".join(str(asset[k]) for k in ("event", "place") if asset.get(k)), "date": _short_date(asset.get("said_on")),
            "quote": " ".join(str(asset["quote"]).split()),
            "words": [{**w, **({"pageBreakAfter": True} if w["word"].endswith((".", "?", "!", "…")) else {})} for w in asset["words"]],
            "width": asset.get("width"), "height": asset.get("height"), "levels": asset.get("levels"),
            "photo": {"src": full(photo), "label": source_label(photo), **_picture_size(full(photo))} if photo else None}
    # Tenths of a second are whole frames and whole milliseconds, so later scenes keep their picture and are not rendered again.
    long, last = float(asset["duration_seconds"]), asset["words"][-1]["endMs"] / 1000 if asset["words"] else 0.0
    seconds = tenths if (tenths := int(long * 10 + 0.01) / 10) >= last else int(long * 30 + 0.01) / 30
    return {"id": cut_id, "type": "spoken_clip", "source": full(asset), "in_seconds": round(at, 3), "out_seconds": round(at + seconds, 3),
            "sourceLabel": source_label(asset), "clip": {k: v for k, v in clip.items() if v}}


def insert_clips(props: dict[str, Any], clips: list[dict[str, Any]], voice: Path | str | None = None, out: Path | str | None = None,
                 project_dir: Path | str | None = None) -> dict[str, Any]:
    """The same video with clips between its sentences: a gap opens in the narration, and everything later moves back.

    A clip is ``{"after": sentence number, "asset": record}`` with optional ``photo`` and ``id``; ``shorts.sentences`` has the numbers.
    ``voice`` is the narration as one file; the same track with the gaps is written to ``out``.
    """
    result, lines = copy.deepcopy(props), sentences(props.get("captions") or [])
    end = max(c["out_seconds"] for c in props["cuts"])
    gaps: list[tuple[float, float]] = []
    # From the back, so the times found in the narration stay right; two clips after one sentence keep their order.
    for n, _, item in sorted(((c["after"], i, c) for i, c in enumerate(clips)), key=lambda x: x[:2], reverse=True):
        if not 0 <= n < len(lines):
            raise ValueError(f"after: sentence numbers run from 0 to {len(lines) - 1}")
        a, b = lines[n]["end"], lines[n + 1]["start"] if n + 1 < len(lines) else end
        # At a change of scene in the pause if there is one, else in the middle of the pause.
        at = next((c["in_seconds"] for c in props["cuts"] if a - 0.05 <= c["in_seconds"] <= b), round((a + b) / 2, 3))
        scene = clip_cut(item["asset"], item.get("id") or f"clip-{asset_id(item['asset'])}", at, project_dir, item.get("photo"))
        _open(result, at, scene)
        gaps.append((at, scene["out_seconds"] - scene["in_seconds"]))
    if voice:
        _silence(voice, out, sorted(gaps))
    return result


def _open(props: dict[str, Any], at: float, scene: dict[str, Any]) -> None:
    """Move everything from ``at`` on back by the length of ``scene`` and put the scene there."""
    seconds, cuts = scene["out_seconds"] - scene["in_seconds"], []
    for cut in props["cuts"]:
        if cut["in_seconds"] < at - 0.001 and cut["out_seconds"] > at + 0.001:  # the clip interrupts this scene
            late = {**copy.deepcopy(cut), "id": f"{cut['id']}-b", "in_seconds": at,
                    "scene_offset_seconds": round(float(cut.get("scene_offset_seconds") or 0) + at - cut["in_seconds"], 3)}
            # A flash of a scene beside the clip reads as a mistake: its neighbour takes over that moment.
            if cut["out_seconds"] - at < SLIVER:
                after = next((c for c in props["cuts"] if abs(c["in_seconds"] - cut["out_seconds"]) < 0.02), None)
                if after:
                    after["in_seconds"], late = at, None
            elif at - cut["in_seconds"] < SLIVER and cuts:
                cuts[-1]["out_seconds"], cut["in_seconds"] = at, at
                cuts.append(cut)
                continue
            cut["out_seconds"] = at
            cuts += [cut, *([late] if late else [])]
        else:
            cuts.append(cut)
    for cut in cuts:
        if cut["in_seconds"] >= at - 0.001:
            cut["in_seconds"], cut["out_seconds"] = round(cut["in_seconds"] + seconds, 3), round(cut["out_seconds"] + seconds, 3)
    props["cuts"] = sorted([*cuts, scene], key=lambda c: c["in_seconds"])
    for overlay in props.get("overlays") or []:
        if overlay["in_seconds"] >= at - 0.001:
            overlay["in_seconds"], overlay["out_seconds"] = round(overlay["in_seconds"] + seconds, 3), round(overlay["out_seconds"] + seconds, 3)
        else:
            overlay["out_seconds"] = min(overlay["out_seconds"], at)  # no label of another scene over the speaker
    last = None
    for w in props.get("captions") or []:
        if (w["startMs"] + w["endMs"]) / 2 >= at * 1000:
            w["startMs"], w["endMs"] = w["startMs"] + round(seconds * 1000), w["endMs"] + round(seconds * 1000)
        else:
            last = w
    if last:
        last["pageBreakAfter"] = True


def _silence(voice: Path | str, out: Path | str | None, gaps: list[tuple[float, float]]) -> None:
    import numpy as np

    from lib.sound_design import SR, _read, _write

    if not out:
        raise ValueError("out: where to write the narration with its gaps")
    sound, parts, done = _read(voice, 1), [], 0
    for at, seconds in gaps:
        i = min(len(sound), round(at * SR))
        parts += [sound[done:i], np.zeros((round(seconds * SR), 1), "float32")]
        done = i
    _write(out, np.concatenate([*parts, sound[done:]]))


def spoken_clip_problems(props: dict[str, Any], asset_manifest: dict[str, Any], project_dir: Path | str | None = None,
                         policy: dict[str, Any] | None = None) -> list[str]:
    """Everything wrong with the spoken clips and quotes of a finished timeline, the owner's yes included."""
    policy = policy or load_policy()
    rules = policy["spoken"]
    cuts = props["cuts"]
    records = {asset_id(a): a for a in asset_manifest.get("assets", []) if asset_type(a) in ("spoken_clip", "spoken_quote")}
    spoken, total = [c for c in cuts if c.get("type") == "spoken_clip"], max((c["out_seconds"] for c in cuts), default=0.0)
    quotes = {Path(str((c.get("evidence") or {}).get("record") or "")).stem for c in cuts} & set(records)
    used = {str((c.get("clip") or {}).get("id")) for c in spoken}
    narration = " ".join(_tokens(" ".join(str(w["word"]) for w in props.get("captions") or [])))
    problems, per_recording = [], Counter()
    for aid in sorted((used & set(records)) | quotes):
        problems += clip_problems(records[aid], policy)
    for cut in spoken:
        clip, cid = cut.get("clip") or {}, cut["id"]
        asset = records.get(str(clip.get("id")))
        if asset is None:
            problems.append(f"{cid}: clip {clip.get('id')!r} is not in the asset manifest")
            continue
        seconds, skipped = cut["out_seconds"] - cut["in_seconds"], float(cut.get("scene_offset_seconds") or 0)
        per_recording[str(asset.get("source_url"))] += seconds
        words = clip.get("words") or []
        if skipped or seconds < float(asset.get("duration_seconds") or 0) - 0.1 or not words or words[-1]["endMs"] / 1000 > seconds + 0.02:
            problems.append(f"{cid}: shows {seconds:.1f} s of a clip of {float(asset.get('duration_seconds') or 0):.1f} s; play it whole")
        if props.get("language", "en") == "en" and clip.get("quote") != " ".join(str(asset.get("quote") or "").split()):
            problems.append(f"{cid}: the words on screen are not the recorded quote")
        if clip.get("speaker") != asset.get("speaker") and props.get("language", "en") == "en":
            problems.append(f"{cid}: the name tag says {clip.get('speaker')!r}, the record {asset.get('speaker')!r}")
        over = [str(w["word"]) for w in props.get("captions") or [] if w["endMs"] / 1000 > cut["in_seconds"] + 0.05 and w["startMs"] / 1000 < cut["out_seconds"] - 0.05]
        if over:
            problems.append(f"{cid}: the narrator talks over the clip ({' '.join(over[:6])!r}); open a gap with insert_clips")
        if rights(asset) == "fair_use" and props.get("language", "en") == "en" and " ".join(_tokens(str(asset.get("supports_line") or ""))) not in narration:
            problems.append(f"{cid}: fair use needs the narration to talk about the clip, but {asset.get('supports_line')!r} is not in it")
    share = sum(per_recording.values()) / total if total else 0
    if share > rules["max_share"] + 0.005:
        problems.append(f"spoken clips fill {share:.0%} of the video, at most {rules['max_share']:.0%}")
    problems += [f"{seconds:.0f} s from one recording ({url}), at most {rules['max_seconds_per_recording']:g} s"
                 for url, seconds in per_recording.items() if seconds > rules["max_seconds_per_recording"] + 0.05]
    photos = {asset_id(a) for a in asset_manifest.get("assets", []) for c in spoken
              if Path(str(a.get("path"))).name == Path(str(((c.get("clip") or {}).get("photo") or {}).get("src") or "-")).name}
    return problems + vetting_problems(asset_manifest, project_dir, (used & set(records)) | quotes | photos)
