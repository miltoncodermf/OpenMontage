import copy
from datetime import datetime, timezone

import pytest

from lib.video_modes import load_modes, mode_problems

NOW = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)


def _script(mode, seconds, wpm):
    parts = load_modes()[mode]["parts"]
    each = seconds / len(parts)
    return {"sections": [{"id": f"s{i}", "text": "word " * round(each * wpm / 60), "start_seconds": i * each, "end_seconds": (i + 1) * each} for i in range(len(parts))],
            "metadata": {"mode": mode, "roles": {f"s{i}": p for i, p in enumerate(parts)}}}


FACT = {"fact_id": "f1", "claim": "x", "key_claim": True, "source_ref": {"kind": "url", "url": "https://wmo.int/a"}, "retrieved_at": "2026-12-24T08:00:00Z",
        "published_at": "2026-12-22", "corroborated_by": ["https://www.reuters.com/b"], "source_type": "primary"}
BOARD = [{"in_seconds": 0, "out_seconds": 4, "graphic": {"template": "status_board", "content": {"asOf": "24 Dec 2026"}}}]
CHAIN = [{"in_seconds": 0, "out_seconds": 5, "graphic": {"template": "cause_chain", "content": {}}}]


def test_good_videos_pass_and_tutorials_are_left_alone():
    assert mode_problems(_script("news", 90, 160), {"facts": [FACT]}, BOARD, now=NOW) == []
    assert mode_problems(_script("science", 300, 145), {"facts": [FACT]}, CHAIN, now=NOW) == []
    assert mode_problems({"sections": []}, {}) == []


@pytest.mark.parametrize("fact,why", [
    ({"published_at": "2026-12-01"}, "days ago"),
    ({"published_at": None}, "without a published_at"),
    ({"corroborated_by": ["https://public.wmo.int/other"]}, "independent outlets"),
    ({"retrieved_at": "2026-12-20"}, "look these facts up again"),
    ({"key_claim": False}, "mark the key claims"),
])
def test_news_facts(fact, why):
    assert why in "; ".join(mode_problems(_script("news", 90, 160), {"facts": [{**FACT, **fact}]}, BOARD, now=NOW))


def test_structure_pace_and_scenes():
    script = _script("news", 300, 120)
    script["metadata"]["roles"] = {"s0": "why_it_matters", "s1": "what_happened"}
    text = "; ".join(mode_problems(script, {"facts": [FACT]}, CHAIN, now=NOW))
    for why in ("runs 60 to 180", "pace", "parts missing: proof, not_known, what_next", "out of order", "starts at 60 s", "status_board"):
        assert why in text
    weak = copy.deepcopy(FACT) | {"source_type": "secondary"}
    assert "primary source" in "; ".join(mode_problems(_script("science", 300, 145), {"facts": [weak]}, CHAIN, now=NOW))
