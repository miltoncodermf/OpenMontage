"""WS6: maps, charts and cards carry a source, build on cue and never stand still."""

import copy
import json
import shutil
import subprocess
from pathlib import Path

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

GLOBE = {"template": "globe", "source": "NASA Blue Marble", "content": {
    "views": [{"at": 0, "lon": 180, "lat": 0, "zoom": 1}, {"at": 1, "lon": -80, "lat": 0, "zoom": 1.8}],
    "countries": [{"name": "Peru", "tone": "wet", "at": 3, "label": "Peru", "lon": -75, "lat": -9}]}}
SECTION = {"template": "ocean_section", "source": "Illustration", "content": {
    "west": "Indonesia", "east": "Peru", "warm": [{"at": 0, "x": -0.5, "width": 0.4}, {"at": 3, "x": 0.4, "width": 0.4}],
    "marks": [{"kind": "rain", "at": 1, "label": "Rain"}]}}

FEED = {"template": "feed", "content": {"loud": True, "clips": [{"at": 0, "src": "a.jpg", "kind": "loud", "text": "You will *not* believe this", "seconds": 1}, {"at": 1.5, "src": "b.jpg"}],
                                        "quietAt": 3}}
WALL = {"template": "wall", "source": "NPR, 11 Oct 2024", "content": {"count": 260, "label": "videos", "at": 0.3, "seconds": 3, "images": [{"src": "a.jpg"}, {"src": "b.jpg"}, {"src": "c.jpg"}]}}
ENDINGS = {"template": "endings", "content": {"things": [{"src": "a.jpg", "name": "A book", "end": "has a last page", "at": 0.2}], "feed": {"images": [{"src": "a.jpg"}], "name": "A feed", "end": "never stops", "at": 2}}}
WORDS = {"template": "word_test", "source": "LMU Munich, 2023", "content": {"keys": ["WORD", "NO WORD", "SPECIAL KEY"], "words": [{"text": "GARDEN", "at": 0.2}, {"text": "PURPLE", "at": 1.2, "target": True, "press": 1.9}],
                                                                             "score": {"share": 80, "label": "Before the break", "at": 2.5}}}
SAID = {"name": "Online", "text": "You will not believe this", "levels": [0.1] * 40, "melody": [200.0, None, 210.0], "at": 0.2, "seconds": 2}
VOICES = {"template": "voices", "content": {"loud": SAID, "calm": {**SAID, "name": "At the table", "at": 3}}}
BRAIN = {"template": "brain", "source": "NIMH, 2023", "content": {"views": [{"at": 0, "yaw": 0}, {"at": 1, "yaw": 40}], "front": {"at": 2, "label": "Plans ahead"},
                                                                  "ages": {"at": 3.5, "seconds": 3, "from": 10, "to": 30, "done": [25, 29], "label": "Age"}}}
STAR = {"template": "star", "content": {"at": 0.2, "lines": [{"text": "= 1 clap", "at": 1}]}}


CARDS = {"template": "cards", "content": {"title": "The people behind the apps", "cards": [{"name": "Sam", "src": "a.jpg", "at": 0.2, "note": "Runs it", "noteAt": 3}, {"name": "Eva", "src": "b.jpg", "at": 0.6}],
                                          "spotlight": [{"card": 1, "at": 5}]}}
PRINT = {"template": "print", "content": {"src": "a.jpg", "ratio": 1.5, "lines": [{"text": "467 adults", "at": 1}, {"text": "2 weeks", "at": 3}]}}

AGENDA = {"template": "agenda", "content": {"title": "What this film shows", "chapters": [{"name": "The trick", "src": "a.jpg", "at": 0.3}, {"name": "The way out", "title": "The way out", "src": "b.jpg", "at": 2}]}}
STAIRS = {"template": "stairs", "content": {"title": "Four weeks to zero", "steps": [{"label": "Week 1", "text": "Count", "level": 1, "amount": "as usual", "at": 0.3},
                                                                                     {"label": "Week 2", "text": "Cut in half", "level": 0.5, "at": 2}, {"label": "Week 3", "text": "Zero", "level": 0}]}}


def change(graphic, **content):
    g = copy.deepcopy(graphic)
    g["content"].update(content)
    return g


