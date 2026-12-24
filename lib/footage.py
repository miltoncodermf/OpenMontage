"""Rules for sourced clips: which licences are allowed, how long a clip may run, and no footage used twice (Phase 2, WS7)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from lib.evidence import EVIDENCE_VISUAL_TYPES, asset_id, asset_type, is_online

POLICY_PATH = Path(__file__).resolve().parents[1] / "config/topic-tutorial/rights_policy.yaml"
ALLOWED = {"strict": {"public_domain", "stock"}, "cited": {"public_domain", "stock", "attribution"}}
SHORT_LICENSE = {"public_domain": "public domain", "stock": "free stock licence"}
_THIRD_PARTY = re.compile(r"©|\bcopyright(?:ed)?\b|\b(?:pond5|shutterstock|getty|istock|associated press|storyblocks|artbeats)\b", re.I)


def load_policy(path: Path | str = POLICY_PATH) -> dict[str, Any]:
    policy = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if policy.get("mode") not in ALLOWED:
        raise ValueError(f"rights_policy mode must be one of {sorted(ALLOWED)}")
    return policy


def rights_class(license_text: str) -> str:
    """``public_domain``, ``stock``, ``attribution``, ``restricted`` or ``unknown``, from a licence name or URL."""
    t = re.sub(r"[\s_]+", " ", str(license_text or "").lower())
    if re.search(r"\b(nc|nd)\b|non-?commercial|no-?deriv|all rights reserved", t):
        return "restricted"
    if re.search(r"public ?domain|\bcc-?0\b|\bcc zero\b|\bpdm\b|nasa media usage", t):
        return "public_domain"
    if re.search(r"\bcc[ -]by\b|creativecommons\.org/licenses/by|creative commons attribution", t):
        return "attribution"
    if re.search(r"\b(pexels|pixabay|unsplash|mixkit|coverr)\b", t):
        return "stock"
    return "unknown"


def rights_problem(license_text: str, policy: dict[str, Any]) -> str:
    """Why this licence is refused, or an empty string."""
    kind = rights_class(license_text)
    if kind in ALLOWED[policy["mode"]]:
        return ""
    return f"licence {kind.replace('_', ' ')} is not allowed in '{policy['mode']}' mode: {license_text or 'none given'}"


def short_license(license_text: str) -> str:
    """Licence wording that fits an on-screen label."""
    m = re.search(r"creativecommons\.org/licenses/(by(?:-sa)?)/([\d.]+)", str(license_text or ""), re.I)
    if m:
        return f"CC {m[1].upper()} {m[2]}"
    return SHORT_LICENSE.get(rights_class(license_text)) or str(license_text or "")


def third_party_hint(text: str) -> str:
    m = _THIRD_PARTY.search(text or "")
    return f"the description mentions '{m[0]}': part of it may belong to someone else" if m else ""


# --------------------------------------------------------------------------- checks on the compiled video

def footage_problems(cuts: list[dict[str, Any]], asset_manifest: dict[str, Any], policy: dict[str, Any] | None = None,
                     ledger: list[dict[str, Any]] | None = None, video_id: str = "") -> list[str]:
    """Everything wrong with the sourced clips in ``ScenePlanAdapter.compile()["cuts"]``."""
    policy = policy or load_policy()
    lo, hi = policy["clip_seconds"]["min"], policy["clip_seconds"]["max"]
    clips = {Path(str(a["path"])).name: a for a in asset_manifest.get("assets", []) if asset_type(a) == "sourced_clip"}
    recent = [v for v in ledger or [] if v.get("video") != video_id][-int(policy["no_reuse_across_last_videos"]):]
    used_before = {key: v["video"] for v in recent for key in v.get("source_keys", [])}
    problems, seen = [], {}
    for cut in cuts:
        clip = clips.get(Path(str(cut.get("source") or "")).name) if cut.get("type") == "video" else None
        if clip is None:
            continue
        cid, aid, key = cut["id"], asset_id(clip), source_key(clip)
        seconds = cut["out_seconds"] - cut["in_seconds"]
        if not lo - 0.05 <= seconds <= hi + 0.05:
            problems.append(f"{cid}: clip {aid} runs {seconds:.1f} s, allowed {lo:g} to {hi:g} s")
        length = float(clip.get("duration_seconds") or 0)
        if length and float(cut.get("source_in_seconds") or 0) + seconds > length + 0.05:
            problems.append(f"{cid}: clip {aid} is {length:.1f} s long and would freeze on its last frame")
        if clip.get("has_audio"):
            problems.append(f"{cid}: clip {aid} still has its sound")
        if refused := rights_problem(str(clip.get("license") or ""), policy):
            problems.append(f"{cid}: {aid}: {refused}")
        if key in seen:
            problems.append(f"{cid}: same footage as {seen[key]} ({key})")
        seen.setdefault(key, cid)
        if key in used_before:
            problems.append(f"{cid}: footage {key} was already used in '{used_before[key]}'")
    return problems


def source_key(asset: dict[str, Any]) -> str:
    return str(asset.get("source_key") or asset.get("source_url") or asset_id(asset))


def real_world_share(cuts: list[dict[str, Any]], asset_manifest: dict[str, Any]) -> float:
    """Share of the runtime showing sourced clips, sourced photos or web evidence."""
    online = {Path(str(a["path"])).name for a in asset_manifest.get("assets", []) if is_online(a) and asset_type(a) != "ai_image" and a.get("path")}
    total = sum(c["out_seconds"] - c["in_seconds"] for c in cuts)
    real = sum(c["out_seconds"] - c["in_seconds"] for c in cuts
               if c.get("type") in EVIDENCE_VISUAL_TYPES or Path(str(c.get("source") or "")).name in online)
    return round(real / total, 3) if total else 0.0


def load_ledger(path: Path | str) -> list[dict[str, Any]]:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []


def record_use(path: Path | str, video_id: str, cuts: list[dict[str, Any]], asset_manifest: dict[str, Any]) -> None:
    """Remember which footage a finished video used. Rendering the same video again replaces its entry."""
    shown = {Path(str(c.get("source") or "")).name for c in cuts}
    keys = sorted({source_key(a) for a in asset_manifest.get("assets", [])
                   if asset_type(a) == "sourced_clip" and Path(str(a["path"])).name in shown})
    ledger = load_ledger(path)
    entry = next((v for v in ledger if v.get("video") == video_id), None)
    if entry is None:
        ledger.append(entry := {"video": video_id})
    entry["source_keys"] = keys
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(ledger, indent=2), encoding="utf-8")
