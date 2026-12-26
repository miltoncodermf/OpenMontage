"""Real people speaking: exact words, an honest record, a gap in the narration, and no music under them."""

import copy
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from lib import sound_design as sd
from lib import spoken_clips as sc
from lib.approval_page import build_page, vetting_section
from lib.end_card import build_credits
from lib.evidence import evidence_props, set_approval, source_label, vetting_problems
from lib.incremental_render import plan_parts
from lib.localized_version import localize, strings_to_translate, translation_problems
from lib.research_contract import asset_rights_problems
from lib.shorts import cut_down, sentences
from lib.youtube_package import description, problems_in, subtitles
from tools.video.scene_plan_adapter import ScenePlanAdapter

QUOTE = "Ninety-nine percent of the apps try to keep kids longer."
SAID = "99% of the, uh, apps try to keep kids longer"


def _words(text, start=0.1, each=0.3):
    return [{"word": w, "startMs": round((start + i * each) * 1000), "endMs": round((start + i * each + 0.25) * 1000)} for i, w in enumerate(text.split())]


@pytest.fixture(scope="module")
def clip_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("clip") / "doctor.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4", "-f", "lavfi", "-i", "sine=f=500:d=4", "-c:a", "aac",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@pytest.fixture
def asset(clip_file):
    return {
        "asset_id": "doctor", "id": "doctor", "asset_type": "spoken_clip", "type": "spoken_clip", "path": str(clip_file), "source_tool": "spoken_clip",
        "speaker": "Jo Doe", "speaker_role": "Professor of Pediatrics, Example University", "event": "U.S. Senate hearing", "place": "Washington",
        "said_on": "2026-01-15", "recording_kind": "hearing", "quote": QUOTE, "heard": SAID, "words": _words(QUOTE),
        "title": "Jo Doe, U.S. Senate hearing, Washington, 15 Jan 2026", "source_url": "https://www.commerce.senate.gov/hearing", "file_url": "https://senate.example/file.mp4",
        "official_copy": "the committee's own player", "attribution": "U.S. Senate", "license": "public domain", "rights_status": "public_domain",
        "retrieved_at": "2026-12-26T00:00:00Z", "corroborated_by": ["https://www.govinfo.gov/transcript"], "shows_children": False,
        "before": "We looked at the apps that children use most, and at how they are built.", "after": "This makes it harder to stop when time is up.",
        "in_context": "The whole answer is about design that keeps children in apps.", "later": "nothing found, 26 Dec 2026",
        "supports_line": "Doctors looked inside the apps.", "duration_seconds": 4.0, "has_audio": True, "width": 640, "height": 360,
    }


def _props():
    said = "Doctors looked inside the apps. That design has a name. Then it stops."
    captions, at = [], 0.2
    for sentence in said.split(". "):
        words = _words(sentence.rstrip(".") + ".", at)
        captions, at = captions + words, words[-1]["endMs"] / 1000 + 0.4
    lines = sentences(captions)
    return {"cuts": [{"id": "a", "type": "text_card", "text": "x", "source": "", "in_seconds": 0, "out_seconds": lines[2]["start"] - 0.1},
                     {"id": "b", "type": "text_card", "text": "y", "source": "", "in_seconds": lines[2]["start"] - 0.1, "out_seconds": 30}],
            "captions": captions, "overlays": [{"type": "label", "text": "z", "in_seconds": 0.5, "out_seconds": 5}], "tailPaddingSeconds": 0}


# --------------------------------------------------------------------------- words

def test_words_are_compared_as_they_sound():
    assert sc.wording_differences(QUOTE, SAID) == []
    assert sc.wording_differences("My 13-year-old downloads short-form video", "my thirteen year old downloads short form video") == []
    assert sc.wording_differences("They can't use that s**t.", "They can't use that shit") == []
    assert sc.wording_differences("with weak brakes", "with weak breaks") == ["the caption has 'brakes' where 'breaks' is heard"]
    assert "'not'" in sc.wording_differences("It is harmful", "It is not harmful")[0]


