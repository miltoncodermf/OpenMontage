"""The Chinese version must not keep English words, change a number or lose step with the scenes."""

import numpy as np
import pytest
import soundfile as sf

from lib import localized_version as lv


def _props():
    words = "Rain fell by 25 percent. More than sixty people left.".split()
    captions = [{"word": w, "startMs": i * 400, "endMs": i * 400 + 380} for i, w in enumerate(words)]
    return {"cuts": [
        {"id": "a", "type": "graphic_scene", "source": "", "in_seconds": 0, "out_seconds": 2, "graphic": {"template": "globe", "source": "NOAA, 1 Dec 2026",
         "content": {"countries": [{"name": "Peru", "tone": "wet", "label": "Heavy rain"}], "views": [{"at": 0}]}}},
        {"id": "b", "type": "quote_card", "source": "", "in_seconds": 2, "out_seconds": 4.5, "evidence": {"image": "x.png", "label": "NOAA", "quote": "Rain moved"}}],
        "captions": captions, "audio": {"narration": {"src": "en.wav", "volume": 1}, "music": {"src": "m.wav"}}}


GOOD = {"NOAA, 1 Dec 2026": "NOAA，2026年12月1日", "Heavy rain": "大雨", "NOAA": "NOAA · 中文翻译", "Rain moved": "雨带移动了"}
LINES = ["降雨减少了|25%。", "60多人|离开。"]


def test_finds_what_the_viewer_reads_and_leaves_lookup_names():
    assert set(lv.strings_to_translate(_props())) == set(GOOD)


def test_good_translation_passes():
    assert lv.translation_problems(_props(), GOOD, LINES) == []


@pytest.mark.parametrize("change,lines,why", [
    ({"Heavy rain": ""}, LINES, "not translated"),
    ({"Heavy rain": "Heavy 雨"}, LINES, "still has Heavy"),
    ({"NOAA": "NOAA"}, LINES, "translation"),
    ({"NOAA, 1 Dec 2026": "NOAA，2025年12月1日"}, LINES, "2026"),
    ({}, ["降雨减少了|四分之一。", "16人|离开。"], "sixty"),
    ({}, [LINES[0]], "1 narration sentences for 2"),
    ({}, ["降雨比去年同期平均水平减少了整整25%。", LINES[1]], "caption too long"),
])
def test_bad_translation_is_refused(change, lines, why):
    assert why in "; ".join(lv.translation_problems(_props(), {**GOOD, **change}, lines))


def test_chinese_numbers():
    assert lv.chinese_numbers("四分之一") >= {0.25, 25.0}
    assert 2e6 in lv.chinese_numbers("200多万公顷".replace("多", "")) and 107000 in lv.chinese_numbers("10.7万人")
    assert 2e6 in lv.chinese_numbers("两百万")


def test_speech_and_captions_follow_the_original(tmp_path):
    def say(text, wav, speed):
        sf.write(str(wav), 0.3 * np.ones(int(24000 * 1.7 / speed), dtype="float32"), 24000)

    props = _props()
    made = lv.speak(props, LINES, say, tmp_path / "zh.wav")
    assert made["problems"] == [] and (tmp_path / "zh.wav").is_file()
    assert [round(a, 2) for a, _ in made["spans"]] == [0.0, 2.0]
    zh = lv.localize(props, GOOD, LINES, made["spans"], "zh.wav")
    assert zh["language"] == "zh" and zh["audio"]["narration"]["src"] == "zh.wav" and zh["audio"]["music"]["src"] == "m.wav"
    assert zh["cuts"][0]["graphic"]["content"]["countries"][0] == {"name": "Peru", "tone": "wet", "label": "大雨"}
    assert "".join(w["word"] for w in zh["captions"]) == "降雨减少了25%60多人离开" and zh["captions"][-1]["endMs"] == round(made["spans"][1][1] * 1000)
    slow = lv.speak(props, LINES, lambda t, w, s: sf.write(str(w), 0.3 * np.ones(24000 * 4, dtype="float32"), 24000), tmp_path / "slow.wav")
    assert "shorten" in slow["problems"][0] and not (tmp_path / "slow.wav").exists()


def test_rednote_post():
    ok = {"subject": "厄尔尼诺", "title": "厄尔尼诺：一片暖水影响全球粮食", "body": "厄尔尼诺", "tags": ["厄尔尼诺", "科普", "气候"], "ai_label": True}
    assert lv.rednote_post_problems(ok) == []
    assert len(lv.rednote_post_problems({"title": "长" * 21, "body": "", "tags": []})) == 5
