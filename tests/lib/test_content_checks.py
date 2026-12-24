"""WS10: videos differ from each other, numbers have a dated source, phrasing and twin rules hold."""

import pytest

from lib.content_checks import (find_numbers, fingerprint, number_problems, phrasing_problems, record_fingerprint, screen_texts,
                                twin_problems, undated_source_problems, variety_problems)
from lib.footage import load_ledger, record_use

CUTS = [{"id": "c1", "type": "graphic_scene", "in_seconds": 0, "out_seconds": 4, "graphic": {"template": "globe", "source": "NASA", "content": {}}}]


def fact(claim, **kw):
    return {"fact_id": "f1", "claim": claim, "source_ref": {"kind": "url", "url": "https://example.org"}, "published_at": "2026-12-03", **kw}


@pytest.mark.parametrize("text,values", [
    ("floods have killed more than sixty people", [60]),
    ("more than a hundred thousand people", [100_000]),
    ("two million hectares", [2_000_000]),
    ("two hundred and fifty-three boats", [253]),
    ("shrink by a quarter", [0.25]),
    ("Half a degree counts", [0.5]),
    ("on the thirteenth of December", [13]),
    ("averaged 2.7 degrees, 107,000+ people, 79%", [2.7, 107_000, 79]),
    ("One patch connects all three, first of all", []),
])
def test_numbers_in_words_and_digits(text, values):
    assert [round(n["value"], 6) for n in find_numbers(text)] == values


@pytest.mark.parametrize("said,claim,ok", [
    ("a quarter less rice", "output down 25.29%", True),
    ("a third less rice", "output down 25.29%", False),
    ("averaged 2.7 degrees", "2.73 °C for September to November", True),
    ("averaged 2.8 degrees", "2.73 °C for September to November", False),
    ("more than sixty people", "64 people died", True),
    ("more than sixty people", "58 people died", False),
    ("more than sixty people", "300 people died", False),
    ("79 boats", "79% of the fish", False),
    ("up to a fifth", "up to 20% of world output", True),
    ("since 1950", "strongest since 1950", True),
    ("since 1951", "strongest since 1950", False),
])
def test_a_number_needs_a_fact_that_says_it(said, claim, ok):
    assert (number_problems([("s1", said)], {"facts": [fact(claim)]}) == []) is ok


def test_a_fact_needs_a_date_and_a_source():
    undated = fact("strongest since 1950", published_at="")
    assert "no dated source" in number_problems([("s1", "since 1950")], {"facts": [undated]})[0]


def test_numbers_on_screen():
    cut = {"id": "c2", "graphic": {"template": "big_number", "source": "WMO", "content": {"value": 107000, "suffix": "+", "label": "people affected"}}}
    assert ("c2", "more than 107,000") in screen_texts([cut])
    assert "no date" in undated_source_problems([cut])[0]
    cut["graphic"]["source"] = "WMO, 22 Dec 2026"
    assert undated_source_problems([cut]) == []
    assert undated_source_problems(CUTS) == []


def test_variety(tmp_path):
    ledger = tmp_path / "ledger.json"
    first = fingerprint(CUTS, look="ocean", hook_type="consequence", music="bed.wav")
    assert first["opening_shot"] == "globe"
    record_fingerprint(ledger, "v1", first)
    record_use(ledger, "v1", [], {"assets": []})  # must not drop the fingerprint
    assert load_ledger(ledger)[0]["fingerprint"] == first
    again = {**first, "look": "paper", "music": "other.wav"}
    assert "hook type, opening shot" in variety_problems(again, load_ledger(ledger), "v2")[0]
    assert variety_problems({**again, "hook_type": "question"}, load_ledger(ledger), "v2") == []
    assert variety_problems(first, load_ledger(ledger), "v1") == []
    for n in range(4):
        record_fingerprint(ledger, f"w{n}", {"look": f"l{n}", "hook_type": "myth", "opening_shot": f"o{n}", "music": f"m{n}"})
    assert variety_problems(again, load_ledger(ledger), "v2") == []
    assert "not one of" in variety_problems({**first, "hook_type": "vibes"}, [], "v2")[0]


def test_phrasing():
    text = "It's not a storm, it's a pattern. This isn't weather. It's climate. That is not luck, but physics."
    assert phrasing_problems(text, 60)
    assert phrasing_problems("It raises the odds. It does not decide your weather.", 60) == []


def test_twin():
    script = {"title": "How El Niño works", "sections": [{"text": "Warm water moves."}], "metadata": {"topic_area": "science"}}
    assert twin_problems(["presenter_pip"], script, ai_altered=True) == []
    assert "AI-altered" in twin_problems(["presenter_pip"], script, ai_altered=False)[0]
    assert twin_problems(["graphic_scene"], {}, ai_altered=False) == []
    assert "topic_area" in twin_problems(["presenter_pip"], {**script, "metadata": {}}, ai_altered=True)[0]
    assert "finance" in twin_problems(["presenter_pip"], {**script, "metadata": {"topic_area": "finance"}}, ai_altered=True)[0]
    sick = {**script, "sections": [{"text": "Ask your doctor about the dose."}]}
    assert "health" in twin_problems(["presenter_pip"], sick, ai_altered=True)[0]