def test_a_sentence_is_found_with_the_minute_around_it(tmp_path):
    (tmp_path / "t.srt").write_text("1\n00:00:10,000 --> 00:00:14,000\nI want to be clear.\n\n2\n01:02:00,000 --> 01:02:03,000\nBut first a story.\n\n"
                                    "3\n01:02:03,000 --> 01:02:08,000\nThe apps are <i>built</i> to keep kids longer.\n\n4\n01:02:08,000 --> 01:02:10,000\nBut parents can help.\n")
    words = sc.read_transcript(tmp_path / "t.srt")
    best = sc.find_words(words, "apps are built to keep the kids longer")[0]
    assert best["text"] == "apps are built to keep kids longer." and best["score"] > 0.9
    assert 3723 < best["start"] < 3725 and best["end"] == 3728
    assert best["before"] == "But first a story. The" and best["after"] == "But parents can help."
    assert "begins with “But”" in sc.context_warnings(best["text"], "A story.", best["after"])[0]
    with pytest.raises(ValueError, match="no timed words"):
        (tmp_path / "e.vtt").write_text("WEBVTT\n")
        sc.read_transcript(tmp_path / "e.vtt")


def test_a_misheard_word_takes_the_time_between_its_neighbours():
    heard = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate("all gas pedal with week breaks".split())]
    timed = sc.time_words("All gas pedal with weak brakes.", heard)
    assert [w["word"] for w in timed][-2:] == ["weak", "brakes."]
    assert timed[0] == {"word": "All", "startMs": 0, "endMs": 400}
    assert 1900 <= timed[4]["startMs"] < timed[4]["endMs"] <= timed[5]["startMs"] < timed[5]["endMs"] == 2900


# --------------------------------------------------------------------------- the record

def test_a_complete_record_has_no_problems(asset):
    assert sc.clip_problems(asset) == [] and asset_rights_problems({"assets": [asset]}) == []
    assert sc.title(asset) == asset["title"]


@pytest.mark.parametrize("change,problem", [
    ({"file_url": "https://www.youtube.com/watch?v=1"}, "never cut from youtube.com"),
    ({"source_tool": "video_downloader"}, "studying other videos only"),
    ({"official_copy": ""}, "official_copy"),
    ({"recording_kind": "film"}, "recording_kind"),
    ({"shows_children": None}, "shows_children"),
    ({"license": "All rights reserved"}, "does not allow this"),
    ({"license": "CC BY-NC 4.0"}, "does not allow this"),
    ({"license": "fair-use excerpt", "supports_line": ""}, "without comment it is not fair use"),
    ({"heard": "99% of the apps do not try to keep kids longer"}, "wording_note"),
    ({"words": []}, "timed captions are not the quote"),
    ({"before": ""}, "before"),
    ({"in_context": ""}, "in_context"),
    ({"said_on": "2026"}, "said_on"),
    ({"said_on": "2999-01-01"}, "said_on"),
    ({"later": None}, "later"),
    ({"corroborated_by": ["https://www.commerce.senate.gov/other-page"]}, "corroborated_by"),
    ({"duration_seconds": 14.0}, "allowed 2.5 to 12 s"),
    ({"has_audio": False}, "no sound"),
])
def test_what_a_record_must_have(asset, change, problem):
    assert problem in " ".join(sc.clip_problems({**asset, **change}))


def test_fair_use_and_a_checked_wording_pass(asset):
    fair = {**asset, "license": sc.FAIR_USE, "attribution": "Example News", "heard": "99% of the abs try to keep kids longer", "wording_note": "listened: she says apps"}
    assert sc.clip_problems(fair) == [] and source_label(fair) == "Example News · fair-use excerpt"
    assert any("could still object" in n for n in sc.clip_notes(fair)) and not any("could still object" in n for n in sc.clip_notes(asset))


# --------------------------------------------------------------------------- the timeline