def test_good_scenes_pass():
    assert graphic_problems(CHART, 6) == []
    assert graphic_problems(MAP, 7) == []
    assert graphic_problems(GLOBE, 6) == []
    assert graphic_problems(SECTION, 7) == []
    for scene in (FEED, WALL, ENDINGS, WORDS, VOICES, BRAIN, STAR, CARDS, PRINT, AGENDA, STAIRS):
        assert graphic_problems(scene, 7) == [], scene["template"]
    assert graphic_problems(change(AGENDA, current=2, at=0.2), 3) == []
    assert graphic_problems(change(STAIRS, backAt=4), 7) == []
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
    (change(GLOBE, views=[{"at": 0, "lon": 0, "lat": 0, "zoom": 5}]), 5, "zoom is 0.7"),
    (change(GLOBE, countries=[{"name": "Peru", "tone": "wet", "at": 1, "label": "Peru"}]), 5, "needs lon and lat"),
    (change(SECTION, marks=[{"kind": "snow", "at": 1}]), 7, "snow"),
    (change(SECTION, warm=[{"at": 0, "x": 2, "width": 0.4}]), 4, "west coast"),
    ({"template": "bar_chart", "source": "x", "content": {"title": "t", "bars": [{"label": "a", "value": -1, "at": 0}, {"label": "b", "value": 2, "at": 1}]}}, 4, "negative"),
    ({"template": "roadmap", "content": {"steps": ["a", "b"], "current": 3, "at": 0}}, 4, "current"),
    (change(FEED, clips=[{"at": 0, "src": "a.jpg"}, {"at": 0.2, "src": "b.jpg"}]), 5, "flicker"),
    (change(FEED, clips=[{"at": 1, "src": "a.jpg"}]), 5, "there at 0"),
    ({**WALL, "source": ""}, 5, "source"),
    (change(WALL, images=[{"src": "a.jpg"}]), 5, "3 different pictures"),
    (change(WORDS, words=[{"text": "GARDEN", "at": 0.2, "press": 0.9}]), 5, "only a target word"),
    (change(VOICES, loud={**SAID, "melody": [None]}), 7, "voice_shape"),
    (change(BRAIN, lines=[{"text": "a", "at": 1}]), 7, "same place"),
    (change(CARDS, cards=CARDS["content"]["cards"][:1]), 7, "2 to 4"),
    (change(CARDS, spotlight=[{"card": 2, "at": 1}]), 7, "no such card"),
    (change(CARDS, spotlight=[]), 11, "nothing new"),
    (change(PRINT, ratio=4), 6, "ratio"),
    (change(PRINT, lines=[{"text": "Far too long for a line beside it", "at": 1}]), 6, "line"),
    (change(AGENDA, current=3), 3, "current must be one of them"),
    (change(AGENDA, chapters=[{"name": "The trick", "src": "a.jpg"}, {"name": "The way out", "src": "b.jpg", "at": 1}]), 4, "malformed: 'at'"),
    (change(STAIRS, steps=[{"label": "Week 1", "text": "Count", "level": 1}, {"label": "Week 2", "text": "Zero", "level": 0, "at": 1}]), 4, "before the step in front"),
    (change(STAIRS, steps=[{"label": "Week 1", "text": "Count", "level": 7, "at": 0}, {"label": "Week 2", "text": "Zero", "level": 0, "at": 1}]), 4, "level is 0"),
    (change(BRAIN, ages={"at": 3, "seconds": 3, "from": 10, "to": 20, "done": [25, 29], "label": "Age"}), 7, "follow each other"),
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


def test_only_3d_scenes_ask_for_webgl():
    from tools.video.video_compose import VideoCompose

    assert VideoCompose._gl_args({"cuts": [{"graphic": MAP}, {"type": "video"}]}) == []
    assert VideoCompose._gl_args({"cuts": [{"graphic": GLOBE}]})[0].startswith("--gl=")


def test_a_big_number_is_sized_for_the_wider_end_of_its_count():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    src = Path(__file__).parents[2] / "remotion-composer/src"
    width = "const emWidth" + (src / "lib/language.ts").read_text(encoding="utf-8").split("export const emWidth", 1)[1].replace("(text: string)", "(text)")
    scene = (src / "components/graphics/index.tsx").read_text(encoding="utf-8").split("const BigNumber", 1)[1]
    lines = "const write" + scene.split("const write", 1)[1].split("return (", 1)[0].replace("(n: number)", "(n)")
    counts = [{"from": 115, "value": 0, "suffix": " minutes"}, {"value": 40, "suffix": " minutes"}, {"from": 98290, "value": 98299}, {"value": 1.91, "decimals": 2, "prefix": "€"}]
    script = f"{width}; const f = (c) => {{ {lines} return widest; }}; console.log(JSON.stringify({json.dumps(counts)}.map(f)))"
    assert json.loads(subprocess.check_output([node, "-e", script], text=True, encoding="utf-8")) == ["115 minutes", "40 minutes", "98,299", "€1.91"]
