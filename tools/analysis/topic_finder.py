"""List of video topics, trending ones and ones that matter to very many people, each with its main public sources. No key, no model call.

``gather`` reads the feeds in ``config/topic_sources.yaml`` and ranks the grouped stories. The agent picks from them, confirms
each with a second source, and passes its entries to ``write``, which refuses a weak list (``lib/topic_finder.py``).
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from lib.topic_finder import MAX_BYTES, candidates, load_config, looked_up, open_themes, read_source, render_list, topic_problems, when
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

KEEP_DAYS = 2
TRIES = 4  # YouTube's feeds answer 503 now and then


def fetch(url: str) -> bytes:
    """One public page. A busy server (5xx) gets three more tries; a refusal (4xx, blocked host) is final."""
    import requests

    for attempt in range(TRIES):
        with requests.get(url, timeout=(10, 25), headers={"User-Agent": "OpenMontage/1.0"}, stream=True) as r:
            if r.status_code >= 500 and attempt < TRIES - 1:
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
            raw = b""
            for part in r.iter_content(65536):
                raw += part
                if len(raw) > MAX_BYTES:
                    raise ValueError("answer larger than 5 MB")
            return raw
    raise AssertionError("unreachable")


def earlier_topics(folder: Path, run: str = "") -> list[dict[str, Any]]:
    """Topics of the lists in this folder, oldest first, without the list of ``run`` (which may be written again)."""
    lists = [p for p in sorted(folder.glob("topics-*.json")) if p.stem != f"topics-{run}"]
    return [t for p in lists for t in json.loads(p.read_text(encoding="utf-8"))["topics"]]


class TopicFinder(BaseTool):
    name = "topic_finder"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "topic_research"
    provider = "topic_finder"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC  # the feeds change by the hour, so a result is never reused
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:requests"]
    install_instructions = "No API keys. Needs internet access to the feeds in config/topic_sources.yaml."
    capabilities = ["topic_discovery", "feed_reading", "source_listing"]
    best_for = ["finding timely science and news stories worth a video, with their public sources"]
    not_good_for = ["checking a fact", "breaking news of the last hour"]
    related_skills = ["creative/topic-finding"]

    input_schema = {
        "type": "object",
        "required": ["output_dir"],
        "properties": {
            "output_dir": {"type": "string", "description": "Use the same folder every time: subjects of earlier lists are not offered twice."},
            "action": {"type": "string", "enum": ["gather", "write"], "default": "gather"},
            "limit": {"type": "integer", "default": 40, "minimum": 1, "maximum": 200, "description": "For gather: candidates returned."},
            "covered": {"type": "array", "items": {"type": "string"}, "description": "For write: subjects of videos already made."},
            "topics": {
                "type": "array",
                "description": "For write: the chosen topics, best first.",
                "items": {
                    "type": "object",
                    "required": ["subject", "title", "question", "why_now", "why_it_works", "visuals", "mode", "sources"],
                    "properties": {
                        "subject": {"type": "string", "description": "Its name, which the title must contain."},
                        "title": {"type": "string"},
                        "question": {"type": "string"},
                        "why_now": {"type": "string"},
                        "why_it_works": {"type": "string"},
                        "visuals": {"type": "string"},
                        "mode": {"type": "string", "enum": ["news", "science"]},
                        "kind": {"type": "string", "enum": ["trending", "wide"], "default": "trending",
                                 "description": "wide: not in the news, but about something a very large number of people live with."},
                        "who_it_touches": {"type": "string", "description": "For wide: how many people, with a number from a source."},
                        "theme": {"type": "string", "description": "For wide: the theme from gather that it came from."},
                        "event_date": {"type": "string", "description": "Date of a coming event that makes an older story timely."},
                        "what_changed": {"type": "string", "description": "Needed when the subject was covered before."},
                        "check_first": {"type": "string", "description": "What is still unsure."},
                        "sources": {"type": "array", "items": {
                            "type": "object",
                            "required": ["name", "url", "published", "type"],
                            "properties": {"name": {"type": "string"}, "url": {"type": "string"}, "published": {"type": "string"},
                                           "type": {"type": "string", "enum": ["primary", "news"]}},
                        }},
                    },
                },
            },
        },
    }
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=5, network_required=True)
    retry_policy = RetryPolicy(max_retries=0)
    side_effects = ["writes feeds.json, candidates.json, topics-<date-time>.json and topics-<date-time>.md to <output_dir>"]
    user_visible_verification = ["Open every source link of the list and check that it says what the entry says"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started, now = time.time(), datetime.now(timezone.utc)
        out_dir = Path(inputs["output_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        result = self._write(inputs, out_dir, now) if inputs.get("action") == "write" else self._gather(inputs, out_dir, now)
        result.duration_seconds = round(time.time() - started, 2)
        return result

    def _gather(self, inputs: dict[str, Any], out_dir: Path, now: datetime) -> ToolResult:
        config = load_config()

        def read(source: dict[str, Any]) -> list[dict[str, Any]] | str:
            try:
                return read_source(source, fetch, now)
            except Exception as exc:  # noqa: BLE001 - one silent feed must not end the search, and is reported
                return str(exc)[:200] or type(exc).__name__

        with ThreadPoolExecutor(max_workers=6) as pool:
            answers = dict(zip([s["name"] for s in config["sources"]], pool.map(read, config["sources"])))
        # A feed that is silent now may have answered a few hours ago; its stories are still this week's.
        kept_path = out_dir / "feeds.json"
        kept = json.loads(kept_path.read_text(encoding="utf-8")) if kept_path.is_file() else {}
        failed, reused = {}, []
        for name, a in answers.items():
            if isinstance(a, list):
                kept[name] = {"read_at": now.isoformat(), "stories": [{**s, "published": s["published"] and s["published"].isoformat()} for s in a]}
            elif name in kept and (now - when(kept[name]["read_at"])).days < KEEP_DAYS:
                answers[name] = [{**s, "published": when(s["published"])} for s in kept[name]["stories"]]
                reused.append(name)
            else:
                failed[name] = a
        kept_path.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
        stories = [s for a in answers.values() if isinstance(a, list) for s in a]
        found = candidates(stories, config, now)
        path = out_dir / "candidates.json"
        path.write_text(json.dumps({"gathered_at": now.isoformat(), "stories_read": len(stories), "not_read": failed, "candidates": found},
                                   indent=1, ensure_ascii=False), encoding="utf-8")
        used = [t["theme"] for t in earlier_topics(out_dir) if t.get("theme")]
        return ToolResult(success=bool(found), error=None if found else "no story in the window; see data.not_read",
                          data={"looked_up": looked_up(stories, now), "open_themes": open_themes(config["wide_themes"], used),
                                "already_listed": [t["subject"] for t in earlier_topics(out_dir)],
                                "candidates": found[: int(inputs.get("limit") or 40)], "candidates_total": len(found), "stories_read": len(stories),
                                "sources_read": len(answers) - len(failed), "not_read": failed, "from_earlier_read": reused}, artifacts=[str(path)])

    def _write(self, inputs: dict[str, Any], out_dir: Path, now: datetime) -> ToolResult:
        topics, config, gathered = inputs.get("topics") or [], load_config(), out_dir / "candidates.json"
        last = json.loads(gathered.read_text(encoding="utf-8")) if gathered.is_file() else {}
        # A list belongs to the feeds it was made from: writing it again replaces it, a later gather starts a new one.
        fresh = bool(last) and now - when(last["gathered_at"]) < timedelta(hours=6)
        run = f"{when(last['gathered_at']) if fresh else now:%Y-%m-%d-%H%M}"
        problems = topic_problems(topics, now=now, window_days=config["window_days"], wide_min=config["wide_topics_min"],
                                  earlier=[*(inputs.get("covered") or []), *(t["subject"] for t in earlier_topics(out_dir, run))])
        if problems:
            return ToolResult(success=False, error="; ".join(problems), data={"problems": problems})
        data, page = out_dir / f"topics-{run}.json", out_dir / f"topics-{run}.md"
        data.write_text(json.dumps({"written_at": now.isoformat(), "topics": topics}, indent=1, ensure_ascii=False), encoding="utf-8")
        page.write_text(render_list(topics, now.date(), list(last["not_read"]) if fresh else []), encoding="utf-8")
        return ToolResult(success=True, data={"topics": len(topics), "list": str(page)}, artifacts=[str(page), str(data)])
