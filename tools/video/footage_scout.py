"""Find real footage and photos for narration lines in the libraries that need no key, and cut short muted clips.

Two steps, because a description covers a whole film and says nothing about the four seconds that end up on screen (and
agency films often have captions burned into some shots):

1. ``look``: search, refuse what is off topic, outdated or not free to use (``lib/visual_match``, ``lib/footage``), then
   lay the steady shots of the best films out on one numbered sheet per narration line.
2. ``cut``: the agent has opened the sheet and names the shots that show the line; each becomes a muted 1080p clip with
   its rights record. A brief with ``kind: photo`` works the same way with still pictures. The agent fills in ``visual_check`` and the owner approves the clips on the vetting sheet.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

from lib.evidence import SHEET_FONT, sha256_of
from lib.footage import load_policy, rights_class, rights_problem, short_license, third_party_hint
from lib.visual_match import brief_problems, newest_year, shortlist
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

NO_KEY_SOURCES = ("nasa", "wikimedia", "archive_org", "mixkit", "openverse")
ANALYSIS_FPS, ANALYSIS_W, ANALYSIS_H = 5, 96, 54
MAX_ANALYSIS_SECONDS = 300
SHOTS_PER_FILM = 12
PHOTOS_PER_BRIEF = 12
DOWNLOAD_SECONDS = 60
USER_AGENT = "OpenMontage/1.0 (https://github.com/calesthio/OpenMontage)"
_FILM_LOCKS: dict[str, threading.Lock] = {}
CUT_JUMP = 22.0  # mean grey-level change between two analysis frames that counts as a cut


def probe(path: Path | str) -> dict[str, Any]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60, check=True).stdout
    info = json.loads(out)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError("no picture in this file")
    return {"width": int(video["width"]), "height": int(video["height"]),
            "duration": float(info.get("format", {}).get("duration") or 0),
            "has_audio": any(s.get("codec_type") == "audio" for s in info["streams"])}


def grey_frames(path: Path | str):
    """Small grey frames, enough to see cuts, movement and brightness."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", str(MAX_ANALYSIS_SECONDS), "-i", str(path), "-an", "-vf",
                          f"fps={ANALYSIS_FPS},scale={ANALYSIS_W}:{ANALYSIS_H}:flags=fast_bilinear,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, timeout=300, check=True).stdout
    n = len(raw) // (ANALYSIS_W * ANALYSIS_H)
    return np.frombuffer(raw[: n * ANALYSIS_W * ANALYSIS_H], dtype=np.uint8).reshape(n, ANALYSIS_H, ANALYSIS_W)


def steady_shots(frames, shortest: float, longest: float = 8.0) -> list[dict[str, float]]:
    """Stretches without a cut, neither dark nor blank, as ``{start, seconds, motion}``. Long ones are split."""
    import numpy as np

    if len(frames) < 2:
        return []
    small = frames.astype(np.int16)
    jumps = np.abs(np.diff(small, axis=0)).mean(axis=(1, 2))
    usable = (small.mean(axis=(1, 2)) >= 25) & (small.std(axis=(1, 2)) >= 12)
    shots, first = [], None
    for i in range(len(frames) + 1):
        ends = i == len(frames) or not usable[i] or (first is not None and i > first and jumps[i - 1] >= CUT_JUMP)
        if ends and first is not None:
            count = max(1, int((i - 1 - first) / ANALYSIS_FPS / longest + 0.5))
            step = (i - 1 - first) / count
            for k in range(count):
                a, b = first + round(k * step), first + round((k + 1) * step)
                if (b - a) / ANALYSIS_FPS >= shortest:
                    shots.append({"start": a / ANALYSIS_FPS, "seconds": round((b - a) / ANALYSIS_FPS, 2),
                                  "motion": round(float(jumps[a:b].mean()), 2)})
            first = None
        if i < len(frames) and usable[i] and first is None:
            first = i
    return shots


def _still(path: Path, at: float):
    import io

    from PIL import Image

    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=480:270:force_original_aspect_ratio=decrease",
                          "-f", "image2pipe", "-c:v", "mjpeg", "-"], capture_output=True, timeout=60, check=True).stdout
    return Image.open(io.BytesIO(raw)).convert("RGB")


