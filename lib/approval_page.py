"""Tap-to-approve sheet: one web page with every online asset (or every thumbnail option) and big buttons for a phone.

``build_page`` writes a folder that the agent publishes as a private artifact with the ``db`` capability. The owner's taps
are stored there under ``decisions/``; the agent reads them back and passes them to ``apply_decisions``. Each answer
carries the hash of the file that was on the page, so an answer never covers a file the owner has not seen.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from lib.evidence import SPOKEN_TYPES, _mark_quote, _resolve, _thumbnail, asset_id, asset_type, is_online, set_approval, sha256_of, source_label
from lib.spoken_clips import clip_notes

TEMPLATE = Path(__file__).with_name("templates") / "approval_page.html"
DB_CAPABILITY = {"db": {"rules": [{"path": "decisions", "read": "admin", "write": "owner"}]}}


def _key(text: str) -> str:
    """A database-safe id. The hash keeps ids apart that differ only in the characters removed here."""
    return f"{re.sub(r'[^A-Za-z0-9]+', '-', text).strip('-')[:40]}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def vetting_section(asset_manifest: dict[str, Any], out_dir: Path | str, project_dir: Path | str | None = None,
                    title: str = "Pictures, clips and quotes", only_ids: set[str] | None = None, small: bool = False) -> dict[str, Any]:
    """Use-or-reject cards for the online assets. Clips play on the page (people speaking with their sound), quotes are marked.

    With more than five cards the owner can reject some and accept all the others with one tap; ``small`` puts many photos two in a row on a phone.
    A file whose record already holds an approval of exactly this file is shown as in use and asks for nothing, but can still be rejected.
    """
    out, items = Path(out_dir), []
    out.mkdir(parents=True, exist_ok=True)
    for a in asset_manifest.get("assets", []):
        if not is_online(a) or (only_ids is not None and asset_id(a) not in only_ids):
            continue
        path, aid, kind = _resolve(a, project_dir), asset_id(a), asset_type(a)
        key, sound_only = _key(aid), kind == "spoken_clip" and not a.get("width")
        item = {"id": aid, "key": key, "sha256": sha256_of(path), "label": source_label(a) or "NO SOURCE LABEL",
                "line": a.get("supports_line"), "quote": a.get("quote"), "warnings": a.get("warnings") or [], "url": a.get("source_url")}
        approval = a.get("approval") or {}
        if approval.get("status") == "approved" and approval.get("sha256") == item["sha256"]:
            item["in_use"] = True
        in_words = kind == "web_evidence" and path.suffix.lower() == ".txt"
        if in_words:
            item["text"] = a.get("title")
        if kind != "spoken_quote" and not sound_only and not in_words:
            still = _thumbnail(path, kind)
            if still is None:
                raise ValueError(f"{aid}: {path.name} cannot be shown, so it cannot be approved")
            still = _mark_quote(still, a.get("highlight_boxes") or [], 16 / 9)
            still.thumbnail((1200, 1200))
            still.save(out / f"{key}.jpg", quality=82)
            item["media"] = f"{key}.jpg"
        if kind in SPOKEN_TYPES:
            notes = clip_notes(a)
            item |= {"notes": notes[:3], "more": notes[3:]}
        if kind == "spoken_clip":
            name = f"{key}.{'mp3' if sound_only else 'mp4'}"  # a published page takes MP3 and MP4, not M4A
            picture = ["-vn", "-c:a", "libmp3lame"] if sound_only else ["-vf", "scale=640:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart"]
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), *picture, "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000",
                            "-b:a", "128k", str(out / name)], capture_output=True, timeout=120, check=True)
            item |= {"media": name, "sound": True, **({} if sound_only else {"poster": f"{key}.jpg"})}
        elif kind == "sourced_clip":
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-an", "-vf", "scale=640:-2", "-c:v", "libx264", "-preset",
                            "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out / f"{key}.mp4")],
                           capture_output=True, timeout=120, check=True)
            item |= {"media": f"{key}.mp4", "poster": f"{key}.jpg"}
        items.append(item)
    return {"title": title, "mode": "each", "key": _key(title), "items": items, "small": small}


def pick_section(title: str, options: list[dict[str, Any]], out_dir: Path | str) -> dict[str, Any]:
    """Pick-one cards. An option is ``{"id", "text"}`` and/or ``{"id", "path"}`` of a picture, with optional ``label``, ``notes``, ``warnings`` and source ``url``."""
    out, items = Path(out_dir), []
    out.mkdir(parents=True, exist_ok=True)
    for o in options:
        item = {"id": o["id"], "text": o.get("text"), "label": o.get("label"), "warnings": o.get("warnings") or [],
                "notes": o.get("notes") or [], "url": o.get("url")}
        if o.get("path"):
            still = _thumbnail(Path(o["path"]), "image")
            if still is None:
                raise ValueError(f"{o['id']}: picture cannot be shown")
            name = f"{_key(title + o['id'])}.jpg"
            still.thumbnail((1280, 1280))
            still.save(out / name, quality=85)
            item["media"] = name
        item["sha256"] = option_hash(o)
        items.append(item)
    return {"title": title, "mode": "one", "key": _key(title), "items": items}


def option_hash(option: dict[str, Any]) -> str:
    body = sha256_of(option["path"]) if option.get("path") else ""
    return hashlib.sha256(f"{body}|{option.get('text') or ''}".encode()).hexdigest()


def build_page(sections: list[dict[str, Any]], out_dir: Path | str, title: str,
               intro: str = "Tap to decide. Your answers are saved as you go.") -> Path:
    sections, n = [s for s in sections if s["items"]], 0
    if not sections:
        raise ValueError("nothing to approve")
    for s in sections:
        for item in s["items"]:
            item["n"] = n = n + 1
    data = json.dumps({"title": title, "intro": intro, "sections": sections}, ensure_ascii=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__TITLE__", html.escape(title)).replace("__DATA__", data)
    out = Path(out_dir) / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


def apply_decisions(asset_manifest: dict[str, Any], rows: list[dict[str, Any]], *, by: str,
                    project_dir: Path | str | None = None) -> dict[str, list[str]]:
    """Store the owner's taps in the manifest. ``rows`` are the ``data`` of the documents in ``decisions``."""
    result: dict[str, list[str]] = {"approved": [], "rejected": [], "unanswered": [], "changed": []}
    answers = {r["asset_id"]: r for r in rows if r.get("kind") == "vet"}
    for a in asset_manifest.get("assets", []):
        if not is_online(a):
            continue
        aid = asset_id(a)
        answer = answers.get(aid)
        if not answer or answer.get("status") not in ("approved", "rejected"):
            result["unanswered"].append(aid)
        elif answer.get("sha256") != sha256_of(_resolve(a, project_dir)):
            result["changed"].append(aid)
        else:
            set_approval(a, answer["status"], by=by, project_dir=project_dir, note=str(answer.get("note") or ""))
            result[answer["status"]].append(aid)
    return result


def picked(section_title: str, options: list[dict[str, Any]], rows: list[dict[str, Any]]) -> str | None:
    """The option the owner picked, or None when there is no answer or the option changed since."""
    hashes, key = {o["id"]: option_hash(o) for o in options}, _key(section_title)
    return next((r["choice"] for r in rows if r.get("kind") == "pick" and r.get("section") == key
                 and r.get("choice") in hashes and r.get("sha256") == hashes[r["choice"]]), None)
