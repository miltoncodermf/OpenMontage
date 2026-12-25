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


def _record(seconds, quiet=False):
    def say(i, text, wav):
        sf.write(str(wav), (0.0 if quiet else 0.3) * np.ones(int(24000 * seconds), dtype="float32"), 24000)
    return say


def test_scenes_follow_the_voice(tmp_path):
    props = _props()
    made = lv.speak(LINES, _record(3.0), tmp_path / "zh.wav", pauses=[0.5, 1.0])
    assert made["problems"] == [] and (tmp_path / "zh.wav").is_file()
    assert [a for a, _ in made["spans"]] == [0.15, 3.65] and made["seconds"] == 7.65
    zh = lv.localize(props, GOOD, LINES, made, "zh.wav")
    a, b = zh["cuts"]
    assert (a["in_seconds"], a["out_seconds"], b["out_seconds"]) == (0, 3.65, 7.65)
    assert a["scene_clock"] == [[0, 0], [3.65, 2]] and b["scene_clock"][-1] == [4.0, 2.5]
    assert zh["language"] == "zh" and zh["audio"]["narration"]["src"] == "zh.wav" and zh["audio"]["music"]["src"] == "m.wav"
    assert a["graphic"]["content"]["countries"][0] == {"name": "Peru", "tone": "wet", "label": "大雨"}
    assert "".join(w["word"] for w in zh["captions"]) == "降雨减少了25%60多人离开"


def test_overlapping_sentence_times_still_give_a_rising_clock(tmp_path):
    props = _props()
    props["captions"] = [{**w, "startMs": w["startMs"] + (300 if w["startMs"] else 0)} for w in props["captions"]]
    words = [{"word": "No.", "startMs": 2400, "endMs": 2500}]
    at = next(i for i, w in enumerate(props["captions"]) if str(w["word"]).endswith(".")) + 1
    props["captions"][at:at] = words
    out = lv.follow_voice(props, [(0.15, 3.0), (3.5, 4.0), (4.5, 7.0)], 8.0)
    for cut in out["cuts"]:
        clock = cut["scene_clock"]
        assert all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(clock, clock[1:]))


def test_captions_sit_on_the_recognised_words():
    heard = [("降雨", 0.5, 1.0), ("剪", 1.0, 1.2), ("少了", 1.2, 1.6), ("25%", 2.4, 3.0)]
    words = lv._caption_words(LINES[0], 10.0, 13.2, heard)
    at = {w["word"]: w["startMs"] for w in words}
    assert at["降"] == 10500 and at["25%"] == 12400 and 11000 <= at["减"] <= 11200
    assert all(x["startMs"] <= x["endMs"] <= y["startMs"] for x, y in zip(words, words[1:]))


def test_one_recording_of_several_sentences_is_split_where_they_are_heard(tmp_path):
    heard = [("降雨减少了", 0.2, 1.4), ("25%", 1.6, 2.4), ("60多人", 3.5, 4.4), ("离开", 4.6, 5.2)]
    made = lv.speak(LINES, _record(5.5), tmp_path / "zh.wav", together=[2], pauses=[1.0], hear=lambda wav: heard)
    assert made["problems"] == [] and made["spans"] == [(0.35, 2.55), (3.65, 5.35)]
    with pytest.raises(ValueError, match="hear"):
        lv.speak(LINES, _record(5.5), tmp_path / "x.wav", together=[2])


def test_breath_opens_the_gap_between_sentences(tmp_path):
    heard = [("降雨减少了", 0.2, 1.4), ("25%", 1.6, 2.4), ("60多人", 3.5, 4.4), ("离开", 4.6, 5.2)]
    made = lv.speak(LINES, _record(5.5), tmp_path / "zh.wav", together=[2], pauses=[1.0], breath=0.5, hear=lambda wav: heard)
    assert made["spans"] == [(0.35, 2.55), (4.15, 5.85)] and made["seconds"] == 7.15
    assert made["heard"][1][0][1] == pytest.approx(0.0, abs=0.01)
    audio, rate = sf.read(tmp_path / "zh.wav")
    assert (np.abs(audio[int(2.4 * rate): int(4.3 * rate)]) < 0.01).sum() == pytest.approx(0.5 * rate, rel=0.02)


def test_bad_recordings_are_refused(tmp_path):
    assert "silent" in lv.speak(LINES, _record(2, quiet=True), tmp_path / "a.wav")["problems"][0]
    assert "syllables a second" in lv.speak(LINES, _record(0.8), tmp_path / "b.wav")["problems"][0]
    wrong = lv.speak(LINES, _record(2.5), tmp_path / "c.wav", hear=lambda wav: [("完全不同的话", 0.1, 2.0)])
    assert "heard" in wrong["problems"][0] and not (tmp_path / "c.wav").exists()


def test_rednote_post():
    ok = {"subject": "厄尔尼诺", "title": "厄尔尼诺：一片暖水影响全球粮食", "body": "厄尔尼诺", "tags": ["厄尔尼诺", "科普", "气候"], "ai_label": True}
    assert lv.rednote_post_problems(ok) == []
    assert len(lv.rednote_post_problems({"title": "长" * 21, "body": "", "tags": []})) == 5


def test_numbers_are_said_the_way_a_narrator_says_them():
    said = lv.numbers_in_words("1950年以来，9月到11月高出2.7度，12月13日，60多人，200多万公顷，10万人，205米")
    assert said == "一九五零年以来，九月到十一月高出二点七度，十二月十三日，六十多人，两百多万公顷，十万人，两百零五米"
    with pytest.raises(ValueError, match="万"):
        lv.numbers_in_words("107000人")
    assert 2e6 in lv.chinese_numbers("200多万公顷稻田")
