"""Check an ``app_scene`` (imitation app screen) before it is rendered: targets, timing, pace and the closing "receipt".

Mirrors the timing in ``remotion-composer/src/components/capture/``. All times are seconds from the start of the scene.
"""

from __future__ import annotations

from typing import Any

TEMPLATES = ("chat", "editor", "terminal", "browser", "repo", "dashboard", "windows", "control", "before_after")
STEP_KINDS = {"focus": 2.4, "click": 0.55, "keys": 2.0, "badge": 2.0, "note": 2.5, "speed": 2.0, "wide": 0.8}
NEEDS_RECEIPT = {"chat", "editor", "terminal", "browser", "repo", "dashboard"}
CUED = {"chat", "terminal"}  # content appears line by line, so a target exists only from its own time on
MAX_STILL_SECONDS = 7.0
MIN_CHANGES_PER_MINUTE = 15.0
EDITOR_MAX_LINES, EDITOR_MAX_CHARS, TERMINAL_MAX_CHARS = 17, 68, 78


def _content_events(template: str, c: dict[str, Any]) -> list[tuple[float, float]]:
    """(start, end) of everything the content itself animates."""
    if template == "chat":
        out = []
        for m in c.get("messages", []):
            secs = m.get("seconds") or min(4.0, len(m["text"]) / 70)
            out.append((m["at"] - secs, m["at"]) if m["role"] == "user" else (m["at"], m["at"] + secs))
        return out
    if template == "terminal":
        return [(ln["at"], ln["at"] + (ln.get("seconds") or (len(ln["text"]) * 0.045 if ln["kind"] == "cmd" else 0.15))) for ln in c.get("lines", [])]
    if template == "editor":
        return [(c["type"]["at"], c["type"]["at"] + c["type"]["seconds"])] if c.get("type") else []
    if template == "browser":
        return [(c["typeAt"], c["typeAt"] + 1.7)] if c.get("typeAt") is not None else []
    if template == "dashboard":
        tiles = [(t.get("at", max(0, i * 0.25 - 0.4)), t.get("at", i * 0.25 - 0.4) + 0.4) for i, t in enumerate(c.get("tiles", []))]
        return tiles + [(b.get("at", 0.3 + i * 0.2), b.get("at", 0.3 + i * 0.2) + 0.6) for i, b in enumerate(c.get("bars") or [])]
    if template == "windows":
        return [(w["at"], w["at"] + 0.45) for w in c.get("windows", [])]
    if template in ("control", "before_after"):
        return [(c["at"], c["at"] + (c.get("seconds") or 1.2))]
    return []


def targets(app: dict[str, Any]) -> dict[str, float]:
    """Target name -> the time from which it is on screen."""
    t, c = app["template"], app["content"]
    out: dict[str, float] = {}
    if t == "chat":
        out = {f"message:{i}": m["at"] for i, m in enumerate(c["messages"], 1)} | {"composer": 0.0}
    elif t == "terminal":
        out = {f"line:{i}": ln["at"] for i, ln in enumerate(c["lines"], 1)}
    elif t == "editor":
        ty = c.get("type")
        for i in range(1, len(c["code"].split("\n")) + 1):
            out[f"line:{i}"] = ty["at"] + ty["seconds"] if ty and ty["from"] <= i <= ty["to"] else 0.0
        out |= {f"file:{f}": 0.0 for f in c.get("files") or []}
    elif t == "browser":
        out = {"address": 0.0, "page": 0.0} | {k: 0.0 for k in c.get("regions") or {}}
    elif t == "repo":
        shown = c["files"][: 6 if c.get("readme") else 11]
        out = {k: 0.0 for k in ("repo", "description", "files", "code_button")} | {f"file:{f['name']}": 0.0 for f in shown}
        out |= ({"readme": 0.0} if c.get("readme") else {}) | ({"stars": 0.0} if c.get("stars") else {})
    elif t == "dashboard":
        out = {f"tile:{i}": 0.0 for i in range(1, len(c["tiles"]) + 1)}
        out |= {f"bar:{i}": 0.0 for i in range(1, len(c.get("bars") or []) + 1)} | ({"bars": 0.0} if c.get("bars") else {})
    elif t == "windows":
        return {f"window:{i}": w["at"] for i, w in enumerate(c["windows"], 1)}
    elif t == "control":
        return {"control": 0.0}
    elif t == "before_after":
        return {"before": 0.0, "after": 0.0}
    return out | {"window": 0.0}


