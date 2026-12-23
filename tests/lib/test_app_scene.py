"""WS5: app scenes are refused when a target, the pace or the closing receipt is wrong."""

from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
from PIL import Image

from lib.app_scene import STEP_KINDS, TEMPLATES, app_problems, changes_per_minute, targets
from tools.video.scene_plan_adapter import ScenePlanAdapter

TERMINAL = {
    "template": "terminal",
    "content": {"lines": [{"kind": "cmd", "text": "pytest -q", "at": 0.3}, {"kind": "out", "text": "15 passed", "at": 2.0}]},
    "steps": [{"kind": "badge", "at": 0.1, "n": 1, "text": "Run"}, {"kind": "focus", "at": 3.0, "target": "line:2", "seconds": 3}],
}


def test_good_scene_passes_and_meets_the_pace():
    assert app_problems(TERMINAL, 6.0) == []
    assert changes_per_minute(TERMINAL, 6.0) >= 15


@pytest.mark.parametrize("change,message", [
    (lambda a: a["steps"][1].update(target="line:9"), "no target 'line:9'"),
    (lambda a: a["steps"][1].update(at=1.0, seconds=5), "appears at 2.0s, after the focus"),
    (lambda a: a["steps"].pop(), "end on the receipt"),
    (lambda a: a["steps"][1].update(seconds=1), "end on the receipt"),
    (lambda a: a["steps"].append({"kind": "wide", "at": 5.0}), "end on the receipt"),
    (lambda a: a["content"]["lines"][1].update(text="x" * 90), "longer than"),
    (lambda a: a.update(template="phone"), "unknown template"),
    (lambda a: a["content"].pop("lines"), "missing"),
    (lambda a: a["steps"].append({"kind": "speed", "at": 6.5, "text": "4x"}), "after the scene ends"),
])
def test_bad_scenes_say_why(change, message):
    app = copy.deepcopy(TERMINAL)
    change(app)
    assert message in "; ".join(app_problems(app, 6.0))


def test_a_long_still_stretch_is_refused():
    app = copy.deepcopy(TERMINAL)
    app["steps"][1]["seconds"] = 20
    assert "nothing happens from" in "; ".join(app_problems(app, 20.0))


def test_python_and_typescript_know_the_same_templates_and_steps():
    src = (Path(__file__).parents[2] / "remotion-composer/src/components/capture/types.ts").read_text(encoding="utf-8")
    assert set(re.findall(r'template: "(\w+)"', src)) == set(TEMPLATES)
    assert set(re.findall(r'kind: "(\w+)"; at', src)) == set(STEP_KINDS)


def test_adapter_resolves_assets_labels_web_images_and_refuses_bad_scenes(tmp_path):
    Image.new("RGB", (64, 36)).save(tmp_path / "p.png")
    manifest = {"assets": [{"asset_id": "web1", "asset_type": "web_evidence", "path": "p.png", "outlet": "Desk", "source_url": "https://example.org"}]}
    app = {"template": "browser", "content": {"url": "example.org", "image": "web1", "typeAt": 0.2},
           "steps": [{"kind": "click", "at": 2.0, "target": "page"}, {"kind": "focus", "at": 2.6, "target": "page", "seconds": 3}]}
    beat = {"beat_id": "b1", "visual_type": "app_scene", "duration_hint_seconds": 5, "app_spec": app}
    plan = {"version": "2.0", "sections": [{"section_id": "s", "script_section_id": "s", "visual_beats": [beat]}]}
    cut = ScenePlanAdapter(project_dir=tmp_path).compile(plan, manifest, [], {"s": 5.0})["cuts"][0]
    assert cut["type"] == "app_scene" and cut["sourceLabel"] == "Desk"
    assert cut["app"]["content"]["image"] == str((tmp_path / "p.png").resolve()) and app["content"]["image"] == "web1"
    beat["app_spec"]["steps"].pop()
    with pytest.raises(ValueError, match="receipt"):
        ScenePlanAdapter(project_dir=tmp_path).compile(plan, manifest, [], {"s": 5.0})


def test_targets_appear_when_their_content_does():
    assert targets(TERMINAL)["line:2"] == 2.0