def test_a_clip_opens_a_gap_and_keeps_everything_in_step(asset, tmp_path):
    props, voice = _props(), np.concatenate([np.full((sd.SR * 5, 1), 0.2, "float32"), np.full((sd.SR * 5, 1), 0.4, "float32")])
    sd._write(tmp_path / "voice.wav", voice)
    lines = sentences(props["captions"])
    out = sc.insert_clips(props, [{"after": 0, "asset": asset}, {"after": 1, "asset": {**asset, "asset_id": "second"}}], tmp_path / "voice.wav", tmp_path / "gaps.wav")
    assert props == _props()  # the original is left alone
    ids = [c["id"] for c in out["cuts"]]
    assert ids == ["a", "clip-doctor", "a-b", "clip-second", "b"]
    for left, right in zip(out["cuts"], out["cuts"][1:]):
        assert left["out_seconds"] == pytest.approx(right["in_seconds"], abs=0.002)
    first, rest = out["cuts"][1], out["cuts"][2]
    assert first["out_seconds"] - first["in_seconds"] == pytest.approx(4) and lines[0]["end"] < first["in_seconds"] < lines[1]["start"]
    assert rest["scene_offset_seconds"] == pytest.approx(first["in_seconds"], abs=0.002)  # the interrupted scene goes on where it was
    moved = sentences(out["captions"])
    assert [round(b["start"] - a["start"], 2) for a, b in zip(lines, moved)] == [0, 4, 8]
    assert [w["word"] for w in out["captions"] if w.get("pageBreakAfter")] == ["apps.", "name."]
    assert out["overlays"][0]["out_seconds"] == pytest.approx(first["in_seconds"])
    assert sc.insert_clips(props, [{"after": 0, "asset": asset}, {"after": 0, "asset": {**asset, "asset_id": "second"}}])["cuts"][1]["id"] == "clip-doctor"

    sound = sd._read(tmp_path / "gaps.wav", 1)
    at = lambda s: abs(float(sound[int(s * sd.SR)][0]))
    assert len(sound) / sd.SR == pytest.approx(18, abs=0.01)
    assert at(first["in_seconds"] - 0.05) > 0.1 and at(first["in_seconds"] + 0.05) == 0 and at(first["out_seconds"] - 0.05) == 0 and at(first["out_seconds"] + 0.05) > 0.1


def test_finished_video_is_checked_until_the_owner_said_yes(asset):
    good = sc.insert_clips(_props(), [{"after": 0, "asset": asset}])
    manifest = {"assets": [asset]}
    assert sc.spoken_clip_problems(good, manifest) == ["doctor: pending, not approved on the vetting sheet"]
    set_approval(asset, "approved", by="Owner")
    assert sc.spoken_clip_problems(good, manifest) == []

    def problems(change, record=asset):
        props = copy.deepcopy(good)
        change(props)
        return " ".join(sc.spoken_clip_problems(props, {"assets": [record]}))

    clip = lambda p: next(c for c in p["cuts"] if c["type"] == "spoken_clip")
    assert "talks over the clip" in problems(lambda p: p["captions"].append({"word": "late", "startMs": 2500, "endMs": 2900}))
    assert "play it whole" in problems(lambda p: clip(p).update(out_seconds=clip(p)["in_seconds"] + 2))
    assert "not the recorded quote" in problems(lambda p: clip(p)["clip"].update(quote="All apps."))
    assert "name tag" in problems(lambda p: clip(p)["clip"].update(speaker="Jo Smith"))
    assert "at most 25%" in problems(lambda p: p["cuts"].pop())
    assert "not in the asset manifest" in problems(lambda p: clip(p)["clip"].update(id="else"))
    assert "is not in it" in problems(lambda p: None, {**asset, "license": sc.FAIR_USE, "supports_line": "A line that was cut."})


