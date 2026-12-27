"""A closing screen that names every source and every clip or picture a video used.

``build_credits`` reads the finished scenes, the asset manifest and the fact sheet, so the card lists what is really in the
video: an asset that was found but not used is left out, a clip without a record is a problem. ``add_end_card`` puts the
screen after the last scene. Dates and names come from the records; nothing is typed by hand except the names of outlets.
"""

from __future__ import annotations

import copy
import math
import re
import time
from pathlib import Path
from typing import Any

from lib.evidence import _short_date, asset_id, asset_type, outlet_from_url
from lib.research_contract import SOURCED_ASSET_TYPES

NAME_CHARS = 70
LINE_EM = 22  # width of a name on one line of the card; a Chinese character is 1
DENSE_EM = 27  # the same in small type, where a row is one running text
COLUMN = {"wide": 800, "tall": 1460}  # room for rows, in pixels of a 1080 screen; a tall card stacks both lists
HEADING = 115
MANY = 12  # more sources or more photos than this: small type, and the makers of the photos are named together
EARTH = Path(__file__).resolve().parents[1] / "remotion-composer/src/components/graphics/earth/earth-blue-marble.jpg"
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
_DATE = re.compile(rf"(?:^|,\s*|\s+)((?:\d{{1,2}}\s+)?(?:{_MONTH}\s+)?(?:19|20)\d\d)$")
_IMAGE_CREDIT = re.compile(r"(?:^|\.\s+)((?:Earth )?image): (.+)$", re.I)
_DRAWN = re.compile(r"^(?:Illustration(?:, not to scale)?\.?|This video\b.*)$", re.I)
_PHOTO_LABEL = re.compile(r"·\s*(?:CC0|CC BY[-\w. ]*|public domain)$|^photos? by ", re.I)


# --------------------------------------------------------------------------- what the video used

def _used_assets(cuts: list[dict[str, Any]], assets: list[dict[str, Any]]) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[str]]:
    """(asset, first scene that shows it), and what cannot be credited. Renders copy files, so a file also matches by name."""
    by_path: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}
    for a in assets:
        for path in {str(a[k]) for k in ("path", "page_image_path") if a.get(k)}:
            by_path[path] = a
            by_name.setdefault(Path(path).name, []).append(a)
    used: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    problems = []
    for cut in cuts:
        for value in _strings(cut):
            named = [by_path[value]] if value in by_path else by_name.get(Path(value).name, [])
            if len(named) > 1:
                problems.append(f"{cut.get('id')}: {Path(value).name!r} could be {', '.join(asset_id(a) for a in named)}; use the full path")
            for a in named[:1]:
                used.setdefault(asset_id(a), (a, cut))
            if not named and value == cut.get("source") and value:
                problems.append(f"{cut.get('id')}: {Path(value).name!r} is not in the asset manifest, so it cannot be credited")
    return list(used.values()), problems


def _strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
    return [s for child in children for s in _strings(child)]


# --------------------------------------------------------------------------- the two lists

