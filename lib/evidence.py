"""Asset records, source labels, vetting and lint for online material (Phase 2, WS4).

Every online asset (web page capture, sourced image or clip, a person speaking) carries one record in the asset manifest. The same
record drives the on-screen label, the description's source list and ``sources.json``, so the three cannot disagree.

Vetting: the owner looks at each asset on a contact sheet. An approval is bound to the file's SHA-256, so replacing or
re-capturing a file voids it.
"""

from __future__ import annotations

import hashlib
import html
import time
import urllib.parse
from pathlib import Path
from typing import Any

# "ai_image" is not online material, but it needs the same label, approval and render block (lib/ai_illustration.py).
SPOKEN_TYPES = {"spoken_clip", "spoken_quote"}  # real people's words, heard or on a card (lib/spoken_clips.py)
ONLINE_ASSET_TYPES = {"web_evidence", "sourced_image", "sourced_clip", "ai_image"} | SPOKEN_TYPES
EVIDENCE_VISUAL_TYPES = {"evidence_scene", "article_card", "quote_card", "social_post", "document_page"}
APPROVAL_STATES = ("pending", "approved", "rejected")
LABEL_MAX_CHARS = 90
SHEET_FONT = Path(__file__).resolve().parents[1] / "remotion-composer/src/fonts/SpaceGrotesk-latin.woff2"


def asset_type(asset: dict[str, Any]) -> str:
    return str(asset.get("asset_type") or asset.get("type") or "")


def asset_id(asset: dict[str, Any]) -> str:
    return str(asset.get("asset_id") or asset.get("id") or "")


def is_online(asset: dict[str, Any]) -> bool:
    return asset_type(asset) in ONLINE_ASSET_TYPES