def test_the_same_words_on_a_card(asset, tmp_path):
    card = sc.as_quote({**asset, "source_url": "https://news.example/interview"}, tmp_path / "quotes", outlet="Example News")
    assert sc.clip_problems(card) == [] and source_label(card) == "U.S. Senate hearing, 15 Jan 2026 · Example News"
    assert source_label({**card, "event": "Example News"}) == "Example News, 15 Jan 2026"
    cut = {"id": "q", "type": "quote_card", "in_seconds": 0, "out_seconds": 6, "evidence": evidence_props(card, {}, kind="quote_card")}
    assert cut["evidence"]["quote"] == QUOTE and cut["evidence"]["author"] == "Jo Doe" and "image" not in cut["evidence"]
    set_approval(card, "approved", by="Owner")
    props, manifest = {"cuts": [cut], "captions": []}, {"assets": [card]}
    assert sc.spoken_clip_problems(props, manifest) == []
    assert [(r["name"], r["detail"]) for r in build_credits(props, manifest)["sources"]] == [("Example News", "15 Jan 2026")]
    Path(card["path"]).write_text("other words")
    assert "file changed" in vetting_problems(manifest)[0]


def test_a_card_can_show_the_speaker_and_mark_a_phrase(asset, tmp_path):
    card = sc.as_quote({**asset, "source_url": "https://news.example/interview"}, tmp_path / "quotes", outlet="Example News")
    face = {"asset_id": "face", "asset_type": "sourced_image", "path": str(tmp_path / "face.jpg"), "attribution": "Ann Lee", "license": "CC BY 4.0", "source_url": "https://photos.example/1"}
    shown = evidence_props(card, {"mark": "keep kids longer", "focus": [0.5, 0.2]}, kind="quote_card", photo=face)
    assert shown["mark"] == "keep kids longer" and shown["photo"] == {"src": face["path"], "label": "Ann Lee · CC BY 4.0", "focus": [0.5, 0.2]}
    with pytest.raises(ValueError, match="mark is not part"):
        evidence_props(card, {"mark": "stop kids"}, kind="quote_card")


# --------------------------------------------------------------------------- sound, page, credits, subtitles, translation

def test_the_music_stops_while_a_person_speaks(asset, tmp_path):
    props = sc.insert_clips(_props(), [{"after": 0, "asset": asset}])
    clip = props["cuts"][1]
    t = np.arange(sd.SR * 34) / sd.SR
    voice = np.sin(2 * np.pi * 300 * t) * 0.3 * ((t < clip["in_seconds"] - 0.1) | (t > clip["out_seconds"] + 2))
    sd._write(tmp_path / "voice.wav", voice[:, None])
    sd._write(tmp_path / "music.wav", (np.sin(2 * np.pi * 3000 * t) * 0.3)[:, None])
    report = sd.mix(props, tmp_path / "voice.wav", tmp_path / "music.wav", tmp_path / "out.wav", sd.plan_effects(props))
    assert sd.sound_problems(report) == [] and report["spoken_clips"] == 1
    sound = sd._read(tmp_path / "out.wav", 1)[:, 0]

    def tone(hz, a, b):
        part = sound[int(a * sd.SR): int(b * sd.SR)]
        spectrum = np.abs(np.fft.rfft(part * np.hanning(len(part)))) / len(part)
        return 20 * np.log10(spectrum[int(hz * len(part) / sd.SR) - 3: int(hz * len(part) / sd.SR) + 4].max() + 1e-9)

    a, b = clip["in_seconds"], clip["out_seconds"]
    assert tone(500, a + 0.5, b - 0.5) == pytest.approx(tone(300, 0.2, a - 0.2), abs=2.5)  # as loud as the narrator
    assert tone(3000, a + 0.2, b - 0.1) < tone(3000, b + 1, b + 2) - 40
    assert not [e for e in sd.plan_effects(props) if a <= e["at"] < b]