def build_credits(props: dict[str, Any], asset_manifest: dict[str, Any], fact_sheet: dict[str, Any] | None = None, *,
                  outlets: dict[str, str] | None = None, fact_ids: set[str] | None = None, second_sources: bool = True) -> dict[str, Any]:
    """``{"sources", "media", "problems"}``; rows are ``{name, by, detail, picture, urls}``.

    ``outlets`` names the publisher of a website, for example ``{"wmo.int": "World Meteorological Organization"}``; a fact can
    carry its own ``outlet``. ``fact_ids`` limits the facts, for a short that uses only some of them. ``second_sources=False``
    leaves pages that only confirm a fact to the description, for a video with a long list. Build from the props in the
    original language, before they are translated.
    """
    cuts = [c for c in props["cuts"] if not _is_card(c)]
    used, problems = _used_assets(cuts, asset_manifest.get("assets", []))
    names = {outlet_from_url(str(a.get("source_url") or "")): str(a["outlet"])
             for a in asset_manifest.get("assets", []) if asset_type(a) == "web_evidence" and a.get("outlet")} | (outlets or {})
    sources: dict[str, dict[str, Any]] = {}
    media: dict[tuple[str, str], dict[str, Any]] = {}

    def cite(name: str, date: str = "", about: str = "", url: str = "") -> None:
        row = sources.setdefault(name.casefold(), {"name": name, "dates": [], "about": [], "urls": []})
        for key, value in (("dates", date), ("about", about), ("urls", url)):
            if value and value not in row[key]:
                row[key].append(value)

    photos: list[str] = []
    for a, cut in used:
        url = str(a.get("source_url") or "")
        if asset_type(a) == "web_evidence":
            whose, _, outlet = str(a.get("outlet") or outlet_from_url(url)).rpartition(", quoted by ")
            outlet, _, read = outlet.partition(", read ")
            cite(outlet, f"checked {read}" if read else _short_date(a.get("published_at")), whose, url)
        elif asset_type(a) == "spoken_quote":
            cite(str(a.get("outlet") or outlet_from_url(url)), _short_date(a.get("said_on")), url=url)
        elif asset_type(a) in SOURCED_ASSET_TYPES:
            photos += [asset_id(a)] if asset_type(a) == "sourced_image" else []
            if not a.get("attribution") or not a.get("license"):
                problems.append(f"{asset_id(a)}: the record has no {'attribution' if not a.get('attribution') else 'license'}")
            title, voice = str(a.get("title") or ""), ""
            if asset_type(a) == "spoken_clip":
                voice = f"{a.get('speaker')} ({_short_date(a.get('said_on'))})"
                title = title if len(title) <= NAME_CHARS else f"{a.get('speaker')}, {_short_date(a.get('said_on'))}"
            # Two shots of one film are one credit.
            media.setdefault((url or asset_id(a), title), {
                "name": _shorten(title or asset_id(a)), "by": str(a.get("attribution") or ""), "detail": str(a.get("license") or ""),
                # A sound recording has no picture of its own.
                **({} if asset_type(a) == "spoken_clip" and not a.get("width") else {"picture": {
                    "src": cut.get("source") or a["path"],
                    "seconds": 0 if asset_type(a) == "sourced_image" else round(float(cut.get("source_in_seconds") or 0) + 1, 2)}}),
                "urls": [url] if url else [], **({"photo": True} if asset_type(a) == "sourced_image" else {}), **({"voice": voice} if voice else {})})

    undated = []
    for cut in cuts:
        line = str((cut.get("graphic") or {}).get("source") or "").strip()
        if image := _IMAGE_CREDIT.search(line):
            line = line[: image.start()].strip()
            row = {"name": image[2], "by": "", "detail": image[1][0].upper() + image[1][1:], "urls": []}
            if "blue marble" in image[2].lower():
                row["picture"] = {"src": str(EARTH), "seconds": 0}
            media.setdefault(("", image[2]), row)
        if not line or _DRAWN.match(line):
            continue
        if _PHOTO_LABEL.search(line):  # the photo is in the other list, from its record
            if not photos:
                problems.append(f"{cut.get('id')}: {line!r} names a photo that is not in the asset manifest")
            continue
        for part in line.split("; "):
            date = _DATE.search(part)
            said = part[: date.start()] if date else part
            if ", quoted by " in said:
                about, _, name = said.partition(", quoted by ")
            else:
                name, _, about = said.partition(", ")
            if not date:
                undated.append((name, about))
            elif about == "read":  # the day somebody looked at a page that has no date
                cite(name, f"checked {_tidy_date(date[1])}")
            else:
                cite(name, _tidy_date(date[1]), about)

    for fact in (fact_sheet or {}).get("facts", []):
        if fact_ids is not None and fact["fact_id"] not in fact_ids:
            continue
        ref = fact.get("source_ref") or {}
        published = _short_date(fact.get("published_at"))
        checked = _short_date(fact.get("retrieved_at"))
        first = str(ref.get("url") or fact.get("source_url") or "")
        others = [u for u in fact.get("corroborated_by") or [] if str(u).startswith("http")]
        for url in [first, *(others if second_sources else [])]:
            host = outlet_from_url(url)
            name = (fact.get("outlet") if url == first else "") or names.get(host)
            if not name and host:
                name = host
                problems.append(f"{fact['fact_id']}: say who publishes {host} (outlets)")
            if name:  # one of the owner's own files has neither
                date = published if url == first else ""
                cite(str(name), date or (f"checked {checked}" if checked else ""), url=url)
    for name, about in undated:  # "Region used by NOAA Climate Prediction Center" adds nothing once NOAA is listed
        if not any(known in name.casefold() for known in sources):
            cite(name, about=about)

    rows = [{"name": _shorten(r["name"]), "by": "", "detail": " · ".join([*_once(r["about"]), ", ".join(_dates(r["dates"]))]).strip(" ·"), "urls": r["urls"]}
            for r in sources.values()]
    shown = list(media.values())
    if len(photos) > MANY:
        stills = [m for m in shown if m.get("photo")]
        shown = [m for m in shown if not m.get("photo")] + _by_licence(stills)
    if max(len(photos), len(rows)) > MANY:
        shown = _by_owner([m for m in shown if m.get("voice")]) + [m for m in shown if not m.get("voice")]
    return {"sources": rows, "media": [{k: v for k, v in m.items() if k not in ("photo", "voice")} for m in shown], "problems": list(dict.fromkeys(problems))}


