"""Only parts whose pixels can change get a new key, and every such change does."""

import copy
import json
from pathlib import Path

from lib import incremental_render
from lib.incremental_render import _caption_pages, browsers_for, plan_parts, render_incremental, total_frames


def _props():
    return {
        "cuts": [{"id": f"c{i}", "type": "video", "source": f"{i}.mp4", "in_seconds": i * 4, "out_seconds": i * 4 + 4} for i in range(3)],
        "overlays": [{"type": "section_title", "text": "Hi", "in_seconds": 3, "out_seconds": 5}],
        "captions": [{"word": f"w{i}", "startMs": i * 500, "endMs": i * 500 + 400} for i in range(24)],
        "themeConfig": {"textColor": "#000000"}, "audio": {"narration": {"src": "a.wav"}}, "tailPaddingSeconds": 0,
    }


def _changed(tmp_path, edit):
    for i in range(3):
        (tmp_path / f"{i}.mp4").write_bytes(b"old")
    props = _props()
    before = plan_parts(props, [tmp_path], {})
    after = copy.deepcopy(props)
    edit(after)
    return [i for i, (a, b) in enumerate(zip(before, plan_parts(after, [tmp_path], {}))) if a["key"] != b["key"]]


def test_parts_cover_every_frame(tmp_path):
    parts = plan_parts(_props(), [tmp_path], {})
    assert [(p["from"], p["to"]) for p in parts] == [(0, 120), (120, 240), (240, 360)]
    assert total_frames({**_props(), "tailPaddingSeconds": 1}) == 390


def test_only_what_is_on_screen_counts(tmp_path):
    assert _changed(tmp_path, lambda p: p["audio"]["narration"].update(src="b.wav")) == []
    assert _changed(tmp_path, lambda p: p["cuts"][2].update(sourceLabel="NASA")) == [2]
    assert _changed(tmp_path, lambda p: p["overlays"][0].update(text="Bye")) == [0, 1]
    assert _changed(tmp_path, lambda p: p["captions"][0].update(word="Word")) == [0]
    assert _changed(tmp_path, lambda p: p["themeConfig"].update(textColor="#111111")) == [0, 1, 2]
    assert _changed(tmp_path, lambda p: (tmp_path / "1.mp4").write_bytes(b"new")) == [1]


def test_a_scene_that_only_moved_is_not_rendered_again(tmp_path):
    for i in range(3):
        (tmp_path / f"{i}.mp4").write_bytes(b"old")

    def moved(by, change=None):
        p = _props()
        for x in p["cuts"][1:] + p["overlays"]:
            x["in_seconds"], x["out_seconds"] = round(x["in_seconds"] + by, 3), round(x["out_seconds"] + by, 3)
        p["cuts"][0]["out_seconds"] = p["cuts"][1]["in_seconds"]
        p["captions"][7]["pageBreakAfter"] = True  # the end of a sentence
        for w in p["captions"][8:]:
            w["startMs"], w["endMs"] = w["startMs"] + round(by * 1000), w["endMs"] + round(by * 1000)
        for c in p["cuts"]:
            c.update(change or {})
        return [part["key"] for part in plan_parts(p, [tmp_path], {})]
    still, later = moved(0), moved(7.3)
    assert later[1:] == still[1:] and later[0] != still[0]
    assert len(set(still)) == 3
    padded = {**_props(), "tailPaddingSeconds": 1}  # an empty second at the end shows the moving background too
    assert plan_parts(padded, [tmp_path], {})[2]["key"] != still[2]
    # Text over the moving background of the composition does depend on the time.
    assert moved(7.3, {"type": "text_card"})[2] != moved(0, {"type": "text_card"})[2]


def test_two_browsers_share_the_parts_when_there_is_no_graphics_card(tmp_path, monkeypatch):
    assert [browsers_for("swangle", 9, cores=c) for c in (1, 4, 32)] == [1, 2, 4]
    assert browsers_for("angle", 9, cores=32) == browsers_for("swangle", 1, cores=32) == browsers_for("swangle", 0, cores=32) == 1
    cache, jobs = tmp_path / "cache", []

    def run(cmd, timeout, cwd):
        if cmd[0] == "node":
            jobs.append(json.loads(Path(cmd[2]).read_text()))
            assert Path(jobs[-1]["claims"]).is_dir()
        for p in jobs[-1]["parts"]:
            Path(p["output"]).write_bytes(b"x")
    monkeypatch.setattr(incremental_render.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(incremental_render, "_frame_count", lambda path: 360)
    report = render_incremental({**_props(), "audio": {}}, tmp_path / "out.mp4", cache, run, gl="swangle")
    assert len(jobs) == 2 and jobs[0] == jobs[1] and report["scenes_rendered"] == 3
    assert sorted(f.suffix for f in cache.iterdir()) == [".mp4"] * 3  # the job and the claims are gone


def test_caption_pages_match_the_composition():
    words = [{"word": "a", "startMs": 0, "endMs": 400}, {"word": "b.", "startMs": 400, "endMs": 800, "pageBreakAfter": True},
             {"word": "c", "startMs": 3000, "endMs": 3300}]
    assert [(a, b, len(w)) for a, b, w in _caption_pages({"captions": words})] == [(0, 45, 2), (90, 120, 1)]
    seven = [{"word": "x", "startMs": i * 300, "endMs": i * 300 + 200} for i in range(7)]
    assert [len(w) for _, _, w in _caption_pages({"captions": seven})] == [4, 3]  # not six words and then one alone
    clip = [{"type": "spoken_clip", "in_seconds": 1.0}]  # the narrator's words are gone when somebody else starts to speak
    assert [(a, b) for a, b, _ in _caption_pages({"captions": words, "cuts": clip})] == [(0, 30), (90, 120)]
