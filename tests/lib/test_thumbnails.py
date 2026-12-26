import copy

import pytest

from lib.thumbnails import _still, names_subject, package_problems


def _props():
    said = "Rain has hit 107,000 people and a quarter of the rice is gone.".split()
    return {"cuts": [
        {"id": "g", "type": "graphic_scene", "source": "", "in_seconds": 3, "out_seconds": 8, "graphic": {"template": "globe", "source": "WMO, 2026",
         "content": {"views": [{"at": 0}], "countries": [{"name": "Peru", "label": "Floods", "at": 0}]}}},
        {"id": "v", "type": "video", "source": "flood.mp4", "in_seconds": 8, "out_seconds": 11, "sourceLabel": "REPRESENTATIONAL · NASA, 2016"}],
        "captions": [{"word": w, "startMs": i * 300, "endMs": i * 300 + 200} for i, w in enumerate(said)], "audio": {"narration": {"src": "n.wav"}}}


GOOD = {"subject": "El Niño",
        "thumbnails": [{"id": "a", "cut": "g", "layout": "headline", "text": "*El Niño* moved the rain"},
                       {"id": "b", "cut": "g", "layout": "figure", "figure": "107,000", "text": "hit by *El Niño*"},
                       {"id": "c", "cut": "v", "layout": "versus", "text": "El Niño", "sides": ["Dry", "Flooded"], "note": "NASA, 2016"}],
        "titles": [{"id": "t1", "text": "Where El Niño sent the rain"}, {"id": "t2", "text": "El Niño took a quarter of the rice"}, {"id": "t3", "text": "Why El Niño moved the rain"}]}


def test_good_package_passes():
    assert package_problems(_props(), GOOD) == []


@pytest.mark.parametrize("group,i,change,why", [
    ("thumbnails", 1, {"figure": "207,000"}, "not in the video"),
    ("thumbnails", 0, {"text": "This is far too long to read in any feed"}, "too many words"),
    ("thumbnails", 2, {"note": ""}, "another place or time"),
    ("thumbnails", 0, {"cut": "zz"}, "no scene"),
    ("titles", 0, {"text": "x" * 90}, "at most 70"),
    ("titles", 0, {"text": "Why El Niño moved the rain"}, "the same"),
    ("titles", 0, {"text": "Where the rain went"}, "does not name the subject"),
    ("thumbnails", 1, {"text": "hit by El Niño"}, "between stars"),
    ("thumbnails", 0, {"text": "Warm water moved"}, "does not name the subject"),
    ("titles", 0, {"text": "You won't believe this!!!"}, "clickbait"),
])
def test_bad_options_are_refused(group, i, change, why):
    package = copy.deepcopy(GOOD)
    package[group][i].update(change)
    assert why in "; ".join(package_problems(_props(), package))


def test_still_is_one_scene_without_small_print(tmp_path):
    job = _still(_props(), {**GOOD["thumbnails"][0], "at": 99}, (1280, 720), tmp_path / "a.jpg")
    cut = job["props"]["cuts"][0]
    assert (cut["in_seconds"], cut["out_seconds"]) == (0, 5) and job["frame"] == 149
    assert "label" not in cut["graphic"]["content"]["countries"][0] and cut["graphic"]["source"] and cut["graphic"]["thumbnail"]
    assert "audio" not in job["props"] and job["props"]["overlays"][0]["thumbnail"]["text"] == "*El Niño* moved the rain"


def test_a_scene_on_light_paper_can_have_dark_words(tmp_path):
    job = _still(_props(), {**GOOD["thumbnails"][0], "paper": True, "accent": "#D9480F"}, (1280, 720), tmp_path / "a.jpg")
    text = job["props"]["overlays"][0]["thumbnail"]
    assert text["paper"] is True and text["accent"] == "#D9480F"


def test_split_shows_two_real_pictures(tmp_path):
    props = _props()
    props["cuts"].append({"id": "d", "type": "video", "source": "dry.mp4", "in_seconds": 11, "out_seconds": 14, "source_in_seconds": 2, "sourceLabel": "REPRESENTATIONAL · NASA, 2015"})
    split = {"id": "c", "cuts": ["d", "v"], "at": [1, 0.5], "layout": "split", "text": "El Niño", "sides": ["Drought", "Flood"], "note": "NASA, 2015 and 2016"}
    package = {**GOOD, "thumbnails": [*GOOD["thumbnails"][:2], split]}
    assert package_problems(props, package) == []
    panels = _still(props, split, (1280, 720), tmp_path / "c.jpg")["props"]["overlays"][0]["thumbnail"]["panels"]
    assert [(p["src"], p["seconds"]) for p in panels] == [("dry.mp4", 3.0), ("flood.mp4", 0.5)]
    for change, why in (({"note": ""}, "another place or time"), ({"cuts": ["d", "g"]}, "footage or photos"), ({"cuts": ["d"]}, "footage or photos"), ({"cuts": ["d", "zz"]}, "no scene zz")):
        assert why in "; ".join(package_problems(props, {**package, "thumbnails": [*GOOD["thumbnails"][:2], {**split, **change}]}))


def test_subject_is_required_and_found_without_accents_or_in_chinese():
    assert "say what the video is about" in "; ".join(package_problems(_props(), {**GOOD, "subject": ""}))
    assert names_subject("WHY EL NINO matters", "El Niño") and names_subject("厄尔尼诺来了", "厄尔尼诺")
    assert not names_subject("Paint the wall", "AI")
