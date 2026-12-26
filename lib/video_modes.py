"""News and science modes: what a script, its facts and its scenes must have. Limits: ``config/topic-tutorial/video_modes.yaml``.

``mode_problems`` returns plain sentences; ``[]`` means the video keeps to its mode.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any
from urllib.parse import urlparse

import yaml

CONFIG = Path(__file__).resolve().parents[1] / "config/topic-tutorial/video_modes.yaml"


def load_modes(path: Path | str = CONFIG) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _when(text: Any) -> datetime | None:
    text = str(text)
    text += {4: "-01-01", 7: "-01"}.get(len(text), "")  # a source that gives only the year or the month
    try:
        found = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def _outlet(url: Any) -> str:
    host = (urlparse(str(url)).hostname or "").removeprefix("www.")
    parts = host.split(".")
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "gov", "gob", "go", "ac", "net") else 2
    return ".".join(parts[-keep:])


def _url(fact: dict[str, Any]) -> str:
    ref = fact.get("source_ref")
    return fact.get("source_url") or (ref.get("url") if isinstance(ref, dict) else "") or ""


def mode_problems(script: dict[str, Any], fact_sheet: dict[str, Any], cuts: list[dict[str, Any]] | None = None, *,
                  now: datetime | None = None, modes: dict[str, Any] | None = None) -> list[str]:
    """Run after the script (without ``cuts``) and again before the render, with them. ``now`` is the publishing time."""
    meta = script.get("metadata") or {}
    mode = meta.get("mode")
    if mode in (None, "tutorial"):
        return []
    modes = modes or load_modes()
    if mode not in modes:
        return [f"mode: {mode!r} is not one of {', '.join(modes)}"]
    rules, problems, now = modes[mode], [], now or datetime.now(timezone.utc)
    sections = sorted(script["sections"], key=lambda s: s["start_seconds"])

    total = sections[-1]["end_seconds"] - sections[0]["start_seconds"]
    low, high = rules["seconds"]
    if not low <= total <= high:
        problems.append(f"{mode} runs {low} to {high} s, this is {total:.0f} s")
    pace = sum(len(s["text"].split()) for s in sections) / total * 60
    low, high = rules["words_per_minute"]
    if not low <= pace <= high:
        problems.append(f"pace: {pace:.0f} words a minute, {mode} wants {low} to {high}")

    roles = meta.get("roles") or {}
    starts = {role: next((s["start_seconds"] for s in sections if roles.get(s["id"]) == role), None) for role in rules["parts"]}
    if missing := [role for role, at in starts.items() if at is None]:
        problems.append(f"parts missing: {', '.join(missing)} (set metadata.roles)")
    present = [at for at in starts.values() if at is not None]
    if present != sorted(present):
        problems.append(f"parts out of order, expected {', '.join(rules['parts'])}")
    first = starts[rules["parts"][0]]
    if first is not None and first > rules["first_part_within_seconds"]:
        problems.append(f"{rules['parts'][0]} starts at {first:.0f} s, it belongs in the first {rules['first_part_within_seconds']} s")

    facts, limits = fact_sheet.get("facts") or [], rules["key_facts"]
    key = [f for f in facts if f.get("key_claim")]
    by_id = {f["fact_id"]: f for f in facts}
    if not key:
        problems.append("fact sheet: mark the key claims (key_claim: true)")
    if "max_age_days" in limits:
        for f in key:
            published = _when(f.get("published_at"))
            if published is None:
                problems.append(f"{f['fact_id']}: key claim without a published_at date")
            elif now - published > timedelta(days=limits["max_age_days"] + 1):  # a date without an hour counts as its whole day
                problems.append(f"{f['fact_id']}: published {(now - published).days} days ago, news allows {limits['max_age_days']}")
            outlets = {_outlet(u) for u in [_url(f), *(_url(by_id[c]) if c in by_id else c for c in f.get("corroborated_by") or [])]} - {""}
            if len(outlets) < limits["independent_outlets"]:
                problems.append(f"{f['fact_id']}: only {', '.join(sorted(outlets)) or 'no outlet'} says this, news needs {limits['independent_outlets']} independent outlets")
        old = [f["fact_id"] for f in facts if (seen := _when(f.get("retrieved_at"))) is None or now - seen > timedelta(hours=limits["recheck_within_hours"])]
        if old:
            problems.append(f"look these facts up again before publishing, the story may have moved: {', '.join(old)}")
    if "primary_share" in limits and facts:
        share = sum(f.get("source_type") == "primary" for f in facts) / len(facts)
        if share < limits["primary_share"]:
            problems.append(f"{share:.0%} of the facts come from a primary source, science needs {limits['primary_share']:.0%} (source_type: primary)")

    if cuts:
        shown = {(c.get("graphic") or {}).get("template") for c in cuts}
        if not shown & set(rules["needs_graphic"]):
            problems.append(f"no scene of the kind {' or '.join(rules['needs_graphic'])}")
        shot, (low, high) = median(c["out_seconds"] - c["in_seconds"] for c in cuts), rules["typical_shot_seconds"]
        if not low <= shot <= high:
            problems.append(f"half of the shots are longer than {shot:.1f} s, {mode} wants a typical shot of {low} to {high} s")
        boards = [c["graphic"]["content"] for c in cuts if (c.get("graphic") or {}).get("template") == "status_board"]
        if mode == "news" and any(str(now.year) not in str(b.get("asOf")) for b in boards):
            problems.append("status_board: asOf must carry the date with its year")
    return problems