def _by_owner(voices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """In a long list, the people in one owner's recordings share a row; each clip names its own event on the screen."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for v in voices:
        row = rows.setdefault((v["by"], v["detail"]), {"name": _shorten(f"Voices, {v['by']}"), "by": [], "detail": v["detail"], "urls": []})
        row["by"] += [v["voice"]] if v["voice"] not in row["by"] else []
        row["urls"] += v["urls"]
    return [{**r, "by": ", ".join(r["by"])} for r in rows.values()]


def _by_licence(photos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Their makers in one list for each licence. Titles and links are in the description of the video."""
    groups: dict[str, dict[str, list[str]]] = {}
    for p in photos:
        groups.setdefault(p["detail"], {}).setdefault(p["by"], []).extend(p["urls"])
    rows = []
    for licence, makers in groups.items():
        names = list(makers)
        for i in range(0, len(names), MANY):
            part = names[i: i + MANY]
            rows.append({"name": f"Photos, {licence}", "by": ", ".join(part), "detail": "", "urls": [u for n in part for u in makers[n]]})
    return rows


def _shorten(name: str) -> str:
    return name if len(name) <= NAME_CHARS else name[: NAME_CHARS - 1].rstrip() + "…"


def _tidy_date(text: str) -> str:
    return re.sub(_MONTH, lambda m: m[0][:3], text)


def _once(about: list[str]) -> list[str]:
    """"60 people" is enough when "60 people, words translated" says the same and more."""
    return [a for a in about if not any(a.startswith(f"{o},") for o in about)]


def _dates(dates: list[str]) -> list[str]:
    """In order, without "Dec 2026" beside "10 Dec 2026"; the day a page was read counts only when it has no date of its own."""
    exact = [d for d in dates if not d.startswith("checked")] or dates[:1]
    kept = [d for d in exact if not any(other != d and other.endswith(f" {d}") for other in exact)]

    def order(d: str) -> tuple[int, ...]:
        for form in ("%d %b %Y", "%b %Y", "%Y"):
            try:
                return tuple(time.strptime(d, form)[:3])
            except ValueError:
                pass
        return (9999,)
    return sorted(kept, key=order)


# --------------------------------------------------------------------------- the screen

def _is_card(cut: dict[str, Any]) -> bool:
    return (cut.get("graphic") or {}).get("template") == "credits"


def _height(row: dict[str, Any], dense: bool = False) -> int:
    from lib.localized_version import _width

    if dense:
        return 14 + 36 * math.ceil(_width("  ".join(filter(None, (row["name"], row["by"], row["detail"])))) / DENSE_EM)
    return 20 + 36 * (min(2, math.ceil(_width(row["name"]) / LINE_EM)) + bool(row["by"] or row["detail"]))


def _split(rows: list[dict[str, Any]], room: int, dense: bool = False) -> list[list[dict[str, Any]]]:
    pages: list[list[dict[str, Any]]] = []
    left = 0
    for row in rows:
        if not pages or _height(row, dense) > left:
            pages.append([])
            left = room
        pages[-1].append(row)
        left -= _height(row, dense)
    return pages


def end_cards(credits: dict[str, Any], *, tall: bool = False, note: str = "") -> list[dict[str, Any]]:
    """The scenes, from 0 s. One is enough for most videos; a long list continues on the next."""
    lists = [(kind, credits[kind]) for kind in ("sources", "media") if credits[kind]]
    if not lists:
        raise ValueError("nothing to credit: no source, clip or picture in this video")
    dense = len(credits["sources"]) > MANY or any(len(r.get("by") or "") > NAME_CHARS for r in credits["media"])
    if tall:
        room = COLUMN["tall"] - HEADING * len(lists)
        tagged = _split([{**r, "kind": kind} for kind, rows in lists for r in rows], room, dense)
        pages = [[(kind, [r for r in page if r["kind"] == kind]) for kind in ("sources", "media")] for page in tagged]
    else:
        columns = [(kind, _split(rows, COLUMN["wide"], dense)) for kind, rows in lists]
        pages = [[(kind, parts[i] if i < len(parts) else []) for kind, parts in columns] for i in range(max(len(p) for _, p in columns))]
    cards, at = [], 0.0
    for i, page in enumerate(pages):
        sections = [{"kind": kind, "rows": [{k: v for k, v in r.items() if k not in ("urls", "kind") and v} for r in rows]} for kind, rows in page if rows]
        seconds = round(min(8.0, 3 + 0.35 * sum(len(s["rows"]) for s in sections)), 2)  # long enough to pause on, short enough to end on
        content = {"sections": sections, **({"dense": True} if dense else {}), **({"note": note} if note and i == len(pages) - 1 else {})}
        cards.append({"id": f"end-card-{i + 1}", "type": "graphic_scene", "source": "", "in_seconds": round(at, 3), "out_seconds": round(at + seconds, 3),
                      "graphic": {"template": "credits", "content": copy.deepcopy(content)}})
        at += seconds
    return cards


def add_end_card(props: dict[str, Any], credits: dict[str, Any], *, note: str = "", strings: dict[str, str] | None = None) -> dict[str, Any]:
    """The same video with its credits after the last scene; a card that is already there is replaced.

    For a translated video, add the card after ``localized_version.localize`` and pass ``strings``: the translation of
    ``localized_version.strings_to_translate({"cuts": end_cards(credits)})``. The makers' names stay as they are.
    """
    from lib.localized_version import translation_problems

    if credits["problems"]:
        raise ValueError("; ".join(credits["problems"][:8]))
    out = copy.deepcopy(props)
    out["cuts"] = [c for c in out["cuts"] if not _is_card(c)]
    canvas = out.get("canvas") or {}
    if out.get("language", "en") != "en":
        strings = strings or {}
        if problems := translation_problems({"cuts": end_cards(credits, note=note)}, strings, []):
            raise ValueError("; ".join(problems[:8]))
        # Translated before the rows are laid out: Chinese is shorter and needs fewer screens. Text without letters stays.
        credits = {kind: [{**r, "name": strings.get(r["name"], r["name"]), "detail": strings.get(r["detail"], r["detail"])} for r in credits[kind]] for kind in ("sources", "media")}
        note = strings.get(note, note)
    cards = end_cards(credits, tall=canvas.get("height", 0) > canvas.get("width", 1), note=note)
    end = max((c["out_seconds"] for c in out["cuts"]), default=0.0)
    for card in cards:
        card["in_seconds"], card["out_seconds"] = round(card["in_seconds"] + end, 3), round(card["out_seconds"] + end, 3)
    out["cuts"] += cards
    out["tailPaddingSeconds"] = 0  # no empty second after the card
    return out


def end_card_problems(props: dict[str, Any], credits: dict[str, Any]) -> list[str]:
    """``credits`` built again from the final scenes: finds a source or clip that came in after the card was made."""
    cards = [c for c in props["cuts"] if _is_card(c)]
    problems = list(credits["problems"])
    if not cards:
        return [*problems, "no end card"]
    if min(c["in_seconds"] for c in cards) < max((c["out_seconds"] for c in props["cuts"] if not _is_card(c)), default=0) - 0.05:
        problems.append("the end card starts before the last scene is over")
    shown = {(s["kind"], r["name"], r.get("by", ""), r.get("detail", "")) for c in cards for s in c["graphic"]["content"]["sections"] for r in s["rows"]}
    wanted = {(kind, r["name"], r["by"], r["detail"]) for kind in ("sources", "media") for r in credits[kind]}
    if props.get("language", "en") != "en":  # names are translated, so only the number can be compared
        return problems + ([f"the end card lists {len(shown)} credits, the video needs {len(wanted)}"] if len(shown) != len(wanted) else [])
    problems += [f"not on the end card: {name} ({detail or by})" for _, name, by, detail in sorted(wanted - shown)]
    return problems + [f"on the end card but not in the video: {name} ({detail or by})" for _, name, by, detail in sorted(shown - wanted)]
