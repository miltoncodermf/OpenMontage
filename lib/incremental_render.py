"""Render only the scenes that changed (Explainer composition).

The timeline is split where scenes start. Each part is stored under a hash of everything that can change its pixels: the
scenes, overlays and caption pages on screen in that range, the files they use, the theme and the renderer's own source.
Parts that are already stored are reused; the rest are rendered and joined without re-encoding. A scene that only moved,
because something was put in or taken out before it, is reused too: move by tenths of a second, which are whole frames and
whole milliseconds. Scenes that let the moving background through also depend on their position in the video.
The sound is one separate track, so a new voice take or music level does not touch the picture.
A browser that draws without a graphics card does so on one core, so several browsers share the parts there.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from lib.scene_cache import hash_file, renderer_version

FPS = 30
COMPOSER_DIR = Path(__file__).resolve().parents[1] / "remotion-composer"
_KEEP_DAYS = 30


def js_round(x: float) -> int:
    """``Math.round``: halves go up, unlike Python's round()."""
    return math.floor(x + 0.5)


def total_frames(props: dict[str, Any]) -> int:
    tail = props.get("tailPaddingSeconds")
    tail = tail if isinstance(tail, (int, float)) and not isinstance(tail, bool) else 1
    return math.ceil((max(c["out_seconds"] for c in props["cuts"]) + tail) * FPS)


def _span(item: dict[str, Any]) -> tuple[int, int]:
    start = js_round(item["in_seconds"] * FPS)
    return start, start + js_round((item["out_seconds"] - item["in_seconds"]) * FPS)


def _caption_pages(props: dict[str, Any]) -> list[tuple[int, int, list[dict[str, Any]]]]:
    """The pages of ``CaptionOverlay.tsx`` as (first frame, end frame, words)."""
    look = {**(props.get("captionStyle") or {}), **(props.get("captionProps") or {})}
    per_page, captions, pages, used = int(look.get("wordsPerPage") or 6), props.get("captions") or [], [], 0
    for i, w in enumerate(captions):
        while (w.get("pageBreakAfter") or i == len(captions) - 1) and (left := i + 1 - used):
            pages.append(captions[used: used + math.ceil(left / math.ceil(left / per_page))])
            used += len(pages[-1])
    spans, stops = [], [c["in_seconds"] * 1000 for c in props.get("cuts") or [] if c.get("type") == "spoken_clip"]
    for i, page in enumerate(pages):
        start = page[0]["startMs"]
        end = min(pages[i + 1][0]["startMs"] if i + 1 < len(pages) else math.inf, page[-1]["endMs"] + 700, *(s for s in stops if s > start))
        first = js_round(start / 1000 * FPS)
        spans.append((first, first + max(1, js_round((end - start) / 1000 * FPS)), page))
    return spans


def _files(value: Any, roots: list[Path], cache: dict[Path, str]) -> dict[str, str]:
    """Hash of every existing file named anywhere in ``value``."""
    found: dict[str, str] = {}
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, dict):
            stack += v.values()
        elif isinstance(v, list):
            stack += v
        elif isinstance(v, str) and "." in v[-6:] and len(v) < 1024 and not v.startswith(("http:", "https:", "data:")):
            for p in ([Path(v)] if Path(v).is_absolute() else [r / v for r in roots]):
                if p.is_file():
                    if p not in cache:
                        cache[p] = hash_file(p)
                    found[v] = cache[p]
                    break
    return found


# These fill the whole frame themselves, so they look the same wherever they are in the video.
_FILL_THE_FRAME = {"graphic_scene", "image", "video", "spoken_clip", "quote_card", "article_card", "document_page", "evidence_scene", "social_post", "app_scene"}


def _from(start: int, item: dict[str, Any]) -> dict[str, Any]:
    """A scene or overlay with its place in frames from ``start``."""
    a, b = _span(item)
    return {**{k: v for k, v in item.items() if k not in ("in_seconds", "out_seconds")}, "frames": [a - start, b - start], "seconds": round(float(item["out_seconds"] - item["in_seconds"]), 3)}


def _page_from(start: int, page: tuple[int, int, list[dict[str, Any]]]) -> list[Any]:
    first, end, words = page
    ms = start * 1000 / FPS
    at = lambda t: round(t - ms, 2) + 0.0  # never -0.0, which is written differently
    return [first - start, end - start, [{**w, "startMs": at(w["startMs"]), "endMs": at(w["endMs"])} for w in words]]


