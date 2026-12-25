"""A short keeps whole sentences, and its scenes, captions and sound stay in step."""

import subprocess

import pytest

from lib import shorts


def _props():
    captions = [{"word": w, "startMs": s * 5000 + i * 1000, "endMs": s * 5000 + i * 1000 + 900}
                for s in range(6) for i, w in enumerate(("One", "two", "three", "four."))]
    cuts = [{"id": f"c{i}", "type": "evidence_scene" if i == 1 else "video", "source": "", "evidence": {"quote": "q"}, "in_seconds": i * 3, "out_seconds": i * 3 + 3}
            for i in range(10)]
    return {"cuts": cuts, "captions": captions, "audio": {}}


def test_cut_down_keeps_scenes_and_captions_in_step():
    props = _props()
    short, ranges = shorts.cut_down(props, [0, 2, 3], min_seconds=5)
    assert len(ranges) == 2
    cuts, total = short["cuts"], sum(b - a for a, b in ranges)
    assert cuts[0]["in_seconds"] == 0 and cuts[-1]["out_seconds"] == pytest.approx(total, abs=0.01)
    assert all(a["out_seconds"] == pytest.approx(b["in_seconds"], abs=0.01) for a, b in zip(cuts, cuts[1:]))
    # At any moment of the short, the scene on screen is at the point it had in the long video.
    a = ranges[1][0]
    at = ranges[0][1] - ranges[0][0]
    late = next(c for c in cuts if c["in_seconds"] == pytest.approx(at, abs=0.01))
    original = next(c for c in props["cuts"] if late["id"].endswith(c["id"]))
    assert original["in_seconds"] + late["scene_offset_seconds"] == pytest.approx(a, abs=0.01)
    word = short["captions"][4]
    assert word["startMs"] / 1000 - at == pytest.approx(10 - a, abs=0.01)
    assert len(short["captions"]) == 12 and props == _props()


def test_length_and_order_are_checked():
    with pytest.raises(ValueError, match="run"):
        shorts.cut_down(_props(), [0])
    with pytest.raises(ValueError, match="rising"):
        shorts.cut_down(_props(), [3, 1])


def test_vertical_shows_quotes_as_text():
    out = shorts.vertical(_props(), "A headline")
    assert out["canvas"] == {"width": 1080, "height": 1920} and out["cuts"][1]["type"] == "quote_card"
    assert out["overlays"][-1]["type"] == "hook_title"


def test_vertical_keeps_the_sides_that_matter():
    props = _props()
    props["cuts"][0].update(type="", source="map.mp4")
    name = props["cuts"][0]["id"]
    out = shorts.vertical(props, whole=(name,))
    assert [bool(c.get("whole_picture")) for c in out["cuts"]] == [True] + [False] * (len(out["cuts"]) - 1)
    with pytest.raises(ValueError, match="nope"):
        shorts.vertical(props, whole=("nope",))


def test_cut_audio_length(tmp_path):
    src = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=10", str(src)], check=True)
    out = shorts.cut_audio(src, [(1, 3), (5, 6.5)], tmp_path / "b.wav")
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout)
    assert secs == pytest.approx(3.5, abs=0.01)
