"""The end card credits what the video uses, no more and no less."""

import copy

import pytest

from lib import end_card as ec
from lib.graphic_scene import graphic_problems


def _clip(name, url="https://nasa.gov/film", **more):
    return {"asset_id": name, "asset_type": "sourced_clip", "path": f"/x/{name}.mp4", "title": "Life of the Monsoon", "source_url": url,
            "attribution": "Ann Lee / NASA, 2016", "license": "public domain", **more}


MANIFEST = {"assets": [
    _clip("flood"), _clip("flood2"), _clip("unused", url="https://nasa.gov/other", title="Never shown"),
    {"asset_id": "page", "asset_type": "web_evidence", "path": "/x/page.png", "page_image_path": "/x/page_full.png", "outlet": "NOAA",
     "source_url": "https://www.noaa.gov/a", "published_at": "2026-12-10"}]}
FACTS = {"facts": [
    {"fact_id": "f1", "claim": "c", "source_ref": {"kind": "url", "url": "https://wmo.int/a"}, "published_at": "2026-12-03", "retrieved_at": "2026-12-23"},
    {"fact_id": "f2", "claim": "c", "source_ref": {"kind": "url", "url": "https://noaa.gov/b"}, "published_at": "", "retrieved_at": "2026-12-23"}]}
NAMES = {"wmo.int": "World Meteorological Organization"}


def _props():
    def g(i, source):
        return {"id": f"g{i}", "type": "graphic_scene", "source": "", "in_seconds": 10 + i, "out_seconds": 11 + i, "graphic": {"template": "map", "source": source, "content": {}}}
    return {"cuts": [
        {"id": "a", "type": "video", "source": "flood.mp4", "source_in_seconds": 2, "in_seconds": 0, "out_seconds": 4},
        {"id": "b", "type": "video", "source": "/x/flood2.mp4", "in_seconds": 4, "out_seconds": 6},
        {"id": "c", "type": "article_card", "source": "", "in_seconds": 6, "out_seconds": 10, "evidence": {"image": "page_full.png", "label": "NOAA"}},
        g(0, "World Meteorological Organization, 22 Dec 2026"), g(1, "Reuters, Statistics Indonesia forecast, 1 Dec 2026. Earth image: NASA Blue Marble"),
        g(2, "Illustration, not to scale"), g(3, "Region used by NOAA"), g(4, "NOAA, ONI, Dec 2026")]}


def _credits(props=None, **more):
    return ec.build_credits(props or _props(), MANIFEST, FACTS, **{"outlets": NAMES, **more})


def test_lists_what_is_used_once():
    c = _credits()
    assert c["problems"] == []
    assert {r["name"]: r["detail"] for r in c["sources"]} == {
        "NOAA": "ONI · 10 Dec 2026", "World Meteorological Organization": "3 Dec 2026, 22 Dec 2026", "Reuters": "Statistics Indonesia forecast · 1 Dec 2026"}
    assert [(r["name"], r["by"], r["detail"]) for r in c["media"]] == [("Life of the Monsoon", "Ann Lee / NASA, 2016", "public domain"), ("NASA Blue Marble", "", "Earth image")]
    assert c["media"][0]["picture"] == {"src": "flood.mp4", "seconds": 3.0}
    assert ec.EARTH.is_file()


def test_a_source_is_named_once_however_the_scenes_word_it():
    def g(source):
        return {"id": "g", "type": "graphic_scene", "source": "", "in_seconds": 0, "out_seconds": 1, "graphic": {"template": "map", "source": source, "content": {}}}
    lines = ("TechCrunch, 30 Sep 2025; NPR, 24 Mar 2026", "The company's own papers, quoted by NPR, 11 Oct 2024", "LMU Munich, 60 people, 2023", "LMU Munich, 60 people, words translated, 2023",
             "Example Institute, read 26 Dec 2026", "This video's own clock")
    page = {"asset_id": "p", "asset_type": "web_evidence", "path": "/x/p.txt", "outlet": "The company, quoted by NPR", "source_url": "https://npr.org/a", "published_at": "2024-10-11"}
    card = {"id": "p", "type": "quote_card", "source": "", "in_seconds": 1, "out_seconds": 2, "evidence": {"record": "/x/p.txt"}}
    facts = {"facts": [{"fact_id": "f", "claim": "c", "outlet": "NPR", "source_ref": {"url": "https://npr.org/a"}, "published_at": "2024-10", "corroborated_by": ["https://second.example/a"]}]}
    c = ec.build_credits({"cuts": [card, *map(g, lines)]}, {"assets": [page]}, facts, second_sources=False)
    assert c["problems"] == [] and {r["name"]: r["detail"] for r in c["sources"]} == {
        "NPR": "The company · The company's own papers · 11 Oct 2024, 24 Mar 2026", "TechCrunch": "30 Sep 2025", "LMU Munich": "60 people · 2023", "Example Institute": "checked 26 Dec 2026"}


