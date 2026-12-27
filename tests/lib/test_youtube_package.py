"""The package says what the video says, at the time it says it, and YouTube takes it."""

import copy

import pytest

from lib import youtube_package as yt

LINES = ["Rain fell on the hills in 2015.", "No.", "The river rose, and more than two million people who lived beside the long and winding water had to leave their homes behind.",
         "Then the sun came back.", "People went home."]
ZH = ["2015年，山上下了雨", "不是", "河水上涨，|200多万住在河边的人|不得不离开家园", "后来太阳出来了", "人们回家了"]


def _props():
    captions, at = [], 0.0
    for i, line in enumerate(LINES):
        seconds = 0.4 if line == "No." else 9.0
        words = line.split()
        captions += [{"word": w, "startMs": round((at + seconds * k / len(words)) * 1000), "endMs": round((at + seconds * (k + 1) / len(words)) * 1000)} for k, w in enumerate(words)]
        at += seconds + 2
    cuts = [{"id": f"c{i}", "type": "video", "source": f"clip{i}.mp4", "in_seconds": a, "out_seconds": b} for i, (a, b) in enumerate([(0, 13.2), (13.2, 24.3), (24.3, 46)])]
    return {"cuts": cuts, "captions": captions}


def _spec(**changes):
    return {"subject": "Río Flood", "title": "The Rio flood explained", "intro": "How the Río flood of 2015 began.",
            "chapters": [{"cut": "c0", "title": "Rain"}, {"cut": "c1", "title": "The river"}, {"cut": "c2", "title": "After"}],
            "tags": ["Rio flood", "rivers"], "hashtags": ["#Flood"], "translation": ZH, **changes}


MANIFEST = {"assets": [
    {"asset_id": "a", "asset_type": "sourced_clip", "path": "/home/someone/clips/clip1.mp4", "title": "River", "attribution": "NASA", "license": "public domain", "source_url": "https://example.org/river"},
    {"asset_id": "b", "asset_type": "sourced_clip", "path": "/home/someone/clips/unused.mp4", "title": "Unused", "attribution": "X", "license": "CC0", "source_url": "https://example.org/unused"}]}
FACTS = {"facts": [{"fact_id": "f", "source_ref": {"kind": "url", "url": "https://www.example.net/report"}, "published_at": "2015-06-01"}] * 2}


def test_good_package_is_written(tmp_path):
    files = yt.write_package(_props(), _spec(source_names={"example.net": "Example Institute"}), tmp_path, MANIFEST, FACTS)
    text = files["description.txt"].read_text()
    assert "00:00 Rain\n00:13 The river\n00:24 After" in text
    assert text.count("Example Institute · 1 Jun 2015: https://www.example.net/report") == 1
    assert "https://example.org/river" in text and "unused" not in text and "/home/" not in text
    assert files["tags.txt"].read_text() == "Rio flood, rivers\n"
    assert files["subtitles.zh-Hans.srt"].read_text().startswith("1\n00:00:00,000 --> ")
    named = {"facts": [{**FACTS["facts"][0], "outlet": "Journal of Rivers"}]}
    assert "Journal of Rivers · 1 Jun 2015: https" in yt.description(_props(), _spec(), MANIFEST, named)


def test_many_photos_are_credited_in_the_first_comment(tmp_path):
    photos = [{"asset_id": f"p{i}", "asset_type": "sourced_image", "path": f"/x/p{i}.jpg", "title": "A long title for a photo of the river " * 3, "attribution": f"Maker {i}", "license": "CC BY 2.0",
               "source_url": f"https://photos.example/{i}/" + "x" * 60} for i in range(30)]
    props, manifest = _props(), {"assets": [*MANIFEST["assets"], *photos]}
    props["cuts"][0]["graphic"] = {"template": "wall", "content": {"images": [{"src": p["path"]} for p in photos]}}
    assert "photos_in_comment moves" in " ".join(yt.problems_in(props, _spec(), manifest, FACTS))
    files = yt.write_package(props, _spec(photos_in_comment=True), tmp_path, manifest, FACTS)
    text, comment = files["description.txt"].read_text(), files["first-comment.txt"].read_text()
    assert "https://example.org/river" in text and "first comment" in text and "Maker 3" not in text
    assert comment.count("(CC BY 2.0): https://photos.example/") == 30 and "…”" in comment


