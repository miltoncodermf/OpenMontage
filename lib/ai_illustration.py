"""AI-made illustrations: the last choice, for an idea that no real picture can show. Drawn, never photo-like, always labelled.

    brief = {"id": "future_farm", "line": <the narration it supports>, "subject": "a rice terrace drying out, seen from above",
             "style": "paper cut", "shows": "idea",
             "tried": [{"tool": "footage_scout", "query": "dry rice terrace", "why_not": "only green terraces"}, ...]}

``brief_problems`` must return ``[]`` before a model is called. ``make`` calls it once and keeps the result, so the same brief
is never paid for twice. The record it returns goes in the asset manifest: the label, the owner's approval, the source list
and the render block on unapproved files then work as they do for online material.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any, Callable

STYLES = ("flat vector", "paper cut", "watercolour", "ink drawing", "clay model", "isometric drawing", "cutaway drawing")
SHOWS = ("idea", "process", "future", "distant past", "too small to see")
MAX_PER_VIDEO, MAX_SHARE = 3, 0.10
LABEL = "AI-made illustration, not a photo"
LABEL_ZH = "AI生成插图，非照片"
_PHOTO = re.compile(r"\b(photo\w*|realis\w*|hyperreal\w*|lifelike|cinematic|documentary|news ?reel|cctv|footage|dslr|bokeh|\d+ ?mm lens|8k|raw photo|screenshot|satellite image)\b", re.I)
_WRITING = re.compile(r"\b(text|caption|headline|logo|sign saying|words|numbers|chart|graph|map|flag)\b", re.I)


def brief_problems(brief: dict[str, Any]) -> list[str]:
    problems = [f"{key}: missing" for key in ("id", "line", "subject") if not str(brief.get(key) or "").strip()]
    if brief.get("style") not in STYLES:
        problems.append(f"style: one of {', '.join(STYLES)}; a photo-like picture could be taken for a real one")
    if brief.get("shows") not in SHOWS:
        problems.append(f"shows: one of {', '.join(SHOWS)}; events, people and places that exist need a real picture")
    subject = str(brief.get("subject") or "")
    if hit := _PHOTO.search(subject):
        problems.append(f"subject: {hit.group(0)!r} asks for a photo")
    if hit := _WRITING.search(subject):
        problems.append(f"subject: {hit.group(0)!r}: models draw words, maps and charts wrongly, use graphic_scene")
    if names := re.findall(r"(?<=[a-z,] )[A-Z][a-z]+(?: [A-Z][a-z]+)+", subject):
        problems.append(f"subject: names {', '.join(names)}; do not draw real people, places or brands")
    tried = [t for t in brief.get("tried") or [] if t.get("query") and t.get("why_not")]
    if len(tried) < 2:
        problems.append("tried: at least two searches for a real picture, each with why it did not do")
    return problems


def prompt_for(brief: dict[str, Any]) -> str:
    return (f"{brief['style'].capitalize()} illustration of {brief['subject'].rstrip('. ')}. Clearly hand-made, simple shapes, one clear subject, "
            "calm background, no writing, no logos, no recognisable person.")


def make(brief: dict[str, Any], out_dir: Path | str, draw: Callable[[dict[str, Any]], Any], *, aspect: str = "16:9") -> dict[str, Any]:
    """``draw`` is the ``execute`` of one generation tool, chosen at the proposal, for example
    ``lambda i: ImageSelector().execute({**i, "preferred_tool": "local_diffusion"})``. Paid tools go through
    ``lib/paid_call_guard`` first. Do not leave the choice to the selector: it may answer with a stock photo.
    """
    if problems := brief_problems(brief):
        raise ValueError("; ".join(problems))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    prompt = prompt_for(brief)
    key = hashlib.sha256(f"{prompt}|{aspect}".encode()).hexdigest()
    path, record = out / f"{brief['id']}-{key[:12]}.png", out / f"{brief['id']}-{key[:12]}.json"
    if path.is_file() and record.is_file():
        return json.loads(record.read_text(encoding="utf-8"))
    width, height = {"16:9": (1344, 768), "9:16": (768, 1344), "1:1": (1024, 1024)}[aspect]
    result = draw({"prompt": prompt, "aspect_ratio": aspect, "width": width, "height": height, "output_path": str(path)})
    if not result.success:
        raise RuntimeError(f"no illustration: {result.error}")
    made = next((Path(p) for p in [str(path), *result.artifacts, str(result.data.get("output") or "")] if p and Path(p).is_file()), None)
    if made is None:
        raise RuntimeError("the tool reported success but wrote no picture")
    if made.resolve() != path.resolve():
        shutil.copyfile(made, path)
    provider = str(result.data.get("provider") or "")
    if provider in ("pexels", "pixabay"):
        path.unlink()
        raise RuntimeError(f"{provider} returns stock photos, not illustrations")
    asset = {"asset_id": brief["id"], "asset_type": "ai_image", "path": str(path), "supports_line": brief["line"], "prompt": prompt, "prompt_hash": key,
             "provider": provider or "unknown", "model": str(result.model or result.data.get("model") or "unknown"),
             "cost_usd": float(result.cost_usd or 0), "rights_status": "ai_generated", "tried": brief["tried"],
             "warnings": ["Made by an AI model. Check that nothing in it is wrong or could pass for a real scene."]}
    if result.seed is not None:
        asset["seed"] = result.seed
    record.write_text(json.dumps(asset, ensure_ascii=False, indent=1), encoding="utf-8")
    return asset


def share_problems(cuts: list[dict[str, Any]], asset_manifest: dict[str, Any]) -> list[str]:
    """Run on the final cuts: every AI picture carries its label, and they stay the exception."""
    names = {Path(str(a["path"])).name for a in asset_manifest.get("assets", []) if (a.get("asset_type") or a.get("type")) == "ai_image"}
    shown = [c for c in cuts if any(Path(str(c.get(k) or "")).name in names for k in ("source", "backgroundImage"))]
    problems = [f"{c['id']}: AI picture without the label {LABEL!r}" for c in shown if not str(c.get("sourceLabel") or "").startswith((LABEL, LABEL_ZH))]
    total = sum(c["out_seconds"] - c["in_seconds"] for c in cuts)
    share = sum(c["out_seconds"] - c["in_seconds"] for c in shown) / total if total else 0
    if len(shown) > MAX_PER_VIDEO or share > MAX_SHARE:
        problems.append(f"{len(shown)} AI pictures, {share:.0%} of the video; at most {MAX_PER_VIDEO} and {MAX_SHARE:.0%}")
    return problems