def test_the_makers_of_many_photos_are_named_together():
    photos = [{"asset_id": f"p{i}", "asset_type": "sourced_image", "path": f"/x/p{i}.jpg", "title": f"Photo {i}", "source_url": f"https://photos.example/{i}", "attribution": f"Maker {i % 15}",
               "license": "CC BY 2.0" if i else "CC BY-SA 4.0"} for i in range(20)]
    cut = {"id": "wall", "type": "graphic_scene", "source": "", "in_seconds": 0, "out_seconds": 5, "graphic": {"template": "print", "source": "Maker 1 · CC BY 2.0", "content": {"images": [{"src": p["path"]} for p in photos]}}}
    c = ec.build_credits({"cuts": [cut]}, {"assets": photos})
    assert c["sources"] == [] and c["problems"] == []
    assert [(r["name"], len(r["by"].split(", ")), len(r["urls"])) for r in c["media"]] == [("Photos, CC BY-SA 4.0", 1, 1), ("Photos, CC BY 2.0", 12, 16), ("Photos, CC BY 2.0", 3, 3)]
    assert ec.end_cards(c)[0]["graphic"]["content"]["dense"] and ec.end_card_problems(ec.add_end_card({"cuts": [cut]}, c), c) == []
    assert "names a photo" in ec.build_credits({"cuts": [cut]}, {"assets": []})["problems"][0]


def test_the_voices_of_one_owner_share_a_row_in_a_long_list():
    def voice(i, day, **more):
        return {"asset_id": f"v{i}", "asset_type": "spoken_clip", "path": f"/x/v{i}.mp4", "speaker": f"Speaker {i % 2}", "said_on": day, "attribution": "US Senate", "license": "public domain", "width": 1280,
                "title": f"Speaker {i % 2}, US Senate Committee on a Very Long Name, Washington, DC, {day}", "source_url": f"https://senate.example/{i}", **more}
    voices = [voice(0, "2019-06-25"), voice(1, "2023-02-14"), voice(2, "2019-06-25"), voice(3, "2025-07-23", speaker="Host", title="Host, A Show, 23 Jul 2025", attribution="A Show", license="fair-use excerpt", width=None)]
    cuts = [{"id": v["asset_id"], "type": "spoken_clip", "source": v["path"], "in_seconds": i, "out_seconds": i + 1} for i, v in enumerate(voices)]
    short = ec.build_credits({"cuts": cuts}, {"assets": voices})["media"]
    assert [r["name"] for r in short] == ["Speaker 0, 25 Jun 2019", "Speaker 1, 14 Feb 2023", "Speaker 0, 25 Jun 2019", "Host, A Show, 23 Jul 2025"]  # a long title never loses its date
    facts = {"facts": [{"fact_id": f"f{i}", "claim": "c", "outlet": f"Outlet {i}", "source_ref": {"url": f"https://o.example/{i}"}, "published_at": "2026-12-01"} for i in range(13)]}
    c = ec.build_credits({"cuts": cuts}, {"assets": voices}, facts)
    assert [(r["name"], r["by"], r["detail"], len(r["urls"])) for r in c["media"]] == [
        ("Voices, US Senate", "Speaker 0 (25 Jun 2019), Speaker 1 (14 Feb 2023)", "public domain", 3), ("Voices, A Show", "Host (23 Jul 2025)", "fair-use excerpt", 1)]
    assert ec.end_card_problems(ec.add_end_card({"cuts": cuts}, c), c) == []


