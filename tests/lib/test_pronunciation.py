import re

import pytest

from lib import pronunciation as p


def test_kokoro_gets_sounds_and_the_possessive_ending():
    text, used = p.spoken("NOAA's view: El Niño, then La Niña.", "kokoro")
    assert text == "[NOAA's](/nˈOəz/) view: [El Niño](/ˌɛl nˈinjO/), then [La Niña](/lˌɑ nˈinjə/)."
    assert set(used) == {"NOAA", "El Niño", "La Niña"}


def test_other_english_voices_get_a_respelling():
    assert p.spoken("El Niño reached Kiribati's coast.", "english")[0] == "El Niño reached Kirri-bass's coast."


def test_chinese_without_spaces():
    assert p.spoken("美国机构NOAA说，秘鲁的鳀鱼少了。", "chinese")[0] == "美国机构诺亚说，秘鲁的提鱼少了。"


@pytest.mark.parametrize("text", ["NOAAH", "ensorcel", "Enso", "noaa.gov", "www.NOAA.gov/x"])
def test_part_of_another_word_is_left_alone(text):
    assert p.spoken(text, "kokoro")[0] == text


def test_longest_term_wins_and_nothing_is_replaced_twice():
    text, used = p.spoken("El Niño, Niño 3.4", "kokoro")
    assert text.count("](/") == 2 and set(used) == {"El Niño", "Niño"}
    assert p.spoken(text, "kokoro")[0] == text


def test_a_respelling_for_one_script_wins_over_the_list():
    assert p.spoken("NOAA and Qdrant", "kokoro", {"NOAA": "N O A A", "Qdrant": "kwadrant"})[0] == "N O A A and kwadrant"


def test_text_without_listed_names_does_not_change():
    for voice in p.FIELDS:
        assert p.spoken("Warm water heats the air. 暖水加热空气。", voice) == ("Warm water heats the air. 暖水加热空气。", {})


def test_recogniser_spelling_is_put_back_only_when_the_script_has_the_name():
    assert p.as_written("Noah says", "NOAA says") == "NOAA says"
    assert p.as_written("Noah built an ark", "Noah built an ark") == "Noah built an ark"


def test_unlisted_names():
    assert p.unlisted("El Niño hit Piura. The Humboldt current, says NOAA and SENAMHI. Peru's fishing stopped.") == ["Piura", "Humboldt", "SENAMHI"]
    assert p.unlisted("秘鲁的鳀鱼和鮟鱇，NOAA和WMO说。", "chinese") == ["WMO", "鮟", "鱇"]


def test_the_list_is_well_formed():
    data = p._load()
    for term, entry in data["terms"].items():
        assert set(entry) <= {"also", "ipa", "say", "zh", "heard"}, term
        assert entry.get("zh") or entry.get("ipa") or entry.get("say"), term
        assert not re.search(r"[/\[\]()ːoʊ]", entry.get("ipa", "").replace("ʊŋ", "")), f"{term}: misaki letters, not plain IPA"
        assert not any(p._rare(c) for c in entry.get("zh", "")), f"{term}: respell with common characters"


def test_the_kokoro_tool_sends_the_list_and_keeps_the_written_captions(tmp_path):
    import types

    import numpy as np

    from tools.audio.mlx_tts_provider import MlxTTSProvider

    sent = []
    tool = MlxTTSProvider()
    tool._kokoro_instance = types.SimpleNamespace(
        generate=lambda text, **_: sent.append(text) or types.SimpleNamespace(audio=np.ones(24000, dtype="float32") * 0.1, sample_rate=24000))
    result = tool.execute({"text": "NOAA says so.", "output_path": str(tmp_path / "a.wav"), "allow_fallback": False})
    assert result.success, result.error
    assert sent == ["[NOAA](/nˈOə/) says so."]
    assert [w["word"] for w in result.data["timestamps"]] == ["NOAA", "says", "so."]
    assert result.data["pronunciations"] == {"NOAA": "nˈOə"}


def test_the_presenter_voice_is_checked_against_the_written_text(tmp_path, monkeypatch):
    from lib import chatterbox_voice as cv

    checked, sent = [], []

    def synthesize(owner, donors, cands, sentences, out, **kw):
        sent.append(sentences)
        return {"candidates": [{"sr": 24000, "chunks": [{"idx": i, "raw": "x.wav", "text": s} for i, s in enumerate(sentences)]}]}

    monkeypatch.setattr(cv.chatterbox_runner, "available", lambda: (True, "ok"))
    monkeypatch.setattr(cv.chatterbox_runner, "synthesize", synthesize)
    monkeypatch.setattr(cv, "resolve_profile", lambda path: {"candidate": {"candidate_id": "c"}, "seed": 1, "speed": 1.0, "profile": {}, "owner_ref": "", "donor_refs": {}})
    monkeypatch.setattr(cv.vl, "asr_coverage", lambda wav, text: checked.append(text) or {"coverage": 1.0, "heard": text})
    monkeypatch.setattr(cv.vl, "assemble_chunks", lambda *a: 1.0)
    monkeypatch.setattr(cv.vl, "polish", lambda *a, **k: None)
    report = cv.synthesize_narration(tmp_path / "p.json", "Rain reached Kiribati today.", tmp_path / "o.wav")
    assert sent == [["Rain reached Kirri-bass today."]] and checked == ["Rain reached Kiribati today."]
    assert report["pronunciations"] == {"Kiribati": "Kirri-bass"}


def test_the_cloud_voice_uses_the_list_without_misaki(monkeypatch):
    import sys
    from types import SimpleNamespace

    monkeypatch.setitem(sys.modules, "misaki", None)
    espeak = SimpleNamespace(phonemize=lambda text, lang: text.lower())
    monkeypatch.setitem(sys.modules, "kokoro_onnx.tokenizer", SimpleNamespace(Tokenizer=lambda: espeak))
    monkeypatch.setitem(sys.modules, "kokoro_onnx", SimpleNamespace())
    assert p.kokoro_sounds("Evan Spiegel's app. (NOAA) agrees") == "evan spˈiɡəlz app. (nˈOə) agrees"
