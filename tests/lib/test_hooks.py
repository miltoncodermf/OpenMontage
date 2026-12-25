"""Opening lines: early, about the subject, sourced and plain; the owner's pick reaches the script."""

import copy

import pytest

from lib import approval_page as ap
from lib import hooks as h

FACTS = {"facts": [
    {"fact_id": "f1", "claim": "This El Niño is the strongest since 1950", "source_ref": {"kind": "url", "url": "https://wmo.int/a"},
     "published_at": "2026-12-03", "retrieved_at": "2026-12-23", "confidence": "high"},
    {"fact_id": "f2", "claim": "Philippines: more than 2 million hectares of rice at risk", "source_ref": {"kind": "url", "url": "https://wmo.int/b"},
     "published_at": "2026-12-22", "retrieved_at": "2026-12-23", "confidence": "high"},
    {"fact_id": "f3", "claim": "Indonesia's rice output down 25.29% on the year", "source_ref": {"kind": "url", "url": "https://example.org/c"},
     "retrieved_at": "2026-12-23", "confidence": "medium"}]}
SCRIPT = {"sections": [{"id": "s1", "text": "Here is why."}, {"id": "s2", "text": "Rice."}, {"id": "s3", "text": "Records."}], "metadata": {}}


def option(text, facts=("f2",), claim=None, **more):
    return {"id": "x", "hook_type": "consequence", "text": text, "claim": claim or text.rstrip(".。"), "fact_ids": list(facts), "payoff": "s2", **more}


def package():
    return {"subject": "El Niño", "language": "en", "options": [
        option("Rice farms in the Philippines are in trouble, and El Niño is the cause.", id="slow", hook_type="contrast",
               claim="Rice farms in the Philippines are in trouble"),
        option("El Niño threatens more than two million hectares of rice.", id="rice"),
        option("This El Niño is the strongest since 1950.", ("f1",), id="record", hook_type="number", payoff="s3")]}


def problems(text, facts=("f2",), subject="El Niño", **more):
    return " | ".join(h.line_problems(option(text, facts, **more), subject, FACTS))


def test_good_openings_pass_in_both_languages():
    assert problems("El Niño threatens more than two million hectares of rice.") == ""
    assert problems("厄尔尼诺正威胁菲律宾200多万公顷稻田。", subject="厄尔尼诺") == ""
    assert problems("厄尔尼诺让印尼水稻减产约四分之一。", ("f3",), subject="厄尔尼诺") == ""
    assert problems("这次厄尔尼诺是1950年以来最强的。", ("f1",), subject="厄尔尼诺") == ""


@pytest.mark.parametrize("text, facts, subject, expected", [
    ("In Peru, the main anchovy season was cancelled this autumn, and the cause is El Niño.", ("f2",), "El Niño", "does not name El Niño"),
    ("Warm water threatens rice farms.", ("f2",), "El Niño", "does not name El Niño"),
    ("El Niño threatens nine million hectares of rice.", ("f2",), "El Niño", "no fact backs 'nine million'"),
    ("El Niño threatens rice farms.", (), "El Niño", "no sourced claim"),
    ("El Niño threatens rice farms.", ("f9",), "El Niño", "not in the fact sheet: f9"),
    ("El Niño is the worst threat to rice.", ("f2",), "El Niño", "do not say 'worst'"),
    ("You won't believe what El Niño does to rice.", ("f2",), "El Niño", "clickbait"),
    ("El Niño is hitting rice farms!", ("f2",), "El Niño", "clickbait"),
    ("In this video, El Niño and rice.", ("f2",), "El Niño", "warms up"),
    ("厄尔尼诺正威胁菲律宾900万公顷稻田。", ("f2",), "厄尔尼诺", "no cited fact backs 9,000,000"),
    ("震惊，厄尔尼诺威胁稻田。", ("f2",), "厄尔尼诺", "clickbait"),
    ("大家好，今天我们来聊厄尔尼诺。", ("f2",), "厄尔尼诺", "warms up"),
])
def test_weak_openings_are_refused(text, facts, subject, expected):
    assert expected in problems(text, facts, subject)


def test_a_point_made_late_is_refused():
    text = "El Niño is a pattern in the Pacific, and it threatens two million hectares of rice."
    assert "gets to the point" in problems(text, claim="it threatens two million hectares of rice")
    assert "exact words" in problems(text, claim="something else")


def test_the_three_must_differ_and_keep_their_promise():
    p = package()
    assert h.package_problems(p, FACTS, SCRIPT) == []
    p["options"][2].update(hook_type="consequence", payoff="s1")
    found = " | ".join(h.package_problems(p, FACTS, SCRIPT))
    assert "same hook type" in found and "`payoff` must name" in found
    assert "offer three openings" in h.package_problems({**p, "options": p["options"][:2]}, FACTS)
    assert any("not in the language" in x for x in h.package_problems({**package(), "language": "zh"}, FACTS))


def test_early_and_concrete_wins_and_a_repeated_type_loses_points():
    order = [o["id"] for o in h.ranked(package(), FACTS)]
    assert order[-1] == "slow"
    rice = package()["options"][1]
    fresh, repeated = h.score(rice, "El Niño", FACTS), h.score(rice, "El Niño", FACTS, recent_types=["consequence"])
    assert repeated["repeats"] and repeated["total"] < fresh["total"] <= 100
    ledger = [{"video": "a", "fingerprint": {"hook_type": "story"}}, {"video": "b"}, {"video": "me", "fingerprint": {"hook_type": "myth"}}]
    assert h.recent_hook_types(ledger, "me") == ["story"]


def test_the_pick_goes_from_the_page_into_the_script(tmp_path):
    cards = h.pick_options(package(), FACTS, SCRIPT)
    section = ap.pick_section("Opening line", cards, tmp_path)
    assert section["items"][0]["label"].startswith("Best score") and section["items"][0]["url"].startswith("https://wmo.int")
    assert any("wmo.int, published 2026-12" in n for n in section["items"][0]["notes"])
    item = next(i for i in section["items"] if i["id"] == "rice")
    row = {"kind": "pick", "section": section["key"], "choice": "rice", "sha256": item["sha256"]}
    chosen = next(o for o in package()["options"] if o["id"] == ap.picked("Opening line", cards, [row]))
    before = copy.deepcopy(SCRIPT)
    script = h.use_hook(SCRIPT, chosen)
    assert script["sections"][0]["text"] == "El Niño threatens more than two million hectares of rice. Here is why."
    assert script["metadata"]["hook_type"] == "consequence" and SCRIPT == before
    again = h.use_hook(script, package()["options"][2])
    assert again["sections"][0]["text"] == "This El Niño is the strongest since 1950. Here is why."
