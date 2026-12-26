"""Three thumbnails and three titles for a finished video, for the owner to pick from.

A thumbnail is one frame of the video itself with a few large words, so it needs no new picture and never shows something the
video does not contain. The agent writes the options; ``package_problems`` refuses unreadable, repeated or unsupported ones.

    {"subject": "El Niño",                                     # what the video is about, in the viewer's words
     "thumbnails": [{"id": "a", "cut": "c09", "at": 6.5, "layout": "headline", "text": "*El Niño* moved the rain", "side": "left",
                     "content": {...}}],                       # content: optional changes to that graphic, such as another view
     "titles": [{"id": "t1", "text": "..."}]}

Every thumbnail and every title names the subject: a viewer who sees only one of them must know what the video is about.

Layouts: ``headline`` (``text``), ``figure`` (``figure`` and ``text``; put the subject between stars, it is drawn as large as the number), ``versus`` (``sides`` and optional ``text``), and ``split``:
two real pictures side by side, ``text`` (the subject alone) across them and one word on each (``sides``). It takes
``"cuts": [left, right]`` instead of ``cut``, and optionally ``"at": [s, s]`` and ``"x": [0..1, 0..1]`` for the part to keep in view.
``"paper": true`` sets dark words on a scene with a light background instead of white words over a dark shade; ``accent`` colours the starred ones.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from lib.content_checks import find_numbers
from lib.localized_version import _texts, chinese_numbers

COMPOSER_DIR = Path(__file__).resolve().parent.parent / "remotion-composer"
WIDE, COVER = (1280, 720), (1080, 1440)  # YouTube; RedNote's 3:4 cover
FPS = 30
MAX_TITLE = 70  # YouTube allows 100, a phone shows about 60 to 70
MAX_TITLE_ZH = 20
_HAN = re.compile(r"[\u4e00-\u9fff]")


def _numbers(text: str) -> set[float]:
    found = {n["value"] for n in find_numbers(text)}
    return found | (chinese_numbers(text) if _HAN.search(text) else set())


def _known_numbers(props: dict[str, Any]) -> set[float]:
    """Numbers the video says or shows."""
    zh = props.get("language") == "zh"
    known = _numbers(("" if zh else " ").join(str(w["word"]) for w in props.get("captions") or []))
    for _, _, text in _texts(props):
        known |= _numbers(text)
    stack: list[Any] = [(c.get("graphic") or {}).get("content") for c in props["cuts"]]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            known |= {float(node["value"])} if isinstance(node.get("value"), (int, float)) else set()
            stack += node.values()
        elif isinstance(node, list):
            stack += node
    return known | {abs(n) for n in known} | {n * 100 for n in known if 0 < n < 1}


def _scenes(option: dict[str, Any]) -> list[Any]:
    return list(option.get("cuts") or [option.get("cut")])


def _words(option: dict[str, Any]) -> str:
    return " ".join([str(option.get("figure") or ""), str(option.get("text") or "").replace("*", ""), *(option.get("sides") or [])]).strip()


def _plain(text: str) -> str:
    """Lower case, no accents, single spaces: "EL NINO" names El Niño too."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(letters.casefold().split())


def names_subject(text: str, subject: str) -> bool:
    words = _plain(subject)
    if _HAN.search(words):
        return words in _plain(text)
    return bool(re.search(rf"(?<!\w){re.escape(words)}(?!\w)", _plain(text)))


def package_problems(props: dict[str, Any], package: dict[str, Any]) -> list[str]:
    problems, known = [], _known_numbers(props)
    cuts = {c["id"]: c for c in props["cuts"]}
    thumbs, titles = package.get("thumbnails") or [], package.get("titles") or []
    if len(thumbs) != 3 or len(titles) != 3:
        problems.append("offer three thumbnails and three titles")
    if len({(*_scenes(t), t.get("layout")) for t in thumbs}) < len(thumbs) or len({_scenes(t)[0] for t in thumbs}) < 2:
        problems.append("thumbnails: too alike, use other scenes and layouts")
    if len({t["text"].strip().lower() for t in titles}) < len(titles):
        problems.append("titles: two are the same")
    subject = str(package.get("subject") or "").strip()
    if not subject:
        problems.append("subject: say what the video is about")
    else:
        problems += [f"{t['id']}: does not name the subject {subject!r}: {_words(t)!r}" for t in [*thumbs, *titles] if not names_subject(_words(t), subject)]
    for t in thumbs:
        words = _words(t)
        needs = {"headline": "text", "figure": "figure", "versus": "sides", "split": "sides"}.get(t.get("layout"))
        shown = [cuts[s] for s in _scenes(t) if s in cuts]
        if len(shown) < len(_scenes(t)):
            problems.append(f"{t['id']}: no scene {' or '.join(str(s) for s in _scenes(t) if s not in cuts)}")
        elif any(mark in str(c.get("sourceLabel")) for c in shown for mark in ("REPRESENTATIONAL", "示意画面")) and not t.get("note"):
            problems.append(f"{t['id']}: the picture is of another place or time, say so in `note`")
        if t.get("layout") == "split" and (len(_scenes(t)) != 2 or not all(c.get("source") for c in shown) or not t.get("text")):
            problems.append(f"{t['id']}: split needs `text` and `cuts` with two scenes of footage or photos")
        if t.get("layout") == "figure" and subject and not any(names_subject(part, subject) for part in str(t.get("text") or "").split("*")[1::2]):
            problems.append(f"{t['id']}: put the subject between stars, or it is too small beside the number")
        if not needs or not t.get(needs):
            problems.append(f"{t['id']}: layout {t.get('layout')!r} needs {needs or 'to be headline, figure or versus'}")
        if (len(_HAN.findall(words)) > 14) if _HAN.search(words) else (len(words.split()) > 7):
            problems.append(f"{t['id']}: too many words to read in a feed: {words!r}")
    for t in titles:
        limit = MAX_TITLE_ZH if _HAN.search(t["text"]) else MAX_TITLE
        if not 1 <= len(t["text"]) <= limit:
            problems.append(f"{t['id']}: {len(t['text'])} characters, at most {limit}")
    for t in [*thumbs, *titles]:
        said = _words(t)
        if extra := [n for n in _numbers(said) if not any(abs(n - k) < 1e-6 * max(1, abs(n)) for k in known)]:
            problems.append(f"{t['id']}: {', '.join(f'{n:g}' for n in extra)} is not in the video ({said!r})")
        if re.search(r"[!?！？]{2,}", said) or re.search(r"\b[A-Z]{4,}\b.*\b[A-Z]{4,}\b.*\b[A-Z]{4,}\b", said):
            problems.append(f"{t['id']}: reads as clickbait: {said!r}")
    return problems


