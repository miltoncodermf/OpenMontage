"""Check a ``graphic_scene`` (map, chart, number, chapter card and so on) before it is rendered: source, cues, pace, fit.

Mirrors ``remotion-composer/src/components/graphics/``. All times are seconds from the start of the scene.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

TEMPLATES = ("map", "globe", "ocean_section", "line_chart", "bar_chart", "big_number", "scale", "chapter", "roadmap", "claim", "status_board", "cause_chain", "credits",
             "cards", "print", "feed", "wall", "endings", "word_test", "voices", "brain", "star", "agenda", "stairs")
NEEDS_SOURCE = {"status_board", "cause_chain", "map", "globe", "ocean_section", "line_chart", "bar_chart", "big_number", "scale", "claim", "wall", "word_test", "brain"}
SECTION_MARKS = ("warm", "winds", "rise", "cloud", "rain", "cold", "fish", "dry_west", "wet_east")
CLAIM_STATUS = ("confirmed", "likely", "disputed", "false")
MAX_GAP = {"map": 4.0, "globe": 4.0, "ocean_section": 4.0, "line_chart": 3.0, "bar_chart": 3.0}  # seconds without a new element; 7.0 for the rest
MAX_STILL_SECONDS = 7.0
SOURCE_MAX_CHARS = 75
_ATLAS = Path(__file__).resolve().parents[1] / "remotion-composer/node_modules/world-atlas/countries-110m.json"


@lru_cache(maxsize=1)
def country_names() -> frozenset[str]:
    """Names the offline map knows; empty when the npm packages are not installed."""
    if not _ATLAS.is_file():
        return frozenset()
    shapes = json.loads(_ATLAS.read_text(encoding="utf-8"))["objects"]["countries"]["geometries"]
    return frozenset(s["properties"]["name"] for s in shapes)


def events(graphic: dict[str, Any]) -> list[tuple[float, float]]:
    """(start, end) of everything that moves or appears."""
    t, c = graphic["template"], graphic["content"]
    if t in ("map", "globe"):
        views = sorted(c["views"], key=lambda v: v["at"])
        out = [(0.0, 0.0)] + [(v["at"], v["at"] + (v.get("seconds") or 1.4)) for v in views[1:]]
        for a in c.get("areas") or []:
            out.append((a["at"], a["at"] + 0.5))
            if a.get("to"):
                out.append((a["to"]["at"], a["to"]["at"] + a["to"]["seconds"]))
        out += [(x["at"], x["at"] + 0.7) for key in ("arrows", "countries", "points") for x in c.get(key) or []]
        return out + [(x["until"], x["until"] + 0.4) for key in ("areas", "arrows") for x in c.get(key) or [] if x.get("until") is not None]
    if t == "ocean_section":
        out = [(0.0, 0.0)]
        for key in ("warm", "views"):
            steps = sorted(c.get(key) or [], key=lambda s: s["at"])
            out += [(s["at"], s["at"] + (s.get("seconds") or 1.6)) for s in steps[1:]]
        for m in c.get("marks") or []:
            out.append((m["at"], m["at"] + 0.8))
            if m.get("until") is not None:
                out.append((m["until"], m["until"] + 0.6))
        return out
    if t == "line_chart":
        out = [(s["at"], s["at"] + s["seconds"]) for s in c["series"]]
        out += [(m["at"], m["at"] + 0.6) for m in c.get("marks") or []]
        return out + ([(c["threshold"]["at"], c["threshold"]["at"] + 0.8)] if c.get("threshold") else [])
    if t == "bar_chart":
        return [(b["at"], b["at"] + 0.9) for b in c["bars"]]
    if t == "big_number":
        out = [(c["at"], c["at"] + (c.get("seconds") or 1.4))]
        return out + ([(c["compare"]["at"], c["compare"]["at"] + 0.5)] if c.get("compare") else [])
    if t == "scale":
        return [(i["at"], i["at"] + 0.6) for i in c["items"]]
    if t == "chapter":
        return [(0.0, 1.0)]
    if t == "roadmap":
        return [(c["at"], c["at"] + 1.2)]
    if t == "agenda":
        return [(0.0, 0.2), (c.get("at") or 0.15, (c.get("at") or 0.15) + 0.8)] if c.get("current") else [(0.0, 0.2)] + [(k["at"], k["at"] + 0.55) for k in c["chapters"]]
    if t == "stairs":
        out = [(0.0, 0.2)] + [(s["at"], s["at"] + 0.75) for s in c["steps"] if s.get("at") is not None]
        return out + ([(c["backAt"], c["backAt"] + 1.7)] if c.get("backAt") is not None else [])
    if t == "status_board":
        return [(x["at"], x["at"] + 0.4) for key in ("known", "unknown") for x in c[key]]
    if t == "cause_chain":
        return [(s["at"], s["at"] + 0.4) for s in c["steps"]] + ([(c["loopAt"], c["loopAt"] + 1.0)] if c.get("loopAt") is not None else [])
    if t == "cards":
        out = [(k["at"], k["at"] + 0.45) for k in c["cards"]] + [(s["at"], s["at"] + 0.4) for s in c.get("spotlight") or []]
        return out + [(k["noteAt"], k["noteAt"] + 0.35) for k in c["cards"] if k.get("noteAt") is not None]
    if t == "print":
        return [(0.0, 0.45)] + [(x["at"], x["at"] + 0.4) for x in c.get("lines") or []]
    if t == "feed":
        out = [(x["at"], x["at"] + (x.get("seconds") or 0.3)) for x in c["clips"]] + [(x["at"], x["at"] + 0.3) for x in c.get("lines") or []]
        out += [(c[key], c[key] + 0.6) for key in ("quietAt", "offAt") if c.get(key) is not None]
        return out + ([(c["photo"]["at"], c["photo"]["at"] + 0.5)] if c.get("photo") else [])
    if t == "wall":
        return [(c["at"], c["at"] + c["seconds"])] + ([(c["note"]["at"], c["note"]["at"] + 0.4)] if c.get("note") else [])
    if t == "endings":  # the feed goes on by itself
        return [(x["at"], x["at"] + 1.3) for x in c["things"]] + [(c["feed"]["at"], c["feed"]["at"] + 1.4)]
    if t == "word_test":
        out = [(w["at"], w["at"] + 0.6) for w in c["words"]] + [(w["press"], w["press"] + 0.4) for w in c["words"] if w.get("press") is not None]
        return out + ([(c["score"]["at"], c["score"]["at"] + 0.9)] if c.get("score") else [])
    if t == "voices":
        return [(c[key]["at"], c[key]["at"] + c[key]["seconds"]) for key in ("loud", "calm")] + [(n["at"], n["at"] + 0.3) for n in c.get("notes") or []]
    if t == "brain":
        out = [(0.0, 0.0)] + [(v["at"], v["at"] + (v.get("seconds") or 1.8)) for v in sorted(c["views"], key=lambda v: v["at"])[1:]]
        out += [(c[key]["at"], c[key]["at"] + (c[key].get("seconds") or 0.7)) for key in ("front", "ages", "spots") if c.get(key)]
        return out + [(x["at"], x["at"] + 0.4) for x in c.get("lines") or []]
    if t == "star":
        return [(c["at"], c["at"] + 0.5)] + [(x["at"], x["at"] + 0.4) for x in c["lines"]]
    if t == "credits":  # rows follow each other on their own
        n = sum(len(s["rows"]) for s in c["sections"])
        return [(0.0, 0.6 + 0.09 * n)]
    return [(c["at"], c["at"] + 0.4)]


def graphic_problems(graphic: dict[str, Any], duration: float) -> list[str]:
    """Return what is wrong with the scene; ``[]`` means it can be rendered."""
    template = graphic.get("template")
    if template not in TEMPLATES:
        return [f"unknown template {template!r}; use one of {', '.join(TEMPLATES)}"]
    problems: list[str] = []
    source = str(graphic.get("source") or "")
    if template in NEEDS_SOURCE and not source.strip():
        problems.append("source: say where the facts come from, with a date")
    if len(source) > SOURCE_MAX_CHARS:
        problems.append(f"source: longer than {SOURCE_MAX_CHARS} characters")
    try:
        moves = sorted(events(graphic))
        problems += _content_problems(template, graphic["content"])
    except (KeyError, TypeError, IndexError) as exc:
        return [*problems, f"{template}: content is missing or malformed: {exc}"]

    late = [round(b, 2) for a, b in moves if b > duration + 0.05]
    if late:
        problems.append(f"still building when the scene ends ({duration:.1f}s): {late}")
    limit, reach = MAX_GAP.get(template, MAX_STILL_SECONDS), 0.0
    for a, b in moves:
        if a - reach > limit + 0.05:
            problems.append(f"nothing new from {reach:.1f}s to {a:.1f}s (at most {limit:g}s)")
        reach = max(reach, b)
    if duration - reach > limit + 0.05:
        problems.append(f"nothing new from {reach:.1f}s to the end (at most {limit:g}s)")
    return problems


def _content_problems(template: str, c: dict[str, Any]) -> list[str]:
    problems: list[str] = []

    def fits(name: str, text: str, limit: int) -> None:
        if len(str(text)) > limit:
            problems.append(f"{name}: longer than {limit} characters: {text!r}")

    if template in ("map", "globe"):
        if not c["views"]:
            problems.append("views: at least one camera position")
        names = country_names()
        for x in c.get("countries") or []:
            if names and x["name"] not in names:
                problems.append(f"countries: the map has no {x['name']!r}")
        for key in ("areas", "arrows", "countries", "points"):
            for x in c.get(key) or []:
                fits(f"{key} label", x.get("label") or "", 30)
        for v in c["views"]:
            low, high = (1, 8) if template == "map" else (0.7, 2.2)
            if not low <= v["zoom"] <= high:
                problems.append(f"views: zoom is {low} to {high}; there are no street-level maps")
        if template == "globe":
            for x in c.get("countries") or []:
                if x.get("label") and ("lon" not in x or "lat" not in x):
                    problems.append(f"countries: the label of {x['name']!r} needs lon and lat")
    elif template == "ocean_section":
        if not c["warm"]:
            problems.append("warm: say where the warm water sits")
        for s in c["warm"]:
            if not (-1 <= s["x"] <= 1 and 0 < s["width"] <= 1):
                problems.append("warm: x is -1 (west coast) to 1 (east coast), width above 0 and up to 1")
        fits("west", c["west"], 14)
        fits("east", c["east"], 14)
        for m in c.get("marks") or []:
            if m["kind"] not in SECTION_MARKS:
                problems.append(f"marks: {m['kind']!r} is not one of {', '.join(SECTION_MARKS)}")
            fits("mark label", m.get("label") or "", 26)
    elif template == "line_chart":
        fits("title", c["title"], 52)
        if len(c["series"]) > 4:
            problems.append("series: at most 4 lines")
        for s in c["series"]:
            fits("series name", s["name"], 14)
            xs = [p[0] for p in s["points"]]
            if len(xs) < 2 or xs != sorted(xs):
                problems.append(f"{s['name']}: needs at least 2 points in x order")
            if any(not c["yMin"] <= p[1] <= c["yMax"] for p in s["points"]):
                problems.append(f"{s['name']}: a value lies outside the axis ({c['yMin']} to {c['yMax']})")
    elif template == "bar_chart":
        fits("title", c["title"], 52)
        if not 2 <= len(c["bars"]) <= 7:
            problems.append("bars: 2 to 7")
        for b in c["bars"]:
            fits("bar label", b["label"], 36)
            if b["value"] < 0:
                problems.append(f"{b['label']}: bars start at zero, so negative values need a line chart")
    elif template == "big_number":
        fits("label", c["label"], 90)
        fits("compare", (c.get("compare") or {}).get("text") or "", 70)
    elif template == "scale":
        fits("title", c["title"], 52)
        if not 2 <= len(c["items"]) <= 4 or any(i["value"] <= 0 for i in c["items"]):
            problems.append("items: 2 to 4 values above zero")
    elif template == "chapter":
        fits("title", c["title"], 48)
        if not 1 <= c["number"] <= c["total"]:
            problems.append("number: must be between 1 and total")
    elif template == "status_board":
        if not str(c["asOf"]).strip():
            problems.append("asOf: the date these facts were last checked")
        for key in ("known", "unknown"):
            if not 1 <= len(c[key]) <= 3:
                problems.append(f"{key}: 1 to 3 lines")
            for x in c[key]:
                fits(key, x["text"], 62)
    elif template == "cause_chain":
        if not 3 <= len(c["steps"]) <= 5:
            problems.append("steps: 3 to 5")
        if [s["at"] for s in c["steps"]] != sorted(s["at"] for s in c["steps"]):
            problems.append("steps: a cause has to appear before its effect")
        for s in c["steps"]:
            fits("step", s["text"], 34)
    elif template == "roadmap":
        if not 2 <= len(c["steps"]) <= 6 or not 1 <= c["current"] <= len(c["steps"]):
            problems.append("steps: 2 to 6, and current must be one of them")
        for s in c["steps"]:
            fits("step", s, 26)
    elif template == "agenda":
        if not 2 <= len(c["chapters"]) <= 6 or not 0 <= (c.get("current") or 0) <= len(c["chapters"]):
            problems.append("chapters: 2 to 6, and current must be one of them")
        fits("title", c.get("title") or "", 40)
        for k in c["chapters"]:
            fits("name", k["name"], 18)
            fits("title", k.get("title") or "", 34)
    elif template == "stairs":
        if not 2 <= len(c["steps"]) <= 6:
            problems.append("steps: 2 to 6")
        fits("title", c.get("title") or "", 44)
        given = [s.get("at") is not None for s in c["steps"]]
        if given != sorted(given, reverse=True):
            problems.append("steps: one cannot be reached before the step in front of it")
        for s in c["steps"]:
            fits("label", s["label"], 12)
            fits("step", s["text"], 18)
            fits("amount", s.get("amount") or "", 12)
            if not 0 <= s["level"] <= 1:
                problems.append(f"{s['text']}: level is 0 (nothing left) to 1 (all of it)")
    elif template == "cards":
        if not 2 <= len(c["cards"]) <= 4:
            problems.append("cards: 2 to 4")
        fits("title", c.get("title") or "", 52)
        for k in c["cards"]:
            fits("name", k["name"], 24)
            fits("note", k.get("note") or "", 44)
        if any(not 0 <= s["card"] < len(c["cards"]) for s in c.get("spotlight") or []):
            problems.append("spotlight: no such card")
    elif template == "print":
        if not 0.4 <= float(c["ratio"]) <= 2.4:
            problems.append("ratio: width divided by height of the photo, 0.4 to 2.4")
        if len(c.get("lines") or []) > 3:
            problems.append("lines: at most 3")
        for x in c.get("lines") or []:
            fits("line", x["text"], 18)
    elif template == "feed":
        times = [k["at"] for k in c["clips"]]
        if not times or times[0] != 0 or times != sorted(times):
            problems.append("clips: the first one is there at 0, the others follow in order")
        if any(b - a < 0.4 for a, b in zip(times, times[1:])):
            problems.append("clips: under 0.4 s apart; faster swipes flicker, which can harm people with epilepsy")
        for k in c["clips"]:
            fits("clip text", k.get("text") or "", 56)
        for x in c.get("lines") or []:
            fits("line", x["text"], 60 if x.get("tone") == "small" else 24)
        if c.get("lines") and c.get("photo"):
            problems.append("lines and photo use the same place; keep one")
    elif template == "wall":
        fits("label", c["label"], 26)
        fits("note", (c.get("note") or {}).get("text") or "", 60)
        if not 10 <= c["count"] <= 600 or len(c["images"]) < 3:
            problems.append("wall: 10 to 600 tiles and at least 3 different pictures")
    elif template == "endings":
        if not 1 <= len(c["things"]) <= 2:
            problems.append("things: one or two that end, beside the feed")
        for x in [*c["things"], c["feed"]]:
            fits("name", x["name"], 16)
            fits("end", x["end"], 22)
    elif template == "word_test":
        times = [w["at"] for w in c["words"]]
        if times != sorted(times) or any(b - a < 0.35 for a, b in zip(times, times[1:])):
            problems.append("words: in order and at least 0.35 s apart")
        for w in c["words"]:
            fits("word", w["text"], 10)
            if w.get("press") is not None and (not w.get("target") or w["press"] < w["at"]):
                problems.append(f"{w['text']}: only a target word is pressed, after it shows up")
        if len(c["keys"]) != 3:
            problems.append("keys: word, not a word, and the special key")
        if c.get("score"):
            fits("score label", c["score"]["label"], 40)
            if not 0 <= c["score"]["share"] <= 100:
                problems.append("score: share is 0 to 100 percent")
    elif template == "voices":
        for key in ("loud", "calm"):
            fits(f"{key} text", c[key]["text"], 64)
            if len(c[key]["levels"]) < 20 or not any(c[key]["melody"]):
                problems.append(f"{key}: levels and melody come from the recording; use lib/voice_shape.py")
        for n in c.get("notes") or []:
            fits("note", n["text"], 24)
    elif template == "brain":
        if not c["views"]:
            problems.append("views: at least one camera position")
        fits("front label", (c.get("front") or {}).get("label") or "", 30)
        for x in c.get("lines") or []:
            fits("line", x["text"], 80)
        if c.get("ages") and not c["ages"]["from"] < c["ages"]["done"][0] <= c["ages"]["done"][1] <= c["ages"]["to"]:
            problems.append("ages: from, done and to must follow each other")
        if c.get("lines") and (c.get("front") or {}).get("label"):
            problems.append("lines and the front label use the same place; keep one")
    elif template == "star":
        fits("title", c["lines"][0]["text"], 18)
        for x in c["lines"][1:]:
            fits("line", x["text"], 60)
    elif template == "credits":
        if not c["sections"] or any(s["kind"] not in ("sources", "media") or not s["rows"] for s in c["sections"]):
            problems.append("sections: sources and media, each with rows; build them with lib/end_card.py")
        for s in c["sections"]:
            for r in s["rows"]:
                fits("name", r["name"], 70)
        fits("note", c.get("note") or "", 70)
    elif template == "claim":
        fits("claim", c["claim"], 120)
        fits("reason", c.get("reason") or "", 110)
        if c["status"] not in CLAIM_STATUS:
            problems.append(f"status: one of {', '.join(CLAIM_STATUS)}")
    return problems


def cue_problems(graphic: dict[str, Any], cues: dict[str, float], tolerance: float = 0.25) -> list[str]:
    """``cues``: cue word -> when it is spoken, from the word timings. Something has to start within ``tolerance`` of each."""
    starts = [a for a, _ in events(graphic)]
    return [f"nothing starts on '{word}' at {at:.2f}s" for word, at in cues.items() if not any(abs(a - at) <= tolerance for a in starts)]