def test_the_owner_hears_the_clip_and_reads_what_was_said_around_it(asset, tmp_path):
    voice = {**asset, "asset_id": "radio", "path": str(tmp_path / "radio.m4a")}
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=500:d=4", "-c:a", "aac", voice["path"]], check=True)
    del voice["width"], voice["height"]
    card = sc.as_quote({**asset, "asset_id": "printed"}, tmp_path / "quotes")
    section = vetting_section({"assets": [asset, voice, card]}, tmp_path / "page")
    page = build_page([section], tmp_path / "page", "Clips").read_text(encoding="utf-8")
    seen, radio, printed = section["items"]
    streams = lambda f: subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(tmp_path / "page" / f)], capture_output=True, text=True).stdout.split()
    assert sorted(streams(seen["media"])) == ["audio", "video"] and seen["sound"] and (tmp_path / "page" / seen["poster"]).is_file()
    assert radio["media"].endswith(".m4a") and streams(radio["media"]) == ["audio"] and "media" not in printed
    assert seen["notes"][0] == "Who: Jo Doe, Professor of Pediatrics, Example University" and "Free to use" in seen["notes"][2]
    assert any("harder to stop" in n for n in seen["more"]) and any("govinfo.gov" in n for n in seen["more"])
    assert "narrator reads them" in printed["notes"][2]
    assert "What was said around it" in page and "!i.sound" in page
    heard = sc.clip_notes({**asset, "context_source": "speech recognition"})
    assert any(n.startswith("Just before (as software heard it): ") for n in heard)


def test_credits_and_subtitles_name_the_speaker(asset):
    props = sc.insert_clips(_props(), [{"after": 0, "asset": {**asset, "license": sc.FAIR_USE}}])
    manifest = {"assets": [{**asset, "license": sc.FAIR_USE}]}
    credits = build_credits(props, manifest)
    assert credits["problems"] == [] and credits["media"][0]["name"] == asset["title"] and credits["media"][0]["detail"] == sc.FAIR_USE
    spec = {"subject": "apps", "title": "Apps", "intro": "Apps and kids.", "tags": ["apps"], "translation": ["医生查看了这些应用。", "这种设计有个名字。", "然后就停了。"],
            "clips": {"clip-doctor": "乔·多伊：99%的应用|都想让孩子多待一会儿。"}}
    text = description(props, spec, manifest)
    assert f"“{asset['title']}”, U.S. Senate (fair-use excerpt)" in text and "belong to their owners" in text
    assert not [p for p in problems_in(props, spec, manifest) if not p.startswith("chapters")]
    assert "no translation of the spoken clip clip-doctor" in " ".join(problems_in(props, {**spec, "clips": {}}, manifest))
    cues = subtitles(props, spec["translation"], None, spec["clips"])
    clip = props["cuts"][1]
    english = [c for c in cues["en"] if clip["in_seconds"] <= c["start"] < clip["out_seconds"]]
    assert english[0]["text"].startswith("Jo Doe: Ninety-nine percent") and all(a["end"] <= b["start"] + 1e-6 for a, b in zip(cues["en"], cues["en"][1:]))
    assert [c["text"] for c in cues["zh"]][1:3] == ["乔·多伊：99%的应用", "都想让孩子多待一会儿"]


def test_a_translated_video_keeps_the_persons_own_voice(asset):
    props = sc.insert_clips(_props(), [{"after": 0, "asset": asset}])
    clip = props["cuts"][1]
    texts = strings_to_translate(props)
    assert QUOTE in texts and "apps" not in texts and "Ninety-nine" not in texts
    strings = {t: "中文" for t in texts} | {QUOTE: "百分之九十九的应用|想把孩子留得更久。99%", "15 Jan 2026": "2026年1月15日"}
    narration = ["医生查看了这些应用。", "这种设计有个名字。", "然后就停了。"]
    assert translation_problems(props, strings, narration) == []
    assert "clip caption too long" in " ".join(translation_problems(props, {**strings, QUOTE: "百分之九十九的应用都想方设法把孩子留得更久99%"}, narration))
    voice = {"spans": [(0.2, 3.0), (7.4, 9.0), (9.5, 11.0)], "heard": [None] * 3, "seconds": 12.0, "problems": []}
    zh = localize(props, strings, narration, voice, "zh.wav")["cuts"]
    new = next(c for c in zh if c["type"] == "spoken_clip")
    assert new["out_seconds"] - new["in_seconds"] == pytest.approx(clip["out_seconds"] - clip["in_seconds"], abs=0.002) and 3.0 <= new["in_seconds"] < 3.4
    assert "".join(w["word"] for w in new["clip"]["words"]).startswith("百分之九十九的应用") and "|" not in new["clip"]["quote"]
    assert new["clip"]["words"][0]["startMs"] == clip["clip"]["words"][0]["startMs"]
    with pytest.raises(ValueError, match="leave .* s of silence after sentence 0"):
        localize(props, strings, narration, {**voice, "spans": [(0.2, 3.0), (4.0, 6.0), (6.5, 8.0)]}, "zh.wav")