def app_problems(app: dict[str, Any], duration: float) -> list[str]:
    """Return what is wrong with the scene; ``[]`` means it can be rendered."""
    template = app.get("template")
    if template not in TEMPLATES:
        return [f"unknown template {template!r}; use one of {', '.join(TEMPLATES)}"]
    problems: list[str] = []
    try:
        known, events = targets(app), _content_events(template, app["content"])
    except (KeyError, TypeError) as exc:
        return [f"{template}: content is missing {exc}"]

    c, steps = app["content"], app.get("steps") or []
    if template == "editor":
        lines = c["code"].split("\n")
        if len(lines) > EDITOR_MAX_LINES or max(map(len, lines)) > EDITOR_MAX_CHARS:
            problems.append(f"editor: show at most {EDITOR_MAX_LINES} lines of {EDITOR_MAX_CHARS} characters")
    if template == "terminal" and any(len(ln["text"]) > TERMINAL_MAX_CHARS for ln in c["lines"]):
        problems.append(f"terminal: a line is longer than {TERMINAL_MAX_CHARS} characters")

    for i, s in enumerate(steps):
        kind = s.get("kind")
        if kind not in STEP_KINDS or not isinstance(s.get("at"), (int, float)):
            problems.append(f"step {i + 1}: needs a known kind and a time")
            continue
        events.append((s["at"], s["at"] + (s.get("seconds") or STEP_KINDS[kind])))
        if kind in ("focus", "click", "note"):
            if s.get("target") not in known:
                problems.append(f"step {i + 1}: no target {s.get('target')!r}; this scene has {', '.join(sorted(known))}")
            elif s["at"] < known[s["target"]]:
                problems.append(f"step {i + 1}: {s['target']} appears at {known[s['target']]:.1f}s, after the {kind} at {s['at']:.1f}s")
    late = [round(a, 2) for a, _ in events if a >= duration]
    if late:
        problems.append(f"starts after the scene ends ({duration:.1f}s): {late}")
    if any(b < 0 for b, _ in events):
        problems.append("something would have to start before the scene; move it later")

    # Pace: a step holding a focus box is still, so only its first moments count as movement.
    reach = 0.0
    for a, b in sorted((a, min(b, a + 0.8) if (a, b) not in _content_events(template, c) else b) for a, b in events):
        if a - reach > MAX_STILL_SECONDS:
            problems.append(f"nothing happens from {reach:.1f}s to {a:.1f}s")
        reach = max(reach, b)
    if duration - reach > MAX_STILL_SECONDS:
        problems.append(f"nothing happens from {reach:.1f}s to the end")
    if duration >= 4 and changes_per_minute(app, duration) < MIN_CHANGES_PER_MINUTE:
        problems.append(f"only {changes_per_minute(app, duration):.0f} changes a minute; at least {MIN_CHANGES_PER_MINUTE:.0f}")

    if template in NEEDS_RECEIPT:
        focus = [s for s in steps if s.get("kind") == "focus" and isinstance(s.get("at"), (int, float))]
        last = max(focus, key=lambda s: s["at"], default=None)
        wide_after = last and any(s.get("kind") == "wide" and s["at"] > last["at"] for s in steps)
        if not last or wide_after or last["at"] + (last.get("seconds") or 2.4) < duration - 0.1 or duration - last["at"] < 1.2:
            problems.append("end on the receipt: the last focus must hold the key line or result for at least 1.2 s, to the end of the scene")
    return problems


def changes_per_minute(app: dict[str, Any], duration: float) -> float:
    starts = sorted([a for a, _ in _content_events(app["template"], app["content"])] + [s["at"] for s in app.get("steps") or []])
    distinct = [a for i, a in enumerate(starts) if i == 0 or a - starts[i - 1] >= 0.25]
    return len(distinct) / duration * 60 if duration > 0 else 0.0
