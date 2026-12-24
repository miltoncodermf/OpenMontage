import pytest
from PIL import Image

from lib.ai_illustration import LABEL, brief_problems, make, share_problems
from lib.evidence import set_approval, source_label, vetting_problems
from lib.footage import real_world_share
from tools.base_tool import ToolResult

BRIEF = {"id": "farm", "line": "By 2060 this could be dry.", "subject": "a rice terrace drying out, seen from above", "style": "paper cut", "shows": "future",
         "tried": [{"query": "dry rice terrace", "why_not": "all green"}, {"query": "drought paddy", "why_not": "from 1994"}]}


@pytest.mark.parametrize("change,why", [
    ({}, None),
    ({"style": "photorealistic"}, "style"),
    ({"subject": "a cinematic photo of a flood"}, "asks for a photo"),
    ({"subject": "a road sign saying stop with text"}, "graphic_scene"),
    ({"subject": "a portrait of Jane Example"}, "real people"),
    ({"shows": "news event"}, "need a real picture"),
    ({"tried": BRIEF["tried"][:1]}, "two searches"),
])
def test_brief(change, why):
    problems = "; ".join(brief_problems({**BRIEF, **change}))
    assert (why in problems) if why else problems == ""


def test_made_once_labelled_and_blocked_until_approved(tmp_path):
    calls = []

    def draw(inputs):
        calls.append(inputs)
        Image.new("RGB", (64, 36), "teal").save(inputs["output_path"])
        return ToolResult(success=True, data={"provider": "stub"}, model="stub-1", seed=7)

    asset = make(BRIEF, tmp_path, draw)
    assert make(BRIEF, tmp_path, draw) == asset and len(calls) == 1
    assert "no writing" in calls[0]["prompt"] and asset["seed"] == 7
    manifest = {"assets": [asset]}
    assert source_label(asset) == LABEL and "not approved" in vetting_problems(manifest)[0]
    set_approval(asset, "approved", by="Owner")
    assert vetting_problems(manifest) == []

    cuts = [{"id": "a", "source": asset["path"], "sourceLabel": LABEL, "in_seconds": 0, "out_seconds": 4}, {"id": "b", "source": "x.mp4", "in_seconds": 4, "out_seconds": 60}]
    assert share_problems(cuts, manifest) == [] and real_world_share(cuts, manifest) == 0
    cuts[0] |= {"sourceLabel": "", "out_seconds": 30}
    assert len(share_problems(cuts, manifest)) == 2


def test_stock_photo_is_not_an_illustration(tmp_path):
    def draw(inputs):
        Image.new("RGB", (8, 8)).save(inputs["output_path"])
        return ToolResult(success=True, data={"provider": "pexels"})

    with pytest.raises(RuntimeError, match="stock"):
        make(BRIEF, tmp_path, draw)
    assert not list(tmp_path.glob("*.png"))