def test_undated_page_shows_when_it_was_checked():
    facts = {"facts": [{**FACTS["facts"][1], "source_ref": {"kind": "url", "url": "https://x.org/b"}, "outlet": "X Institute"}]}
    row = ec.build_credits({"cuts": []}, {}, facts)["sources"][0]
    assert (row["name"], row["detail"]) == ("X Institute", "checked 23 Dec 2026")


def test_a_short_leaves_out_facts_it_does_not_use():
    assert "3 Dec" not in str(_credits(fact_ids={"f2"})["sources"])


def test_unknown_clip_and_unnamed_website_stop_the_card():
    props = _props()
    props["cuts"][0]["source"] = "mystery.mp4"
    assert "mystery.mp4" in _credits(props)["problems"][0]
    unnamed = _credits(outlets={})
    assert "wmo.int" in unnamed["problems"][0]
    with pytest.raises(ValueError, match="wmo.int"):
        ec.add_end_card(_props(), unnamed)


def test_card_follows_the_last_scene_and_is_replaced_not_repeated():
    out = ec.add_end_card(ec.add_end_card(_props(), _credits()), _credits())
    cards = [c for c in out["cuts"] if ec._is_card(c)]
    assert len(cards) == 1 and cards[0]["in_seconds"] == 15 and out["tailPaddingSeconds"] == 0
    assert ec.end_card_problems(out, _credits(out)) == []


def test_finds_a_source_added_after_the_card():
    out = ec.add_end_card(_props(), _credits())
    out["cuts"][3]["graphic"]["source"] = "Copernicus, 5 Dec 2026"
    found = " ".join(ec.end_card_problems(out, _credits(out)))
    assert "not on the end card: Copernicus" in found and "World Meteorological Organization (3 Dec 2026, 22 Dec 2026)" in found
    assert ec.end_card_problems(_props(), _credits()) == ["no end card"]


@pytest.mark.parametrize("tall", [False, True])
def test_a_long_list_continues_and_every_screen_passes(tall):
    credits = _credits()
    credits["sources"] = [{"name": f"Institute number {i} for the study of rather long names", "by": "", "detail": "1 Dec 2026", "urls": []} for i in range(20)]
    cards = ec.end_cards(credits, tall=tall)
    assert len(cards) > 1
    assert sum(len(s["rows"]) for c in cards for s in c["graphic"]["content"]["sections"]) == 22
    assert all(graphic_problems(c["graphic"], c["out_seconds"] - c["in_seconds"]) == [] for c in cards)
    assert all(a["out_seconds"] == b["in_seconds"] for a, b in zip(cards, cards[1:]))


def test_chinese_card_keeps_the_maker_and_needs_every_translation():
    from lib.localized_version import strings_to_translate

    zh = {**_props(), "language": "zh", "canvas": {"width": 1080, "height": 1920}}
    texts = strings_to_translate({"cuts": ec.end_cards(_credits(), tall=True)})
    assert "Ann Lee / NASA, 2016" not in texts and "Life of the Monsoon" in texts
    strings = {"NOAA": "NOAA", "ONI · 10 Dec 2026": "2026年12月10日", "World Meteorological Organization": "世界气象组织", "3 Dec 2026, 22 Dec 2026": "2026年12月3日、22日",
               "Reuters": "路透社", "Statistics Indonesia forecast · 1 Dec 2026": "印尼统计局预测 · 2026年12月1日", "Life of the Monsoon": "《季风的一生》",
               "public domain": "公有领域", "NASA Blue Marble": "NASA“蓝色弹珠”", "Earth image": "地球影像"}
    out = ec.add_end_card(zh, _credits(), strings=strings)
    assert "世界气象组织" in str(out["cuts"][-1]) and "Ann Lee / NASA, 2016" in str(out["cuts"][-1])
    assert ec.end_card_problems(out, _credits(out)) == []
    missing = copy.copy(strings)
    del missing["Reuters"]
    with pytest.raises(ValueError, match="Reuters"):
        ec.add_end_card(zh, _credits(), strings=missing)
