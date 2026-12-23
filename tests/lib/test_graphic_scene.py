"""WS6: maps, charts and cards carry a source, build on cue and never stand still."""

import copy

import pytest

from lib.graphic_scene import cue_problems, graphic_problems
from tools.video.scene_plan_adapter import ScenePlanAdapter

CHART = {"template": "line_chart", "source": "NOAA, Dec 2026", "content": {
    "title": "Sea temperature", "yMin": -1, "yMax": 3, "yTicks": [0, 1], "xTicks": [[0, "Jan"]],
    "series": [{"name": "1997", "points": [[0, 0], [5, 2]], "at": 0.3, "seconds": 2}],
    "marks": [{"x": 5, "y": 2, "label": "peak", "at": 4}]}}
MAP = {"template": "map", "source": "NOAA, Dec 2026", "content": {
    "centerLon": 180, "views": [{"at": 0, "lon": 180, "lat": 0, "zoom": 1.2}, {"at": 3, "lon": 200, "lat": 0, "zoom": 2}],
    "countries": [{"name": "Peru", "tone": "wet", "at": 1}]}}


def change(graphic, **content):
    g = copy.deepcopy(graphic)
    g["content"].update(content)
    return g


def test_good_scenes_pass():
    assert graphic_problems(CHART, 6) == []
    assert graphic_problems(MAP, 7) == []
    assert graphic_problems({"template": "chapter", "content": {"number": 1, "total": 3, "title": "What it is"}}, 3) == []


@pytest.mark.parametrize("graphic,seconds,why", [
    ({**CHART, "source": ""}, 6, "source"),
    ({"template": "pie", "content": {}}, 6, "unknown template"),
    ({"template": "claim", "source": "x", "content": {"claim": "a", "at": 1}}, 4, "missing"),
    (CHART, 9, "nothing new"),
    (CHART, 4.2, "still building"),
    (change(CHART, yMax=1), 6, "outside the axis"),
    (change(MAP, countries=[{"name": "Atlantis", "tone": "wet", "at": 1}]), 7, "Atlantis"),
    (change(MAP, views=[{"at": 0, "lon": 0, "lat": 0, "zoom": 40}], countries=[{"name": "Peru", "tone": "wet", "at": 1}]), 5, "street-level"),
    ({"template": "bar_chart", "source": "x", "content": {"title": "t", "bars": [{"label": "a", "value": -1, "at": 0}, {"label": "b", "value": 2, "at": 1}]}}, 4, "negative"),
    ({"template": "roadmap", "content": {"steps": ["a", "b"], "current": 3, "at": 0}}, 4, "current"),
])
def test_bad_scenes_are_refused(graphic, seconds, why):
    if why == "Atlantis":
        from lib.graphic_scene import country_names

        if not country_names():
            pytest.skip("npm packages not installed")
    assert why in " ".join(graphic_problems(graphic, seconds))


def test_cues():
    assert cue_problems(CHART, {"peak": 4.2}) == []
    assert cue_problems(CHART, {"peak": 3.0}) == ["nothing starts on 'peak' at 3.00s"]


def _plan(graphic):
    return {"version": "2.0", "sections": [{"section_id": "s1", "visual_beats": [
        {"beat_id": "b1", "visual_type": "graphic_scene", "graphic_spec": graphic, "duration_hint_seconds": 6}]}]}


def test_adapter_passes_the_scene_on_and_refuses_a_bad_one():
    cut = ScenePlanAdapter().compile(_plan(CHART), {"assets": []}, [], {"s1": 6.0})["cuts"][0]
    assert cut["type"] == "graphic_scene" and cut["graphic"] == CHART
    with pytest.raises(ValueError, match="b1.*source"):
        ScenePlanAdapter().compile(_plan({**CHART, "source": ""}), {"assets": []}, [], {"s1": 6.0})
