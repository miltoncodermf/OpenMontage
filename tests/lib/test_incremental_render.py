"""Only parts whose pixels can change get a new key, and every such change does."""

import copy

from lib.incremental_render import _caption_pages, plan_parts, total_frames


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


def test_caption_pages_match_the_composition():
    words = [{"word": "a", "startMs": 0, "endMs": 400}, {"word": "b.", "startMs": 400, "endMs": 800, "pageBreakAfter": True},
             {"word": "c", "startMs": 3000, "endMs": 3300}]
    assert [(a, b, len(w)) for a, b, w in _caption_pages({"captions": words})] == [(0, 45, 2), (90, 120, 1)]
    seven = [{"word": "x", "startMs": i * 300, "endMs": i * 300 + 200} for i in range(7)]
    assert [len(w) for _, _, w in _caption_pages({"captions": seven})] == [4, 3]  # not six words and then one alone
    clip = [{"type": "spoken_clip", "in_seconds": 1.0}]  # the narrator's words are gone when somebody else starts to speak
    assert [(a, b) for a, b, _ in _caption_pages({"captions": words, "cuts": clip})] == [(0, 30), (90, 120)]
