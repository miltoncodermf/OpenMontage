"""Three opening lines for a video, checked and scored, for the owner to pick from.

The agent writes the lines; this module makes no model call. Options, one set for each language:

    {"subject": "El Niño", "language": "en",
     "options": [{"id": "a", "hook_type": "number", "text": "El Niño threatens over two million hectares of rice in the Philippines.",
                  "claim": "El Niño threatens over two million hectares of rice",  # the part of the text that makes the point
                  "fact_ids": ["f05"],                                             # facts in fact_sheet.json that state it
                  "payoff": "s14"}]}                                               # the later script section that delivers on it

1. ``package_problems`` refuses lines that break a rule. ``score`` ranks the ones that pass.
2. ``pick_options`` makes the cards for ``approval_page.pick_section``, best first; ``approval_page.picked`` reads the answer.
3. ``use_hook`` puts the chosen line at the start of the script, before the voice is recorded.

The score says how well a line follows the rules in ``config/topic-tutorial/hook_rules.yaml``. It does not predict views.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

from lib.content_checks import find_numbers, load_policy, number_problems
from lib.localized_version import chinese_numbers
from lib.thumbnails import names_subject

RULES = Path(__file__).resolve().parents[1] / "config/topic-tutorial/hook_rules.yaml"
_HAN = re.compile(r"[\u4e00-\u9fff]")
_ZH_LOOSE = re.compile(r"[多余]|超过|逾|约|近|左右")


def load_rules(path: Path | str = RULES) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _plain(text: str) -> str:
    """Without the caption page marks of a Chinese narration, straight apostrophes."""
    return text.replace("|", "").replace("’", "'").strip()


def spoken_seconds(text: str, rules: dict[str, Any] | None = None) -> float:
    """About how long a text takes to say. Digits count as the words they are read as."""
    pace = (rules or load_rules())["pace"]
    text = _plain(text)
    han = len(_HAN.findall(text))
    rest = _HAN.sub(" ", text)
    numbers = re.findall(r"\d[\d,.]*", rest)
    digits = sum(max(1, len(re.findall(r"[1-9]", n)) + n.count(",") + n.count(".")) for n in numbers)
    words = len(re.findall(r"[^\W\d_]+(?:['-][^\W\d_]+)*", rest))
    if han:
        return (han + 1.7 * digits + 2 * words) / pace["zh"]
    return (words + digits) / pace["en"]


def _said_by(text: str, part: str, rules: dict[str, Any]) -> float | None:
    """Seconds until ``part`` has been said, None when it is not in the text."""
    text, part = _plain(text), _plain(part)
    at = text.casefold().find(part.casefold()) if part else -1
    return None if at < 0 else spoken_seconds(text[:at + len(part)], rules)


def _subject_said_by(text: str, subject: str, rules: dict[str, Any]) -> float | None:
    """The shortest start of the text that names the subject, accents and capitals aside."""
    text = _plain(text)
    ends = [m.end() for m in re.finditer(r"[\u4e00-\u9fff]|[^\W_]+", text)]
    return next((spoken_seconds(text[:e], rules) for e in ends if names_subject(text[:e], subject)), None)


def _cited(option: dict[str, Any], fact_sheet: dict[str, Any]) -> list[dict[str, Any]]:
    wanted = option.get("fact_ids") or []
    return [f for f in fact_sheet.get("facts", []) if f["fact_id"] in wanted]


def _chinese_number_problems(text: str, facts: list[dict[str, Any]]) -> list[str]:
    known = [n for f in facts for n in find_numbers(f["claim"])]
    said = chinese_numbers(re.sub(r"(?<=[\d一二两三四五六七八九十百千])[多余](?=[百千万亿])", "", text))
    problems = []
    for n in sorted(said):
        if n < 1 and n * 100 in said:
            continue  # a fraction is listed twice, as 0.25 and 25
        spread = 0.25 if _ZH_LOOSE.search(text) else 0.0
        near_quarter = 1.5 if n / 100 in said else 0.0
        if not any(abs(k["value"] - n) <= max(spread * n, near_quarter, 1e-6 * n) for k in known):
            problems.append(f"no cited fact backs {n:,.10g}")
    return problems


def line_problems(option: dict[str, Any], subject: str, fact_sheet: dict[str, Any], *, rules: dict[str, Any] | None = None) -> list[str]:
    """Every rule one opening breaks. A line that is not one of the options, such as the present opening, can be tested too."""
    rules = rules or load_rules()
    text, limit, problems = _plain(option.get("text") or ""), rules["seconds"], []
    if not text:
        return ["no text"]
    if (total := spoken_seconds(text, rules)) > rules["max_seconds"]:
        problems.append(f"takes about {total:.1f} s to say, at most {rules['max_seconds']}")
    when = _subject_said_by(text, subject, rules)
    if when is None or when > limit:
        problems.append(f"does not name {subject} in the first {limit} s" + (f" (only after about {when:.1f} s)" if when else ""))
    claimed = _said_by(text, option.get("claim") or "", rules)
    if claimed is None:
        problems.append("`claim` must be the exact words of the text that make the point")
    elif claimed > limit:
        problems.append(f"gets to the point after about {claimed:.1f} s, at most {limit}")
    facts = _cited(option, fact_sheet)
    if missing := set(option.get("fact_ids") or []) - {f["fact_id"] for f in facts}:
        problems.append(f"not in the fact sheet: {', '.join(sorted(missing))}")
    if not facts:
        problems.append("makes no sourced claim: name the facts behind it in `fact_ids`")
    for f in facts:
        if not (f.get("source_ref") or f.get("source_url")) or not (f.get("published_at") or f.get("retrieved_at")):
            problems.append(f"{f['fact_id']} has no dated source")
        if f.get("untrusted_source") or f.get("confidence") == "low":
            problems.append(f"{f['fact_id']} is too weak a source for an opening")
    if facts:
        problems += _chinese_number_problems(text, facts) if _HAN.search(text) else \
            [p.partition(": ")[2] for p in number_problems([("", text)], {"facts": facts})]
        claims = " ".join(f["claim"] for f in facts)
        for rule in rules["superlatives"]:
            if (said := re.search(rule["said"], text, re.I)) and not re.search(rule["source"], claims, re.I):
                problems.append(f"the cited facts do not say {said.group()!r}")
    for pattern in rules["warm_up"]:
        if found := re.search(pattern, text, re.I):
            problems.append(f"warms up instead of starting: {found.group()!r}")
    for pattern in rules["clickbait"]:
        if found := re.search(pattern, text, re.I):
            problems.append(f"reads as clickbait: {found.group()!r}")
    if re.search(r"[!！]|[?？]{2,}|\.{3}|…", text):
        problems.append("reads as clickbait: exclamation marks, repeated question marks or dots")
    return problems


def package_problems(package: dict[str, Any], fact_sheet: dict[str, Any], script: dict[str, Any] | None = None, *,
                     rules: dict[str, Any] | None = None) -> list[str]:
    """``[]`` when the three options can be offered. With ``script``, each promise must be kept by a later section."""
    rules, options = rules or load_rules(), package.get("options") or []
    subject = str(package.get("subject") or "").strip()
    if not subject:
        return ["subject: say what the video is about"]
    problems = [] if len(options) == 3 else ["offer three openings"]
    types = [o.get("hook_type") for o in options]
    allowed = load_policy()["variety"]["hook_types"]
    problems += [f"{o.get('id')}: hook_type {o.get('hook_type')!r} is not one of {', '.join(allowed)}" for o in options if o.get("hook_type") not in allowed]
    if len(set(types)) < len(types):
        problems.append("two openings have the same hook type: differ in idea, not in wording")
    if len({o.get("id") for o in options}) < len(options):
        problems.append("two openings have the same id")
    chinese = package.get("language") == "zh"
    later = [s["id"] for s in (script or {}).get("sections", [])][1:]
    for o in options:
        problems += [f"{o.get('id')}: {p}" for p in line_problems(o, subject, fact_sheet, rules=rules)]
        if bool(_HAN.search(o.get("text") or "")) != chinese:
            problems.append(f"{o.get('id')}: is not in the language of this version")
        if script is not None and o.get("payoff") not in later:
            problems.append(f"{o.get('id')}: `payoff` must name the later section that delivers on it")
    return problems


def _falling(seconds: float, rule: dict[str, float], limit: float) -> int:
    late = min(1.0, max(0.0, (seconds - rule["best"]) / (limit - rule["best"])))
    return round(rule["max"] - late * (rule["max"] - rule["floor"]))


def score(option: dict[str, Any], subject: str, fact_sheet: dict[str, Any], *, recent_types: list[str] | None = None,
          rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """``{"total", "parts": {rule: points}, "point_at", "subject_at", "repeats"}`` for a line that breaks no rule."""
    rules = rules or load_rules()
    if problems := line_problems(option, subject, fact_sheet, rules=rules):
        raise ValueError("; ".join(problems))
    p, limit = rules["points"], rules["seconds"]
    point_at, subject_at = _said_by(option["text"], option["claim"], rules), _subject_said_by(option["text"], subject, rules)
    facts = _cited(option, fact_sheet)
    solid = [f.get("confidence") == "high" and bool(f.get("published_at")) for f in facts]
    numbers = chinese_numbers(option["text"]) if _HAN.search(option["text"]) else find_numbers(option["text"])
    superlative = any(re.search(r["said"], option["text"], re.I) for r in rules["superlatives"])
    parts = {"point": _falling(point_at, p["point"], limit), "subject": _falling(subject_at, p["subject"], limit),
             "sourced": round(p["sourced"]["max"] * (0.6 + 0.4 * sum(solid) / len(solid))),
             "concrete": p["concrete"]["max"] if numbers else round(p["concrete"]["max"] * (0.6 if superlative else 0.4))}
    repeats = option.get("hook_type") in (recent_types or [])
    return {"total": max(0, sum(parts.values()) - (15 if repeats else 0)), "parts": parts, "point_at": round(point_at, 1),
            "subject_at": round(subject_at, 1), "repeats": repeats}


def recent_hook_types(ledger: list[dict[str, Any]], video_id: str = "", rules: dict[str, Any] | None = None) -> list[str]:
    """Hook types of the last few videos in the ledger kept by ``lib.footage``."""
    used = [v["fingerprint"]["hook_type"] for v in ledger if v.get("video") != video_id and (v.get("fingerprint") or {}).get("hook_type")]
    return used[-int((rules or load_rules())["recent_videos"]):]


def ranked(package: dict[str, Any], fact_sheet: dict[str, Any], recent_types: list[str] | None = None) -> list[dict[str, Any]]:
    """The options with their ``score``, best first. Equal scores keep the order in which they were written."""
    scored = [{**o, "score": score(o, package["subject"], fact_sheet, recent_types=recent_types)} for o in package["options"]]
    return sorted(scored, key=lambda o: -o["score"]["total"])


def _source(fact: dict[str, Any]) -> str:
    ref = fact.get("source_ref") or {}
    url = ref.get("url") or fact.get("source_url") or ""
    name = re.sub(r"^https?://(?:www\.)?|/.*$", "", url) or Path(str(ref.get("file") or "")).name
    date = f"published {fact['published_at']}" if fact.get("published_at") else f"read {fact.get('retrieved_at')}"
    return f"{name}, {date}"


def pick_options(package: dict[str, Any], fact_sheet: dict[str, Any], script: dict[str, Any] | None = None,
                 recent_types: list[str] | None = None) -> list[dict[str, Any]]:
    """Cards for ``approval_page.pick_section``, best first, each with its score, timing and source."""
    if problems := package_problems(package, fact_sheet, script):
        raise ValueError("; ".join(problems))
    cards = []
    for i, o in enumerate(ranked(package, fact_sheet, recent_types)):
        s, facts = o["score"], _cited(o, fact_sheet)
        notes = [f"Makes its point after about {s['point_at']:g} s and names {package['subject']} after about {s['subject_at']:g} s."]
        notes += [f"In English: {o['english']}"] if o.get("english") else []
        notes += [f"Source: {f['claim']} ({_source(f)})" for f in facts]
        notes += ["A recent video opened the same way."] if s["repeats"] else []
        cards.append({"id": o["id"], "text": _plain(o["text"]), "label": f"{'Best score: ' if i == 0 else ''}{s['total']} of 100", "notes": notes,
                      "url": next((u for f in facts if (u := (f.get("source_ref") or {}).get("url") or f.get("source_url"))), None)})
    return cards


def use_hook(script: dict[str, Any], option: dict[str, Any]) -> dict[str, Any]:
    """The script with the chosen line first. An opening set earlier is replaced; the rest of the first section stays."""
    out = copy.deepcopy(script)
    first, meta = out["sections"][0], out.setdefault("metadata", {})
    old = (meta.get("hook") or {}).get("text")
    rest = first["text"].strip()
    if old and rest.startswith(old):
        rest = rest[len(old):].strip()
    first["text"] = option["text"].strip() + (("" if _HAN.search(option["text"]) else " ") + rest if rest else "")
    meta["hook"] = {k: option[k] for k in ("id", "text", "claim", "fact_ids", "payoff") if k in option}
    meta["hook_type"] = option["hook_type"]
    return out
