import copy

import pytest

from lib.thumbnails import _still, package_problems


def _props():
    said = "Rain has hit 107,000 people and a quarter of the rice is gone.".split()
    return {"cuts": [
        {"id": "g", "type": "graphic_scene", "source": "", "in_seconds": 3, "out_seconds": 8, "graphic": {"template": "globe", "source": "WMO, 2026",
         "content": {"views": [{"at": 0}], "countries": [{"name": "Peru", "label": "Floods", "at": 0}]}}},
        {"id": "v", "type": "video", "source": "flood.mp4", "in_seconds": 8, "out_seconds": 11, "sourceLabel": "REPRESENTATIONAL · NASA, 2016"}],
        "captions": [{"word": w, "startMs": i * 300, "endMs": i * 300 + 200} for i, w in enumerate(said)], "audio": {"narration": {"src": "n.wav"}}}


GOOD = {"thumbnails": [{"id": "a", "cut": "g", "layout": "headline", "text": "Where the *rain* went"},
                       {"id": "b", "cut": "g", "layout": "figure", "figure": "107,000", "text": "people hit"},
                       {"id": "c", "cut": "v", "layout": "versus", "sides": ["Dry", "Flooded"], "note": "NASA, 2016"}],
        "titles": [{"id": "t1", "text": "Where the rain went"}, {"id": "t2", "text": "A quarter of the rice is gone"}, {"id": "t3", "text": "Why the rain moved"}]}


def test_good_package_passes():
    assert package_problems(_props(), GOOD) == []


@pytest.mark.parametrize("group,i,change,why", [
    ("thumbnails", 1, {"figure": "207,000"}, "not in the video"),
    ("thumbnails", 0, {"text": "This is far too long to read in any feed"}, "too many words"),
    ("thumbnails", 2, {"note": ""}, "another place or time"),
    ("thumbnails", 0, {"cut": "zz"}, "no scene"),
    ("titles", 0, {"text": "x" * 90}, "at most 70"),
    ("titles", 0, {"text": "Why the rain moved"}, "the same"),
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
    assert "audio" not in job["props"] and job["props"]["overlays"][0]["thumbnail"]["text"] == "Where the *rain* went"
