"""Tap-to-approve sheet: answers reach the manifest only for the exact file that was shown."""

import json
import re

from PIL import Image

from lib import approval_page as ap


def _manifest(tmp_path):
    assets = []
    for i, colour in enumerate(("red", "green", "blue")):
        p = tmp_path / f"p{i}.png"
        Image.new("RGB", (800, 450), colour).save(p)
        assets.append({"asset_id": f"p {i}", "asset_type": "sourced_image", "path": str(p), "attribution": "A. Person", "license": "CC0",
                       "supports_line": "A line </script><b>x</b>"})
    return {"assets": assets + [{"asset_id": "own", "asset_type": "diagram", "path": "x"}]}


def _data(page):
    return json.loads(re.search(r'id="data" type="application/json">(.*?)</script>', page.read_text(), re.S)[1])


def test_taps_become_approvals_for_the_file_that_was_shown(tmp_path):
    m, out = _manifest(tmp_path), tmp_path / "page"
    data = _data(ap.build_page([ap.vetting_section(m, out)], out, "Approve <these>"))
    items = data["sections"][0]["items"]
    assert [i["n"] for i in items] == [1, 2, 3] and all((out / i["media"]).is_file() for i in items)
    rows = [{"kind": "vet", "asset_id": i["id"], "status": s, "sha256": i["sha256"], "note": "blurry" if s == "rejected" else ""}
            for i, s in zip(items, ("approved", "rejected", "approved"))]
    Image.new("RGB", (800, 450), "white").save(m["assets"][2]["path"])  # replaced after the owner looked
    assert ap.apply_decisions(m, rows, by="Owner") == {"approved": ["p 0"], "rejected": ["p 1"], "unanswered": [], "changed": ["p 2"]}
    assert m["assets"][1]["approval"]["note"] == "blurry" and "approval" not in m["assets"][2]


def test_pick_one(tmp_path):
    options = [{"id": "a", "text": "Title A"}, {"id": "b", "text": "Title B"}]
    data = _data(ap.build_page([ap.pick_section("Title", options, tmp_path)], tmp_path, "Pick"))["sections"][0]
    row = {"kind": "pick", "section": data["key"], "choice": "b", "sha256": data["items"][1]["sha256"]}
    assert ap.picked("Title", options, [row]) == "b"
    assert ap.picked("Thumbnail", options, [row]) is None
    assert ap.picked("Title", [options[0], {"id": "b", "text": "Reworded"}], [row]) is None
