"""Vertical versions of a finished video, built again from its scenes instead of cropped from its picture.

``cut_down`` keeps chosen stretches of the narration (a 30 to 60 second short); ``vertical`` turns any Explainer props into
a 1080x1920 layout. The agent chooses the sentences; this module keeps cues, captions, clips and sound in step.
"""

from __future__ import annotations

import copy
import subprocess
from pathlib import Path
from typing import Any

CANVAS = {"width": 1080, "height": 1920}
MIN_SECONDS, MAX_SECONDS = 30.0, 60.0
LEAD, TAIL, SLIVER = 0.12, 0.35, 0.5


def sentences(captions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The narration as numbered sentences with their times, for choosing what to keep."""
    out, words = [], []
    for w in captions:
        words.append(w)
        if str(w["word"]).rstrip("\"'”’)」").endswith((".", "?", "!", "。", "？", "！")):
            out.append(words)
            words = []
    out += [words] if words else []
    return [{"n": i, "start": s[0]["startMs"] / 1000, "end": s[-1]["endMs"] / 1000, "text": " ".join(str(w["word"]) for w in s)}
            for i, s in enumerate(out)]


def _ranges(captions: list[dict[str, Any]], keep: list[int], end: float) -> list[tuple[float, float]]:
    """Kept sentences as time ranges. Neighbours are one range; the pause after a kept sentence is shared fairly."""
    every = sentences(captions)
    if not keep or sorted(set(keep)) != list(keep) or keep[0] < 0 or keep[-1] >= len(every):
        raise ValueError(f"keep must be rising sentence numbers from 0 to {len(every) - 1}")
    ranges: list[list[float]] = []
    for n in keep:
        s = every[n]
        a = max(s["start"] - LEAD, every[n - 1]["end"] if n else 0.0)
        b = min(s["end"] + TAIL, every[n + 1]["start"] if n + 1 < len(every) else end)
        if ranges and n - 1 in keep:
            ranges[-1][1] = b
        else:
            ranges.append([a, b])
    return [(round(a * 30) / 30, round(b * 30) / 30) for a, b in ranges]


def cut_down(props: dict[str, Any], keep: list[int], *, min_seconds: float = MIN_SECONDS, max_seconds: float = MAX_SECONDS) -> tuple[dict[str, Any], list[tuple[float, float]]]:
    """Props for the kept sentences only, and the time ranges to cut from the sound with ``cut_audio``."""
    end = max(c["out_seconds"] for c in props["cuts"])
    ranges = _ranges(props.get("captions") or [], keep, end)
    total = sum(b - a for a, b in ranges)
    if not min_seconds <= total <= max_seconds:
        raise ValueError(f"these sentences run {total:.1f} s; choose {min_seconds:g} to {max_seconds:g} s")
    out = {**copy.deepcopy(props), "cuts": [], "captions": [], "overlays": [], "tailPaddingSeconds": 0}
    at = 0.0
    for a, b in ranges:
        part: list[dict[str, Any]] = []
        for cut in props["cuts"]:
            start, stop = max(a, cut["in_seconds"]), min(b, cut["out_seconds"])
            if stop - start <= 0:
                continue
            new = copy.deepcopy(cut)
            if (skipped := start - cut["in_seconds"]) > 0.001:
                new["scene_offset_seconds"] = round(float(cut.get("scene_offset_seconds") or 0) + skipped, 3)
            part.append({**new, "in_seconds": start - a + at, "out_seconds": stop - a + at})
        # A flash of a neighbouring scene at a cut reads as a mistake: the scene beside it takes over its time.
        while len(part) > 1 and part[-1]["out_seconds"] - part[-1]["in_seconds"] < SLIVER:
            part[-2]["out_seconds"] = part.pop()["out_seconds"]
        while len(part) > 1 and part[0]["out_seconds"] - part[0]["in_seconds"] < SLIVER:
            gone = part.pop(0)
            part[0]["in_seconds"] = gone["in_seconds"]
        out["cuts"] += part
        out["captions"] += [{**w, "startMs": round(w["startMs"] - (a - at) * 1000), "endMs": round(w["endMs"] - (a - at) * 1000)}
                            for w in props["captions"] if a * 1000 - 1 <= w["startMs"] < b * 1000]
        at += b - a
    for i, cut in enumerate(out["cuts"]):
        cut["id"] = f"s{i:02d}-{cut['id']}"
        cut["in_seconds"], cut["out_seconds"] = round(cut["in_seconds"], 3), round(cut["out_seconds"], 3)
    return out, ranges


def vertical(props: dict[str, Any], headline: str = "", headline_seconds: float = 3.0,
             whole: tuple[str, ...] = ()) -> dict[str, Any]:
    """The same scenes on a 9:16 canvas: larger captions low in the frame, page captures as readable quotes.

    Drawn oceans, globes and maps adapt by themselves. Clips and pictures fill the frame and lose their sides; ``whole``
    names the cuts whose sides matter (a map, a chart, two things side by side), which are shown at full width instead.
    """
    out = copy.deepcopy(props)
    out["canvas"] = dict(CANVAS)
    out["captionStyle"] = {"bottomOffset": 290, "fontSize": 62, "wordsPerPage": 4}
    if unknown := set(whole) - {c["id"] for c in out["cuts"] if c.get("source")}:
        raise ValueError(f"no clip or picture in: {', '.join(sorted(unknown))}")
    for cut in out["cuts"]:
        if cut["id"] in whole:
            cut["whole_picture"] = True
        if cut.get("type") in ("evidence_scene", "document_page") and (cut.get("evidence") or {}).get("quote"):
            cut["type"] = "quote_card"
    if headline:
        out["overlays"] = [*(out.get("overlays") or []),
                           {"type": "hook_title", "text": headline, "in_seconds": 0, "out_seconds": min(headline_seconds, out["cuts"][-1]["out_seconds"])}]
    return out


def cut_audio(src: Path | str, ranges: list[tuple[float, float]], out: Path | str, fade: float = 0.02) -> Path:
    """The same ranges of a sound file, joined. A short fade at each join avoids clicks; use about 0.15 s for music."""
    steps = []
    for i, (a, b) in enumerate(ranges):
        f = min(fade, (b - a) / 3)
        steps.append(f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d={f:.3f},afade=t=out:st={b - a - f:.4f}:d={f:.3f}[a{i}]")
    joined = "".join(f"[a{i}]" for i in range(len(ranges)))
    graph = ";".join([*steps, f"{joined}concat=n={len(ranges)}:v=0:a=1[out]"])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", graph, "-map", "[out]", str(out)],
                   capture_output=True, text=True, timeout=300, check=True)
    return Path(out)