def test_a_short_keeps_the_clip_with_the_sentences_around_it(asset):
    props = sc.insert_clips(_props(), [{"after": 0, "asset": asset}])
    assert [c["type"] for c in cut_down(props, [0, 1], min_seconds=1)[0]["cuts"]] == ["text_card", "spoken_clip", "text_card"]
    assert "spoken_clip" not in [c["type"] for c in cut_down(props, [1, 2], min_seconds=1)[0]["cuts"]]


# --------------------------------------------------------------------------- plan and renderer

def test_a_clip_has_its_own_section_in_the_scene_plan(asset, tmp_path):
    beat = {"beat_id": "b1", "visual_type": "text_card", "text": "x", "duration_hint_seconds": 4}
    spoken = {"beat_id": "b2", "visual_type": "spoken_clip", "asset_requirements": ["doctor"]}
    plan = {"version": "2.0", "sections": [{"section_id": "s1", "visual_beats": [beat]}, {"section_id": "s2", "visual_beats": [spoken]},
                                           {"section_id": "s3", "visual_beats": [{**beat, "beat_id": "b3"}]}]}
    audio = [{"scene_id": s, "text": "A b.", "timestamps": [{"word": "A", "startMs": 0, "endMs": 300}, {"word": "b.", "startMs": 300, "endMs": 700}]} for s in ("s1", "s3")]
    made = ScenePlanAdapter(project_dir=tmp_path).compile(plan, {"assets": [asset]}, audio, {"s1": 3.0, "s3": 3.0})
    cut = made["cuts"][1]
    assert cut["type"] == "spoken_clip" and (cut["in_seconds"], cut["out_seconds"]) == (3.0, 7.0) and cut["captions"] == [] and cut["clip"]["speaker"] == "Jo Doe"
    assert cut["sourceLabel"] == "U.S. Senate · public domain"
    assert [w["startMs"] for w in made["captions"]] == [0, 300, 7000, 7300] and made["captions"][1]["pageBreakAfter"]
    plan["sections"][1]["visual_beats"].append(beat)
    with pytest.raises(ValueError, match="section of its own"):
        ScenePlanAdapter(project_dir=tmp_path).compile(plan, {"assets": [asset]}, audio, {"s1": 3.0, "s3": 3.0})


def test_the_narrators_caption_is_gone_when_the_person_starts(asset):
    props = sc.insert_clips(_props(), [{"after": 0, "asset": asset}])
    clip = props["cuts"][1]
    parts = plan_parts(props, [], {})
    assert len(parts) == 4
    props["cuts"][1] = {**clip, "type": "text_card"}
    assert plan_parts(props, [], {})[1]["key"] != parts[1]["key"]
    source = (Path(__file__).parents[2] / "remotion-composer/src/Explainer.tsx").read_text(encoding="utf-8")
    assert "stopsMs={cuts.filter" in source


def test_the_manifest_schema_knows_spoken_clips(asset, tmp_path):
    import jsonschema

    schema = json.loads((Path(__file__).parents[2] / "schemas/artifacts/asset_manifest.schema.json").read_text(encoding="utf-8"))
    card = sc.as_quote(asset, tmp_path)
    jsonschema.validate({"version": "2.0", "assets": [asset, card]}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"version": "2.0", "assets": [{k: v for k, v in asset.items() if k != "license"}]}, schema)