def _shot_sheet(cells: list[tuple[str, Any, str]], out: Path, columns: int = 4) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(str(SHEET_FONT), 24)
    except OSError:
        font = ImageFont.load_default(size=24)
    sheet = Image.new("RGB", (columns * 490 + 10, -(-len(cells) // columns) * 320 + 10), "#F4F1EA")
    draw = ImageDraw.Draw(sheet)
    for i, (sid, thumb, note) in enumerate(cells):
        x, y = 10 + i % columns * 490, 10 + i // columns * 320
        sheet.paste(thumb, (x, y))
        draw.text((x, y + 274), f"{sid}   {note}", font=font, fill="#15181D")
    sheet.save(out, quality=85)
    return out


def _shot_key(clip_id: str, shot: dict[str, Any]) -> str:
    """One film can lend several different shots, so reuse is tracked per shot."""
    return f"{clip_id}@{shot['start']:.0f}"


def _load_shots(out_dir: Path) -> dict[str, Any]:
    path = out_dir / "shots.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


class FootageScout(BaseTool):
    name = "footage_scout"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "clip_acquisition"
    provider = "footage_scout"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["cmd:ffmpeg", "python:requests"]
    install_instructions = "Needs ffmpeg. No API keys."
    capabilities = ["footage_search", "clip_trim", "rights_recording"]
    best_for = ["short real-world clips that show what a narration line says, with a credit"]
    not_good_for = ["long excerpts", "anything from YouTube or behind a login"]

    input_schema = {
        "type": "object",
        "required": ["output_dir"],
        "properties": {
            "output_dir": {"type": "string", "description": "Use the same folder for look and cut."},
            "action": {"type": "string", "enum": ["look", "cut"], "default": "look"},
            "picks": {
                "type": "array",
                "description": "For cut: the shots chosen on the sheets.",
                "items": {
                    "type": "object",
                    "required": ["shot"],
                    "properties": {
                        "shot": {"type": "string", "description": "Shot id from the sheet, e.g. flood-7."},
                        "asset_id": {"type": "string"},
                        "representational": {"type": "boolean", "description": "True when it shows the kind of thing, not the event the line is about."},
                        "offset_seconds": {"type": "number", "description": "Start this much later inside the shot."},
                    },
                },
            },
            "briefs": {
                "type": "array",
                "description": "For look: one per narration line.",
                "items": {
                    "type": "object",
                    "required": ["id", "line", "queries", "must_show", "era"],
                    "properties": {
                        "id": {"type": "string", "description": "Short id used for the files, e.g. the beat id."},
                        "line": {"type": "string", "description": "The narration line the clip has to show."},
                        "queries": {"type": "array", "items": {"type": "string"}, "description": "2-4 word searches, concrete things."},
                        "must_show": {"type": "array", "description": "See lib/visual_match: lists of synonyms for visible things."},
                        "avoid": {"type": "array", "items": {"type": "string"}},
                        "era": {"type": "string", "enum": ["current", "historical", "any"]},
                        "kind": {"type": "string", "enum": ["clip", "photo"], "default": "clip"},
                    },
                },
            },
            "sources": {"type": "array", "items": {"type": "string"}, "description": f"Default: {', '.join(NO_KEY_SOURCES)}."},
            "films_per_brief": {"type": "integer", "default": 3, "minimum": 1, "maximum": 5},
            "exclude_source_keys": {"type": "array", "items": {"type": "string"}, "description": "Shots already used, from lib/footage.load_ledger."},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=3000, network_required=True)
    retry_policy = RetryPolicy(max_retries=0)
    side_effects = ["downloads source files to <output_dir>/raw", "writes sheets, shots.json and clips to <output_dir>"]
    user_visible_verification = ["Open every sheet before choosing", "Open every clip and check that it shows the line without the narration"]

    def get_status(self) -> ToolStatus:
        import shutil

        return ToolStatus.AVAILABLE if shutil.which("ffmpeg") and shutil.which("ffprobe") else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        out_dir = Path(inputs["output_dir"]).resolve()
        (out_dir / "raw").mkdir(parents=True, exist_ok=True)
        try:
            result = self._cut(inputs, out_dir) if inputs.get("action") == "cut" else self._look(inputs, out_dir)
        except (KeyError, ValueError) as exc:
            return ToolResult(success=False, error=str(exc))
        result.duration_seconds, result.cost_usd = round(time.time() - started, 2), 0.0
        return result

    def _look(self, inputs: dict[str, Any], out_dir: Path) -> ToolResult:
        from tools.video.stock_sources import get_source

        briefs = inputs.get("briefs") or []
        bad = [f"{b.get('id')}: {p}" for b in briefs for p in brief_problems(b)]
        if bad or not briefs:
            raise ValueError("; ".join(bad) or "look needs briefs")
        sources = [get_source(n) for n in inputs.get("sources") or NO_KEY_SOURCES]
        policy, used = load_policy(), set(inputs.get("exclude_source_keys") or [])
        found, errors = self._search(briefs, [s for s in sources if s.is_available()])
        report, films = [], []
        for brief in briefs:
            entry: dict[str, Any] = {"id": brief["id"], "found": len(found[brief["id"]]), "refused": [], "films": [], "shots": []}
            usable = []
            for c in found[brief["id"]]:
                if reason := rights_problem(c.license, policy):
                    entry["refused"].append({"clip_id": c.clip_id, "reasons": [reason]})
                else:
                    usable.append(c)
            photo = brief.get("kind") == "photo"
            usable = [c for c in usable if c.clip_id not in used] if photo else usable
            short = shortlist(usable, {"min_width": 1600 if photo else 1280, **brief},
                              limit=PHOTOS_PER_BRIEF if photo else int(inputs.get("films_per_brief") or 3))
            entry["refused"] += short["refused"]
            if short["advice"]:
                entry["advice"] = short["advice"]
            films += [(brief, entry, p) for p in short["picks"]]
            report.append(entry)

        limit = int(policy["max_download_mb"]) * 1024 * 1024
        shortest = policy["clip_seconds"]["min"] + 0.2

        def open_film(film):
            cand = film[2]["candidate"]
            try:
                if cand.kind == "image":
                    return [{"start": 0.0, "seconds": 0.0, "motion": 0.0, "thumb": self._photo_preview(cand)}]
                raw = self._download(cand, out_dir / "raw", limit, preview=True)
                info = probe(raw)
                if info["width"] < info["height"]:
                    raise ValueError("portrait video")
                shots = steady_shots(grey_frames(raw), shortest)
                if not shots:
                    raise ValueError("no steady shot without a cut")
                shots = [s for s in shots if _shot_key(cand.clip_id, s) not in used]
                step = max(1.0, len(shots) / SHOTS_PER_FILM)
                shots = [shots[int(k * step)] for k in range(min(len(shots), SHOTS_PER_FILM))]
                return [{**shot, "thumb": _still(raw, shot["start"] + shot["seconds"] / 2)} for shot in shots]
            except Exception as exc:  # noqa: BLE001 - one unusable film must not end the search
                return str(exc)[:200]

        with ThreadPoolExecutor(max_workers=3) as pool:
            opened = list(pool.map(open_film, films))
        saved = _load_shots(out_dir)
        cells: dict[str, list[tuple[str, Any, str]]] = {b["id"]: [] for b in briefs}
        for (brief, entry, pick), shots in zip(films, opened):
            cand = pick["candidate"]
            if isinstance(shots, str):
                entry["refused"].append({"clip_id": cand.clip_id, "reasons": [shots]})
                continue
            entry["films"].append({"film": cand.clip_id, "title": cand.extra.get("title") or cand.source_tags[:80], "url": cand.source_url})
            for shot in shots:
                thumb, sid = shot.pop("thumb"), f"{brief['id']}-{len(entry['shots']) + 1}"
                entry["shots"].append(sid)
                saved[sid] = {**shot, "line": brief["line"], "era": brief["era"], "warnings": pick["warnings"], "candidate": asdict(cand)}
                cells[brief["id"]].append((sid, thumb, f"photo, {cand.source}" if cand.kind == "image" else
                                          f"{int(shot['start'] // 60)}:{shot['start'] % 60:04.1f}  {shot['seconds']:.0f} s"))
        (out_dir / "shots.json").write_text(json.dumps(saved, indent=1, ensure_ascii=False), encoding="utf-8")
        for entry in report:
            if cells[entry["id"]]:
                entry["sheet"] = str(_shot_sheet(cells[entry["id"]], out_dir / f"look_{entry['id']}.jpg"))
            else:
                entry.setdefault("advice", "No usable shot in the films found. Use another kind of visual.")
        sheets = [e["sheet"] for e in report if e.get("sheet")]
        return ToolResult(success=bool(sheets), error=None if sheets else "no usable footage; see data.briefs",
                          data={"briefs": report, "search_errors": errors}, artifacts=sheets)

    def _cut(self, inputs: dict[str, Any], out_dir: Path) -> ToolResult:
        picks, shots, policy = inputs.get("picks") or [], _load_shots(out_dir), load_policy()
        unknown = [p.get("shot") for p in picks if p.get("shot") not in shots]
        if unknown or not picks:
            raise ValueError(f"not on a sheet in this folder: {unknown}" if unknown else "cut needs picks")

        def make(pick):
            try:
                shot = shots[pick["shot"]]
                if shot["candidate"]["kind"] == "image":
                    return self._make_photo(shot, pick, policy, out_dir)
                return self._make_clip(shot, pick, policy, out_dir)
            except Exception as exc:  # noqa: BLE001
                return f"{pick['shot']}: {str(exc)[:200]}"

        with ThreadPoolExecutor(max_workers=2) as pool:
            made = list(pool.map(make, picks))
        assets, failed = [m for m in made if isinstance(m, dict)], [m for m in made if isinstance(m, str)]
        return ToolResult(success=not failed, error="; ".join(failed) or None, data={"assets": assets, "failed": failed},
                          artifacts=[a["path"] for a in assets])

    # ------------------------------------------------------------------ steps

    def _search(self, briefs: list[dict[str, Any]], sources: list[Any]) -> tuple[dict[str, list[Any]], list[str]]:
        """Each library is asked one question at a time; the libraries run side by side."""
        from tools.video.stock_sources import SearchFilters

        def ask(source):
            hits, errors = [], []
            for b in briefs:
                for q in b["queries"]:
                    try:
                        hits += [(b["id"], c) for c in source.search(q, SearchFilters(
                            kind="image" if b.get("kind") == "photo" else "video", per_page=50, open_license=True,
                            min_width=640 if b["era"] == "historical" else 1280))]
                    except Exception as exc:  # noqa: BLE001 - reported, never read as "no results"
                        errors.append(f"{source.name}: '{q}': {str(exc)[:160]}")
                        if len(errors) >= 2:
                            return hits, [*errors, f"{source.name}: gave up after two errors"]
            return hits, errors

        found: dict[str, list[Any]] = {b["id"]: [] for b in briefs}
        errors: list[str] = []
        with ThreadPoolExecutor(max_workers=max(1, len(sources))) as pool:
            for hits, errs in pool.map(ask, sources):
                errors += errs
                for bid, c in hits:
                    if all(c.clip_id != x.clip_id for x in found[bid]):
                        found[bid].append(c)
        return found, errors

    def _make_clip(self, shot: dict[str, Any], pick: dict[str, Any], policy: dict[str, Any], out_dir: Path) -> dict[str, Any]:
        from tools.video.stock_sources import Candidate

        cand, offset = Candidate(**shot["candidate"]), float(pick.get("offset_seconds") or 0)
        # A little longer than the longest beat where the shot allows it, so a clip never freezes on its last frame.
        # The 0.1 s margins keep the neighbouring shots out: cuts are only known to a fifth of a second.
        start = shot["start"] + 0.1 + offset
        seconds = min(policy["clip_seconds"]["max"] + 0.2, shot["seconds"] - 0.2 - offset)
        if seconds < policy["clip_seconds"]["min"] - 0.01:
            raise ValueError(f"only {seconds:.1f} s left in this shot")
        raw = self._download(cand, out_dir / "raw", int(policy["max_download_mb"]) * 1024 * 1024)
        info = probe(raw)
        if info["width"] < (640 if shot["era"] == "historical" else 1280):
            raise ValueError(f"only {info['width']} px wide")
        aid = str(pick.get("asset_id") or pick["shot"].replace("-", "_"))
        out = out_dir / f"{aid}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-i", str(raw), "-t", f"{seconds:.2f}", "-an", "-vf",
                        "scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,fps=30,setsar=1",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(out)], capture_output=True, timeout=180, check=True)
        made = probe(out)
        return {
            **self._record(cand, shot, pick, aid, out), "asset_type": "sourced_clip", "type": "video",
            "source_key": _shot_key(cand.clip_id, shot), "source_start_seconds": round(start, 2), "motion": shot["motion"],
            "duration_seconds": round(made["duration"], 2), "width": made["width"], "height": made["height"],
            "source_width": info["width"], "has_audio": made["has_audio"],
        }

    def _photo_preview(self, cand: Any):
        import io

        import requests
        from PIL import Image

        r = requests.get((cand.thumbnail_url or cand.download_url).replace("http://", "https://", 1), timeout=30, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((480, 270))
        return im

    def _make_photo(self, shot: dict[str, Any], pick: dict[str, Any], policy: dict[str, Any], out_dir: Path) -> dict[str, Any]:
        """The full picture, upright, in sRGB and at most 3840 px wide, with the same rights record as a clip."""
        import io

        from PIL import Image, ImageCms, ImageOps

        from tools.video.stock_sources import Candidate

        cand = Candidate(**shot["candidate"])
        raw = self._download(cand, out_dir / "raw", int(policy["max_download_mb"]) * 1024 * 1024)
        with Image.open(raw) as opened:
            im, profile = ImageOps.exif_transpose(opened), opened.info.get("icc_profile")
        if profile and im.mode in ("RGB", "L", "CMYK"):
            try:
                im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
            except ImageCms.PyCMSError:
                pass
        im, source_width = im.convert("RGB"), im.width
        if source_width < (640 if shot["era"] == "historical" else 1280):
            raise ValueError(f"only {source_width} px wide")
        im.thumbnail((3840, 3840))
        aid = str(pick.get("asset_id") or pick["shot"].replace("-", "_"))
        out = out_dir / f"{aid}.jpg"
        im.save(out, quality=92)
        return {**self._record(cand, shot, pick, aid, out), "asset_type": "sourced_image", "type": "image",
                "source_key": cand.clip_id, "width": im.width, "height": im.height, "source_width": source_width}

    def _record(self, cand: Any, shot: dict[str, Any], pick: dict[str, Any], aid: str, out: Path) -> dict[str, Any]:
        year = newest_year(str(cand.extra.get("date") or ""))
        creator = " ".join(str(cand.creator or "").split())[:50]
        outlet = {"nasa": "NASA", "wikimedia": "Wikimedia Commons", "archive_org": "Internet Archive",
                  "loc": "Library of Congress", "noaa": "NOAA"}.get(cand.source, cand.source.title())
        credit = outlet if not creator or outlet.lower() in creator.lower() else f"{creator} / {outlet}"
        notes = list(shot["warnings"])
        if hint := third_party_hint(f"{cand.source_tags} {cand.extra.get('description') or ''}"):
            notes.append(hint)
        if cand.source == "archive_org" and "prelinger" not in cand.license.lower():
            notes.append("the licence is the uploader's own statement; check that the uploader made this film")
        return {
            "asset_id": aid, "id": aid, "path": str(out),
            "provider_id": self.name, "runtime": "local", "source_type": "sourced", "source_tool": self.name,
            "source_url": cand.source_url, "download_url": cand.download_url,
            "title": str(cand.extra.get("title") or "")[:160], "supports_line": shot["line"],
            "rights_status": rights_class(cand.license), "license": short_license(cand.license), "license_source": cand.license,
            "attribution": f"{credit}, {year}" if year else credit, "footage_year": year,
            "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sha256": sha256_of(out),
            "representational": bool(pick.get("representational")), "warnings": notes, "cost_estimate_usd": 0.0, "actual_cost_usd": 0.0,
        }

    def _download(self, cand: Any, raw_dir: Path, max_bytes: int, preview: bool = False) -> Path:
        with _FILM_LOCKS.setdefault(cand.clip_id, threading.Lock()):  # two shots of one film: fetch it once
            return self._fetch(cand, raw_dir, max_bytes, preview)

    def _fetch(self, cand: Any, raw_dir: Path, max_bytes: int, preview: bool) -> Path:
        """Fetch one version within the size and time limits.

        NASA offers several sizes and its masters can be gigabytes: a small one is enough to look at, "large" to cut from.
        """
        import requests

        options = [cand.download_url]
        if cand.source == "nasa" and cand.kind == "video":
            files = [str(u) for u in cand.extra.get("files") or [] if str(u).lower().endswith((".mp4", ".mov"))]
            sizes = ("small", "preview", "medium", "large", "orig") if preview else ("large", "orig", "medium")
            options = [urllib.parse.quote(u, safe=":/%~") for size in sizes for u in files
                       if f"~{size}." in u.lower()] or options
        why = "no file"
        for url in options:
            url = url.replace("http://", "https://", 1)
            name = cand.clip_id[:80] + ("_small" if preview and cand.source == "nasa" else "")
            dest = raw_dir / f"{name}{Path(urllib.parse.urlparse(url).path).suffix or ('.jpg' if cand.kind == 'image' else '.mp4')}"
            if dest.is_file():
                return dest
            part, deadline, size = dest.with_name(dest.name + ".part"), time.time() + DOWNLOAD_SECONDS, 0
            why = ""
            with requests.get(url, stream=True, timeout=20, headers={"User-Agent": USER_AGENT}) as r:
                if not r.ok:
                    why = f"HTTP {r.status_code}"
                elif int(r.headers.get("Content-Length") or 0) > max_bytes:
                    why = "file too large"
                else:
                    with open(part, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1 << 18):
                            size += len(chunk)
                            if size > max_bytes or time.time() > deadline:
                                why = "file too large" if size > max_bytes else "download too slow"
                                break
                            f.write(chunk)
            if not why:
                part.rename(dest)
                cand.download_url = url
                return dest
            part.unlink(missing_ok=True)
        raise ValueError(why)