def plan_parts(props: dict[str, Any], roots: list[Path], look: dict[str, Any]) -> list[dict[str, Any]]:
    """``{"from", "to", "key", "cuts"}`` for every stretch between two scene starts. ``props`` are the staged props."""
    frames, cache = total_frames(props), {}
    cuts = [(*_span(c), c) for c in props["cuts"]]
    overlays = [(*_span(o), o) for o in props.get("overlays") or []]
    pages = _caption_pages(props)
    rtl = bool(re.search(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]", "".join(str(w.get("word")) for w in props.get("captions") or [])))
    shared = {k: v for k, v in props.items() if k not in ("cuts", "overlays", "captions", "audio", "tailPaddingSeconds", "metadata")}
    edges = sorted({0, frames, *(a for a, _, _ in cuts if 0 < a < frames)})
    parts = []
    for a, b in zip(edges, edges[1:]):
        shown = {name: [x for s, e, x in items if s < b and e > a] for name, items in (("cuts", cuts), ("overlays", overlays))}
        shown["pages"] = [x for x in pages if x[0] < b and x[1] > a]
        alone = any(s <= a and e >= b for s, e, _ in cuts) and all(c.get("type") in _FILL_THE_FRAME for c in shown["cuts"])
        spec = {"frames": b - a, "shared": shared, "look": look, "rtl": rtl, "cuts": [_from(a, x) for x in shown["cuts"]],
                "overlays": [_from(a, x) for x in shown["overlays"]], "captions": [_page_from(a, x) for x in shown["pages"]],
                "at": None if alone else a}
        spec["files"] = _files([shown["cuts"], shown["overlays"], shared], roots, cache)
        key = hashlib.sha256(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
        parts.append({"from": a, "to": b, "key": key, "cuts": [c.get("id") for c in shown["cuts"]]})
    return parts


def _frame_count(path: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    return int(out.strip().strip(",") or 0)


def browsers_for(gl: str | None, parts: int, cores: int | None = None) -> int:
    """How many browsers render at the same time: one for every two cores without a graphics card, otherwise one."""
    cores = cores or os.cpu_count() or 1
    return max(1, min(parts, cores // 2, 4)) if gl in ("swangle", "swiftshader") else 1


def render_incremental(props: dict[str, Any], output: Path, cache_dir: Path | str, run: Callable[..., Any], *,
                       public_dir: Path | None = None, gl: str | None = None, browser: str | None = None,
                       concurrency: int | None = None, size: tuple[int, int] | None = None, timeout_ms: int | None = None,
                       timeout_s: int = 7200) -> dict[str, Any]:
    """Write ``output`` and report how many scenes were reused. ``run(cmd, timeout=, cwd=)`` runs a command."""
    cache = Path(cache_dir).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    roots = [p for p in (public_dir, COMPOSER_DIR / "public") if p]
    renderer = renderer_version(COMPOSER_DIR) + hash_file(COMPOSER_DIR / "package-lock.json")[:12]
    parts = plan_parts(props, roots, {"renderer": renderer, "gl": gl, "size": size})
    for p in parts:
        p["file"] = cache / f"{p['key']}.mp4"
    missing = [p for p in parts if not p["file"].is_file()]

    sound, frames = props.get("audio") or {}, total_frames(props)
    has_sound = any((sound.get(k) or {}).get("src") for k in ("narration", "music"))
    audio_key = hashlib.sha256(json.dumps([sound, _files(sound, roots, {}), frames, renderer], sort_keys=True).encode()).hexdigest()[:24]
    audio = cache / f"{audio_key}.wav"
    # An empty card keeps the length; no scene has sound of its own, so nothing else has to be drawn for the sound track.
    audio_props = {"cuts": [{"id": "sound", "type": "text_card", "text": "", "source": "", "in_seconds": 0, "out_seconds": frames / FPS}],
                   "overlays": [], "captions": [], "audio": sound, "tailPaddingSeconds": 0}
    started = time.time()
    if missing or (has_sound and not audio.is_file()):
        job, claims = cache / f"job-{os.getpid()}.json", cache / f"claims-{os.getpid()}"
        shutil.rmtree(claims, ignore_errors=True)
        claims.mkdir()
        job.write_text(json.dumps({
            "composition": "Explainer", "props": props, "frames": frames, "publicDir": str(public_dir) if public_dir else None, "gl": gl,
            "browserExecutable": browser, "concurrency": concurrency, "timeoutMs": timeout_ms, "claims": str(claims),
            **({"width": size[0], "height": size[1]} if size else {}),
            "parts": [{"from": p["from"], "to": p["to"], "output": str(p["file"])} for p in missing],
            "audio": {"props": audio_props, "output": str(audio)} if has_sound and not audio.is_file() else None,
        }), encoding="utf-8")
        try:
            with ThreadPoolExecutor(n := browsers_for(gl, len(missing))) as pool:  # each takes the next free part; one failure lets the others finish theirs
                list(pool.map(lambda _: run(["node", str(COMPOSER_DIR / "render-parts.mjs"), str(job)], timeout=timeout_s, cwd=COMPOSER_DIR), range(n)))
        finally:
            job.unlink(missing_ok=True)
            shutil.rmtree(claims, ignore_errors=True)

    listing = cache / f"join-{os.getpid()}.txt"
    listing.write_text("".join(f"file '{p['file'].name}'\n" for p in parts), encoding="utf-8")
    try:
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), *(["-i", str(audio)] if has_sound else []),
             "-map", "0:v", *(["-map", "1:a", "-c:a", "aac", "-b:a", "320k"] if has_sound else []), "-c:v", "copy", "-movflags", "+faststart",
             str(output)], timeout=600, cwd=None)
    finally:
        listing.unlink(missing_ok=True)
    if (got := _frame_count(output)) != frames:
        raise RuntimeError(f"the joined video has {got} frames instead of {frames}")
    for f in [p["file"] for p in parts] + ([audio] if has_sound else []):
        os.utime(f)
    for old in cache.iterdir():  # parts no render has used for a month
        if old.suffix in (".mp4", ".wav") and time.time() - old.stat().st_mtime > _KEEP_DAYS * 86400:
            old.unlink()
    return {"scenes_total": len(parts), "scenes_rendered": len(missing), "frames_rendered": sum(p["to"] - p["from"] for p in missing),
            "frames_total": frames, "render_seconds": round(time.time() - started, 1)}