def sha256_of(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def outlet_from_url(url: str) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def source_label(asset: dict[str, Any]) -> str:
    """The on-screen label, e.g. ``NOAA Climate.gov · 10 Dec 2026``. Empty only when the record names no source."""
    if asset_type(asset) == "ai_image":
        return "AI-made illustration, not a photo"
    if asset_type(asset) == "web_evidence":
        parts = [asset.get("outlet") or outlet_from_url(str(asset.get("source_url") or "")), _short_date(asset.get("published_at"))]
    elif asset_type(asset) == "spoken_quote":
        event, outlet = asset.get("event"), asset.get("outlet")
        parts = [", ".join(x for x in (event, _short_date(asset.get("said_on"))) if x), outlet if outlet != event else ""]
    else:
        parts = [asset.get("attribution") or outlet_from_url(str(asset.get("source_url") or "")), asset.get("license")]
    text = " · ".join(str(p).strip() for p in parts if p and str(p).strip())
    if asset.get("representational"):
        text = f"REPRESENTATIONAL · {text}" if text else ""
    return text if len(text) <= LABEL_MAX_CHARS else text[: LABEL_MAX_CHARS - 1].rstrip() + "…"


def _short_date(value: Any) -> str:
    """"8 Dec 2025"; a source that gives only a month or a year keeps that: "Dec 2025", "2025"."""
    raw = str(value or "")[:10]
    for form, shown in (("%Y-%m-%d", "%b %Y"), ("%Y-%m", "%b %Y"), ("%Y", "%Y")):
        try:
            t = time.strptime(raw, form)
        except ValueError:
            continue
        return (f"{t.tm_mday} " if form == "%Y-%m-%d" else "") + time.strftime(shown, t)
    return ""


def evidence_props(asset: dict[str, Any], spec: dict[str, Any], project_dir: Path | str | None = None,
                   kind: str = "", photo: dict[str, Any] | None = None) -> dict[str, Any]:
    """Props for the Remotion evidence scenes. The quote and the source always come from the record, never the plan.

    ``photo`` is a ``sourced_image`` record of the speaker for a quote card; ``spec["mark"]`` names a phrase to mark in the quote.
    """
    quote = str(asset.get("quote") or "")
    if spec.get("quote") and plain(spec["quote"]) not in quote:
        raise ValueError(f"{asset_id(asset)}: evidence_spec.quote is not part of the captured quote")
    if spec.get("mark") and plain(spec["mark"]) not in quote:
        raise ValueError(f"{asset_id(asset)}: evidence_spec.mark is not part of the captured quote")
    extra: dict[str, Any] = {"mark": spec["mark"]} if spec.get("mark") else {}
    if photo:
        extra["photo"] = {"src": str(_resolve(photo, project_dir).resolve()), "label": source_label(photo), **({"focus": spec["focus"]} if spec.get("focus") else {})}
    if asset_type(asset) == "spoken_quote":  # words without a picture; the file that was approved holds the text
        return {"quote": plain(spec.get("quote") or "") or quote, "author": asset.get("speaker"), "outlet": asset.get("speaker_role"),
                "date": _short_date(asset.get("said_on")), "label": source_label(asset), "record": str(_resolve(asset, project_dir).resolve()), **extra}
    # An article card shows the top of the page (masthead, headline); the other scenes show the crop around the quote.
    shown = {"path": asset["page_image_path"]} if kind == "article_card" and asset.get("page_image_path") else asset
    props = {
        "image": str(_resolve(shown, project_dir).resolve()),
        "imageWidth": asset.get("width"),
        "imageHeight": asset.get("height"),
        "boxes": asset.get("highlight_boxes") or [],
        "label": source_label(asset),
        "outlet": asset.get("outlet") or outlet_from_url(str(asset.get("source_url") or "")),
        "author": asset.get("author"),
        "date": _short_date(asset.get("published_at")),
        "headline": spec.get("headline") or asset.get("title"),
        "quote": plain(spec.get("quote") or "") or quote,
        "highlightAt": spec.get("highlight_at_seconds"),
        "zoom": spec.get("zoom"),
        "handle": spec.get("handle"),
        **extra,
    }
    if props["image"].endswith(".txt"):  # the words alone, without a picture of the page
        props["record"] = props.pop("image")
    return {k: v for k, v in props.items() if v not in (None, "")}


# --------------------------------------------------------------------------- vetting

def set_approval(asset: dict[str, Any], status: str, *, by: str, project_dir: Path | str | None = None, note: str = "") -> None:
    """Record the owner's decision on one asset. ``by`` is the person who looked at it, never the agent."""
    if status not in APPROVAL_STATES:
        raise ValueError(f"status must be one of {APPROVAL_STATES}")
    if not by.strip():
        raise ValueError("an approval names the person who gave it")
    asset["approval"] = {
        "status": status,
        "by": by,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sha256": sha256_of(_resolve(asset, project_dir)),
        **({"note": note} if note else {}),
    }


def _resolve(asset: dict[str, Any], project_dir: Path | str | None) -> Path:
    p = Path(str(asset.get("path") or ""))
    return p if p.is_absolute() or not project_dir else Path(project_dir) / p


def vetting_problems(asset_manifest: dict[str, Any], project_dir: Path | str | None = None,
                     only_ids: set[str] | None = None) -> list[str]:
    """Everything that blocks composition: unlabelled, unapproved, rejected or changed-since-approval assets."""
    problems = []
    for a in asset_manifest.get("assets", []):
        if not is_online(a) or (only_ids is not None and asset_id(a) not in only_ids):
            continue
        aid = asset_id(a)
        if not source_label(a):
            problems.append(f"{aid}: no source label can be made (needs outlet/attribution or source_url)")
        approval = a.get("approval") or {}
        status = approval.get("status", "pending")
        if status != "approved":
            problems.append(f"{aid}: {status}, not approved on the vetting sheet")
            continue
        path = _resolve(a, project_dir)
        if not path.is_file():
            problems.append(f"{aid}: file missing ({path.name})")
        elif sha256_of(path) != approval.get("sha256"):
            problems.append(f"{aid}: file changed after it was approved; show it to the owner again")
    return problems


def build_vetting_sheet(asset_manifest: dict[str, Any], out_path: Path | str, project_dir: Path | str | None = None,
                        columns: int = 2, title: str = "Online material to approve", first_number: int = 1) -> list[str]:
    """One phone-readable JPEG: numbered thumbnails with label, the line each supports and any warning.

    Returns the asset ids in number order, so "reject 3" maps back to an asset. ``first_number`` continues the numbering of an earlier sheet.
    People speaking are left out: they have to be heard, on ``lib/approval_page.vetting_section``.
    """
    from PIL import Image, ImageDraw, ImageFont

    assets = [a for a in asset_manifest.get("assets", []) if is_online(a) and asset_type(a) not in SPOKEN_TYPES]
    if not assets:
        raise ValueError("no online assets to vet")
    cell_w, img_h, text_h, pad = 620, 349, 300, 20
    rows = -(-len(assets) // columns)
    sheet = Image.new("RGB", (columns * (cell_w + pad) + pad, 90 + rows * (img_h + text_h + pad)), "#F4F1EA")
    draw = ImageDraw.Draw(sheet)

    def font(size: int):
        # Pillow's built-in font lacks accented letters such as the one in "El Niño".
        try:
            return ImageFont.truetype(str(SHEET_FONT), size)
        except OSError:
            return ImageFont.load_default(size=size)

    draw.text((pad, 26), title, font=font(36), fill="#15181D")
    for i, a in enumerate(assets):
        x = pad + (i % columns) * (cell_w + pad)
        y = 90 + (i // columns) * (img_h + text_h + pad)
        draw.rectangle([x, y, x + cell_w, y + img_h + text_h - pad], fill="#FFFFFF")
        thumb = _thumbnail(_resolve(a, project_dir), asset_type(a))
        if thumb is None:
            draw.text((x + 20, y + 150), "preview not readable", font=font(26), fill="#B3261E")
        else:
            thumb = _mark_quote(thumb, a.get("highlight_boxes") or [], cell_w / img_h)
            thumb.thumbnail((cell_w, img_h))
            sheet.paste(thumb, (x + (cell_w - thumb.width) // 2, y + (img_h - thumb.height) // 2))
        draw.rectangle([x, y, x + 64, y + 56], fill="#15181D")
        draw.text((x + 14, y + 8), str(i + first_number), font=font(34), fill="#FFFFFF")
        ty = y + img_h + 10
        for text, size, colour, lines in (
            (source_label(a) or "NO SOURCE LABEL", 24, "#15181D" if source_label(a) else "#B3261E", 2),
            (f"Quote: {a['quote']}" if a.get("quote") else "", 21, "#15181D", 3),
            (f"For: {a['supports_line']}" if a.get("supports_line") else "For: (no line given)", 21, "#4A5160", 3),
            ("; ".join(a.get("warnings") or []), 20, "#B3261E", 2),
        ):
            for line in _wrap(draw, text, font(size), cell_w - 24)[:lines]:
                draw.text((x + 12, ty), line, font=font(size), fill=colour)
                ty += size + 6
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    return [asset_id(a) for a in assets]


def _mark_quote(image, boxes: list[dict[str, float]], aspect: float):
    """Zoom to the quoted lines and tint them, so the sentence can be read on a phone."""
    from PIL import Image, ImageChops, ImageDraw

    if not boxes:
        return image
    w, h = image.size
    px = [(b["x"] * w, b["y"] * h, (b["x"] + b["w"]) * w, (b["y"] + b["h"]) * h) for b in boxes]
    tint = Image.new("RGB", image.size, "white")
    for p in px:
        ImageDraw.Draw(tint).rectangle(p, fill="#FFE04A")
    x1, y1, x2, y2 = min(p[0] for p in px), min(p[1] for p in px), max(p[2] for p in px), max(p[3] for p in px)
    cw = min(w, max((x2 - x1) * 1.12, (y2 - y1) * 2 * aspect, w * 0.4))
    ch = min(h, cw / aspect)
    left = min(max(0, (x1 + x2 - cw) / 2), w - cw)
    top = min(max(0, (y1 + y2 - ch) / 2), h - ch)
    return ImageChops.multiply(image, tint).crop((int(left), int(top), int(left + cw), int(top + ch)))


def _thumbnail(path: Path, kind: str):
    from PIL import Image, ImageOps

    try:
        if kind in ("sourced_clip", "spoken_clip"):
            import subprocess

            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1", "-f", "image2pipe",
                                  "-c:v", "mjpeg", "-"], capture_output=True, timeout=60, check=True).stdout
            import io

            return Image.open(io.BytesIO(raw)).convert("RGB")
        with Image.open(path) as im:
            return ImageOps.exif_transpose(im).convert("RGB")
    except Exception:  # noqa: BLE001 - the sheet says "preview not readable"
        return None


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for word in str(text).split():
        if lines and draw.textlength(f"{lines[-1]} {word}", font=font) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


# --------------------------------------------------------------------------- sources file

def build_sources(asset_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Entries for ``sources.json``: one per online asset, in manifest order."""
    keys = ("outlet", "title", "author", "published_at", "source_url", "archived_url", "retrieved_at", "rights_status",
            "license", "attribution", "quote", "speaker", "speaker_role", "event", "said_on", "corroborated_by")
    return [
        {"asset_id": asset_id(a), "asset_type": asset_type(a), "on_screen_label": source_label(a), **{k: a[k] for k in keys if a.get(k)}}
        for a in asset_manifest.get("assets", []) if is_online(a)
    ]


def plain(text: str) -> str:
    return " ".join(html.unescape(str(text or "")).split())