def test_a_spoken_clip_is_listed_once_by_speaker_and_day():
    page = "https://senate.example/hearing"
    clip = {"asset_id": "c", "asset_type": "spoken_clip", "path": "/x/c.mp4", "speaker": "Ann Lee", "said_on": "2024-01-31", "attribution": "US Senate", "license": "public domain", "source_url": page,
            "title": "Ann Lee, " + "a long name of a committee, " * 4 + "31 Jan 2024"}
    still = {**clip, "asset_id": "s", "asset_type": "sourced_image", "path": "/x/s.jpg", "title": "A frame of the hearing"}
    props = _props()
    props["cuts"][0]["graphic"] = {"template": "print", "content": {"src": still["path"], "clip": clip["path"]}}
    facts = {"facts": [*FACTS["facts"], {"fact_id": "f9", "claim": "c", "outlet": "US Senate", "source_ref": {"url": page}, "published_at": "2024-01-31"}]}
    text = yt.description(props, _spec(photos_in_comment=True), {"assets": [still, clip]}, facts)
    assert text.count(page) == 1 and f"Ann Lee, 31 Jan 2024, US Senate (public domain): {page}" in text
    assert "A frame of the hearing" in yt.first_comment(props, {"assets": [still, clip]})


def test_subtitles_follow_the_voice():
    props = _props()
    for language, cues in yt.subtitles(props, ZH).items():
        assert all(c["end"] > c["start"] for c in cues) and all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:]))
        assert all(len(line) <= yt.LINE for c in cues for line in c["text"].split("\n"))
    en, zh = yt.subtitles(props, ZH).values()
    assert " ".join(c["text"].replace("\n", " ") for c in en) == " ".join(LINES)
    river = next(c for c in zh if c["text"].startswith("河水"))
    assert river["start"] == pytest.approx(13.4, abs=0.01)
    assert next(c for c in zh if c["text"] == "后来太阳出来了")["start"] == pytest.approx(24.4, abs=0.01)


@pytest.mark.parametrize("change, said", [
    ({"title": "A flood"}, "title: must name"),
    ({"intro": "How it began. " * 12 + "Río flood"}, "first 150"),
    ({"intro": "The Río flood hit 9,000 farms."}, "9000 is not in the video"),
    ({"intro": "The Río flood <b>explained</b>"}, "refuses < and >"),
    ({"tags": ["Rio flood"] + [f"a tag of words {i}" for i in range(40)]}, "as YouTube counts"),
    ({"chapters": [{"cut": "c0", "title": "A"}, {"cut": "c1", "title": "B"}]}, "at least 3"),
    ({"chapters": [{"cut": "c1", "title": "A"}, {"cut": "c1", "title": "B"}, {"cut": "c2", "title": "C"}]}, "00:00"),
    ({"chapters": [{"cut": "x", "title": "A"}]}, "no scene x"),
    ({"translation": ZH[:-1]}, "4 translated sentences for 5"),
    ({"translation": [ZH[0].replace("2015", "2016"), *ZH[1:]]}, "2015 missing"),
    ({"translation": [*ZH[:-1], "People回家了"]}, "still has People"),
    ({"translation": [*ZH[:-1], "人们" * 12]}, "add a '|'"),
])
def test_what_is_refused(change, said):
    assert any(said in p for p in yt.problems_in(_props(), _spec(**change)))


def test_chapter_in_the_middle_of_a_sentence():
    props = _props()
    props["cuts"][0]["out_seconds"] = props["cuts"][1]["in_seconds"] = 18
    props["cuts"][1]["out_seconds"] = props["cuts"][2]["in_seconds"] = 30
    assert sum("middle of" in p for p in yt.problems_in(props, _spec())) == 2


def test_short_has_no_chapters():
    props = {**_props(), "canvas": {"width": 1080, "height": 1920}}
    assert any("leave them out" in p for p in yt.problems_in(props, _spec()))
    assert yt.problems_in(props, _spec(chapters=[])) == []


def test_chinese_narration():
    props = _props()
    props["language"] = "zh"
    props["captions"] = [{"word": "2015", "startMs": 0, "endMs": 900}, {"word": "年下雨", "startMs": 900, "endMs": 3000, "pageBreakAfter": True},
                         {"word": "人们回家了", "startMs": 4000, "endMs": 7000, "pageBreakAfter": True}]
    spec = _spec(translation=["It rained in 2015.", "People went home."])
    assert any("spans" in p for p in yt.problems_in(props, spec))
    spans = [(0, 3), (4, 7)]
    assert yt.problems_in(props, spec, spans=spans) == []
    cues = yt.subtitles(props, spec["translation"], spans)
    assert [c["text"] for c in cues["zh"]] == ["2015年下雨", "人们回家了"] and cues["en"][1]["start"] == 4
    wrong = copy.deepcopy(spec) | {"translation": ["It rained in 1999.", "People went home."]}
    assert any("1999" in p for p in yt.problems_in(props, wrong, spans=spans))