def _still(props: dict[str, Any], option: dict[str, Any], size: tuple[int, int], output: Path) -> dict[str, Any]:
    shown = [next(c for c in props["cuts"] if c["id"] == s) for s in _scenes(option)]
    cut = copy.deepcopy(shown[0])
    length = cut["out_seconds"] - cut["in_seconds"]
    at = length / 2 if option["layout"] == "split" else min(float(option.get("at", length * 0.8)), length - 1 / FPS)
    cut.update(in_seconds=0, out_seconds=length)
    cut.pop("sourceLabel", None)
    if cut.get("graphic"):
        content = {**(cut["graphic"].get("content") or {}), **(option.get("content") or {})}
        if not option.get("keep_labels"):  # they are too small for a feed
            for part in ("marks", "countries", "areas", "arrows", "points"):
                if part in content:
                    content[part] = [{k: v for k, v in item.items() if k != "label"} for item in content[part]]
            if cut["graphic"].get("template") in ("globe", "map"):
                content["names"] = False
        cut["graphic"] = {**cut["graphic"], "content": content, "thumbnail": True}
    text = {k: option[k] for k in ("layout", "text", "figure", "sides", "side", "note", "paper", "accent") if option.get(k)}
    if option["layout"] == "split":
        text["panels"] = [{"src": c["source"], "seconds": float(c.get("source_in_seconds") or 0) + float((option.get("at") or (1.0, 1.0))[i]),
                           "x": (option.get("x") or (0.5, 0.5))[i]} for i, c in enumerate(shown)]
    still = {k: v for k, v in props.items() if k not in ("captions", "audio")}
    still.update(cuts=[cut], captions=[], tailPaddingSeconds=0, canvas={"width": size[0], "height": size[1]},
                 overlays=[{"type": "thumbnail", "in_seconds": 0, "out_seconds": length, "thumbnail": text}])
    return {"props": still, "frame": int(at * FPS), "output": str(output)}


def render_thumbnails(props: dict[str, Any], package: dict[str, Any], out_dir: Path | str, *, public_dir: Path | str | None = None,
                      size: tuple[int, int] = WIDE, gl: str | None = None, browser: str | None = None, timeout_s: int = 600) -> list[dict[str, Any]]:
    """One JPEG per option, as options for ``approval_page.pick_section``."""
    if problems := package_problems(props, package):
        raise ValueError("; ".join(problems))
    gl = gl or ("swangle" if sys.platform.startswith("linux") else "angle")
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    files = {t["id"]: out / f"thumbnail-{t['id']}-{size[0]}x{size[1]}.jpg" for t in package["thumbnails"]}
    job = {"publicDir": str(Path(public_dir).resolve()) if public_dir else None, "gl": gl, "browserExecutable": browser,
           "stills": [_still(props, t, size, files[t["id"]]) for t in package["thumbnails"]]}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "job.json"
        path.write_text(json.dumps(job), encoding="utf-8")
        run = subprocess.run(["node", str(COMPOSER_DIR / "render-stills.mjs"), str(path)], cwd=COMPOSER_DIR, capture_output=True, text=True, timeout=timeout_s)
    if run.returncode:
        why = next((line for line in run.stderr.splitlines() if "Error" in line), run.stderr[-400:])
        raise RuntimeError(f"thumbnails did not render: {why.strip()}")
    return [{"id": t["id"], "path": str(files[t["id"]])} for t in package["thumbnails"]]
