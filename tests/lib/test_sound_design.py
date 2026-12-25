"""Music dips under the voice, effects meet their moment on screen, and every sound file has a licence."""

import hashlib
import subprocess

import numpy as np
import pytest

from lib import sound_design as sd
from lib.attributions import build_attributions
from lib.music_bed import MOODS, make_bed


def _props():
    bars = {"template": "bar_chart", "content": {"title": "t", "bars": [{"label": "a", "value": 1, "at": 0.2}, {"label": "b", "value": 2, "at": 0.8, "tone": "warm"}]}}
    number = {"template": "big_number", "content": {"value": 9, "label": "people affected", "at": 0.2}}
    cuts = [{"id": "c0", "type": "video", "source": "a.mp4", "in_seconds": 0, "out_seconds": 3},
            {"id": "c1", "type": "graphic_scene", "graphic": bars, "in_seconds": 3, "out_seconds": 7},
            {"id": "c2", "type": "graphic_scene", "graphic": number, "in_seconds": 7, "out_seconds": 10}]
    return {"cuts": cuts, "captions": [{"word": "Look.", "startMs": 200, "endMs": 700}]}


def _tone(path, spans, seconds, hz=300):
    t = np.arange(int(seconds * sd.SR)) / sd.SR
    on = sum(((t >= a) & (t < b)).astype(float) for a, b in spans)
    sd._write(path, (np.sin(2 * np.pi * hz * t) * on * 0.3)[:, None])


def test_effects_follow_the_scene_and_grave_scenes_stay_silent():
    plan = sd.plan_effects(_props())
    assert [e["at"] for e in plan if e["sound"] == "data-bar-grow"] == [3.8, 4.4]
    assert not [e for e in plan if e["cut"] == "c2"]
    assert not [e for e in sd.plan_effects(_props(), quiet=("c1",)) if e["cut"] == "c1"]
    late = _props()
    late["cuts"][1]["scene_offset_seconds"] = 0.7  # a short that enters the scene late: bar 1 (0.8 s in) is now at 0.1 s
    assert [e["at"] for e in sd.plan_effects(late) if e["sound"] == "data-bar-grow"] == [3.1, 3.7]


def test_a_victim_count_in_chinese_is_grave():
    cut = {"id": "c", "in_seconds": 0, "out_seconds": 2}
    assert sd.is_grave(cut, [{"word": "六十多人", "startMs": 0, "endMs": 500}, {"word": "遇难", "startMs": 500, "endMs": 900}])
    assert not sd.is_grave(cut, [{"word": "award", "startMs": 0, "endMs": 500}])


def test_music_rises_only_in_pauses_and_is_down_before_the_next_word():
    speech = np.ones(1000, bool)
    speech[200:230] = speech[400:470] = speech[600:800] = False  # 0.3, 0.7 and 2 s
    lift = sd.music_lift(speech, 9)
    assert lift[speech].max() == 0 and lift[200:230].max() == 0
    assert 1 < lift[400:470].max() < 5
    assert lift[600:800].max() == pytest.approx(9)
    assert lift[799] < 0.1 and np.abs(np.diff(lift)).max() < 0.5


def test_mix_dips_the_music_places_the_effect_and_masters(tmp_path):
    _tone(tmp_path / "voice.wav", [(0.5, 3), (6, 9)], 9)
    _tone(tmp_path / "music.wav", [(0, 4)], 4, hz=800)  # shorter than the picture, so it is looped
    effects = [{"sound": "data-number-land", "at": 7.0, "gain_db": 0, "cut": "c2"}]
    report = sd.mix(_props(), tmp_path / "voice.wav", tmp_path / "music.wav", tmp_path / "out.wav", effects)
    assert sd.sound_problems(report) == [] and report["seconds"] == 10
    assert report["music_below_voice_db"] == pytest.approx(20, abs=3)

    music = sd._level(sd._read(tmp_path / "out.wav", 2, "highpass=f=700,highpass=f=700,highpass=f=700,lowpass=f=900"))
    assert np.median(music[430:520]) - np.median(music[150:250]) > 6

    plain = sd.mix(_props(), tmp_path / "voice.wav", tmp_path / "music.wav", tmp_path / "plain.wav", [])
    assert plain["loudest_effect_below_voice_db"] is None
    extra = np.abs(sd._read(tmp_path / "out.wav", 1) - sd._read(tmp_path / "plain.wav", 1) * 1)[:, 0]
    assert abs(int(extra[6 * sd.SR:8 * sd.SR].argmax()) / sd.SR + 6 - 7.0) < 0.06


def test_loud_music_is_refused(tmp_path):
    _tone(tmp_path / "voice.wav", [(0.5, 9)], 9)
    _tone(tmp_path / "music.wav", [(0, 10)], 10, hz=800)
    report = sd.mix(_props(), tmp_path / "voice.wav", tmp_path / "music.wav", tmp_path / "out.wav", [], music_db=-8)
    assert any("music is only" in p for p in sd.sound_problems(report))


def test_every_sound_is_the_licensed_file_and_is_credited():
    lib = sd.library()
    assert {p.stem for p in sd.SFX_DIR.glob("*.flac")} == set(lib["sounds"])
    for name, info in lib["sounds"].items():
        assert hashlib.sha256((sd.SFX_DIR / f"{name}.flac").read_bytes()).hexdigest() == info["sha256"]
    records = sd.effect_records(sd.plan_effects(_props()))
    assert records and all(r["license"] == "CC0-1.0" and r["source_url"] for r in records)
    assert len(build_attributions({"assets": records})) == 1


def test_music_bed_moods_and_seeds_differ(tmp_path):
    beds = [sd._read(make_bed(tmp_path / f"{m}{s}.wav", 6, m, s), 2) for m, s in [*((m, 0) for m in MOODS), ("calm", 1)]]
    assert all(len(b) == 6 * sd.SR and 0.05 < np.abs(b).max() < 0.5 for b in beds)
    assert not any(np.allclose(a, b) for i, a in enumerate(beds) for b in beds[i + 1:])


def test_replace_sound_keeps_the_picture(tmp_path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1", str(tmp_path / "v.mp4")], check=True)
    _tone(tmp_path / "s.wav", [(0, 1)], 1)
    out = sd.replace_sound(tmp_path / "v.mp4", tmp_path / "s.wav", tmp_path / "o.mp4")

    def picture(f):
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v", "-c", "copy", "-f", "md5", "-"], capture_output=True, text=True).stdout

    assert picture(out) == picture(tmp_path / "v.mp4")


def test_effects_follow_a_scene_that_was_stretched_for_another_voice():
    props = _props()
    props["cuts"][1].update(out_seconds=11, scene_clock=[[0, 0], [8, 4]])  # played at half speed
    props["cuts"][2].update(in_seconds=11, out_seconds=14)
    slow = [e["at"] for e in sd.plan_effects(props) if e["why"].startswith("bar")]
    normal = [e["at"] for e in sd.plan_effects(_props()) if e["why"].startswith("bar")]
    assert slow and slow == pytest.approx([3 + 2 * (t - 3) for t in normal])
