"""Decide whether a stock or archive result really shows what a narration line says.

Stock search falls back to ever looser queries, so its first hit is often about something else (a "privacy" line
illustrated by an unrelated photo) or decades old. Two gates fix that:

1. ``shortlist`` reads the metadata. Every ``must_show`` idea has to appear, otherwise the result is refused, however
   high the search engine ranked it. An empty shortlist means "use another kind of visual", never "take the best of a
   bad lot".
2. ``look_problems`` checks the agent's note after LOOKING at the file: a stranger must get the idea with no narration.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any

FREE_WORDS = ("public domain", "cc0", "cc by", "cc-by", "creative commons", "pexels", "pixabay", "unsplash", "mixkit", "pdm", "nasa")
NO_GO_LICENSES = ("-nc", " nc", "noncommercial", "non-commercial", "-nd", " nd", "noderiv", "all rights reserved")
OLD_WORDS = re.compile(r"\b(vintage|antique|retro|daguerreotype|sepia|prelinger|newsreel|circa)\b", re.I)
YEAR = re.compile(r"\b(1[89]\d{2}|20\d{2})(s?)\b")


def brief_problems(brief: dict[str, Any]) -> list[str]:
    """A brief says what must be IN the picture. Abstract nouns alone are what made the old picks miss."""
    problems = []
    if not str(brief.get("line") or "").strip():
        problems.append("line: the narration line is missing")
    groups = brief.get("must_show") or []
    if len(groups) < 2:
        problems.append("must_show: name at least two things a viewer must see (each a list of synonyms)")
    if any(not isinstance(g, (list, tuple)) or not g for g in groups):
        problems.append("must_show: every entry is a non-empty list of synonyms")
    if brief.get("era") not in ("current", "historical", "any"):
        problems.append("era: must be current, historical or any")
    return problems


def _fold(text: str) -> str:
    """Lower case without accents, so "El Nino" finds "El Niño"."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def _has(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_fold(term))}(?:s|es)?(?![a-z0-9])", _fold(text)) is not None


def newest_year(text: str, today: date | None = None) -> int | None:
    limit = (today or date.today()).year
    years = [int(y) + (9 if s else 0) for y, s in YEAR.findall(text)]
    years = [y for y in years if y <= limit + 9]
    return min(max(years), limit) if years else None


def judge(candidate: Any, brief: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Return ``{"score": 0..1, "refused": [reasons], "warnings": [...]}`` for a stock ``Candidate``."""
    today = today or date.today()
    extra = getattr(candidate, "extra", None) or {}
    title = str(extra.get("title") or "")
    text = f"{title} {candidate.source_tags}".replace("_", " ").lower()
    refused, warnings = [], []

    missing = [g[0] for g in brief["must_show"] if not any(_has(text, t) for t in g)]
    if missing:
        refused.append(f"does not mention: {', '.join(missing)}")
    bad = [t for t in brief.get("avoid") or [] if _has(text, t)]
    if bad:
        refused.append(f"shows something to avoid: {', '.join(bad)}")

    dated = str(extra.get("date") or "")
    year = newest_year(dated, today) or newest_year(text, today)
    max_age = int(brief.get("max_age_years") or 8)
    if brief["era"] == "current":
        if year and today.year - year > max_age:
            refused.append(f"dated {year}, older than {max_age} years")
        elif OLD_WORDS.search(text):
            refused.append("described as vintage or archive material")
        elif not year:
            warnings.append("no date found; check by eye that it looks current")

    lic = str(candidate.license or "").lower()
    if any(w in lic for w in NO_GO_LICENSES):
        refused.append(f"licence does not allow this use: {candidate.license}")
    elif not any(w in lic for w in FREE_WORDS):
        warnings.append(f"licence not recognised as open: {candidate.license or 'none given'}")
    if candidate.width and candidate.width < int(brief.get("min_width") or 1600):
        refused.append(f"only {candidate.width} px wide")

    in_title = sum(any(_has(title.replace('_', ' ').lower(), t) for t in g) for g in brief["must_show"]) / len(brief["must_show"])
    nice = brief.get("nice_to_show") or []
    bonus = sum(_has(text, t) for t in nice) / len(nice) if nice else 0.0
    fresh = 1.0 if year and today.year - year <= 3 else 0.0
    score = 0.0 if refused else round(0.5 + 0.25 * in_title + 0.15 * bonus + 0.10 * fresh, 3)
    return {"score": score, "refused": refused, "warnings": warnings, "year": year}


def shortlist(candidates: list[Any], brief: dict[str, Any], limit: int = 3, today: date | None = None) -> dict[str, Any]:
    """Top results for the agent to look at, plus why the others were refused."""
    problems = brief_problems(brief)
    if problems:
        raise ValueError("; ".join(problems))
    judged = [(c, judge(c, brief, today)) for c in candidates]
    keep = sorted((x for x in judged if not x[1]["refused"]), key=lambda x: -x[1]["score"])[:limit]
    return {
        "picks": [{"candidate": c, **v} for c, v in keep],
        "refused": [{"clip_id": c.clip_id, "reasons": v["refused"]} for c, v in judged if v["refused"]],
        "advice": "" if keep else "Nothing shows this line. Do not loosen must_show: use web evidence, a screen scene, a chart or a diagram.",
    }


def look_problems(asset: dict[str, Any]) -> list[str]:
    """Check the note the agent writes after opening the picture (``asset["visual_check"]``)."""
    aid = asset.get("asset_id") or asset.get("id")
    check = asset.get("visual_check") or {}
    problems = []
    if len(str(check.get("shows") or "").split()) < 4:
        problems.append(f"{aid}: visual_check.shows must describe what is actually in the picture")
    for key, why in (("clear_without_narration", "a viewer would not get the idea without the narration"),
                     ("looks_current", "it looks outdated for this line")):
        if check.get(key) is not True:
            problems.append(f"{aid}: {why}" if check.get(key) is False else f"{aid}: visual_check.{key} not answered")
    return problems
