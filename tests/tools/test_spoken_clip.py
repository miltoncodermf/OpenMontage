"""A sentence is found in a recording and cut out whole, with its sound, its words and what was said around it.

The recordings here are tones, one pitch for each word, so a few lines can stand in for the speech model.
"""

import subprocess

import numpy as np
import pytest

from lib import spoken_clips as sc
from lib.sound_design import SR, _level, _read, _write
from tools.video import spoken_clip as tool
from tools.video.spoken_clip import SpokenClip, probe, quiet_points, stream_parts

SPEECH = "We looked at many apps today. Ninety-nine percent of them try to keep kids longer. That makes stopping hard. Thank you all.".split()
QUOTE = "Ninety-nine percent of them try to keep kids longer."
RECORD = {"speaker": "Jo Doe", "speaker_role": "Professor", "event": "U.S. Senate hearing", "said_on": "2026-01-15", "recording_kind": "hearing",
          "source_url": "https://www.commerce.senate.gov/hearing", "official_copy": "the committee's own file", "attribution": "U.S. Senate", "license": "public domain",
          "corroborated_by": ["https://www.govinfo.gov/transcript"], "in_context": "The whole answer is about design.", "later": "nothing found, 26 Dec 2026",
          "supports_line": "Doctors looked inside the apps.", "shows_children": False, "file_url": "https://www.commerce.senate.gov/file.mp4"}


def _pitch(i):
    return 400 + 60 * i


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    """(sound file, video file, start and end of every word); a second between sentences, 0.12 s between words."""
    folder, at, spans, sound = tmp_path_factory.mktemp("recording"), 2.0, [], np.random.default_rng(1).normal(0, 0.0005, SR * 22).astype("float32")
    for i, word in enumerate(SPEECH):
        spans.append((at, at + 0.4))
        t = np.arange(int(0.4 * SR)) / SR
        sound[int(at * SR): int(at * SR) + len(t)] += (np.sin(2 * np.pi * _pitch(i) * t) * 0.3 * np.minimum(1, np.minimum(t, 0.4 - t) * 50)).astype("float32")
        at += 0.4 + (1.0 if word.endswith(".") else 0.12)
    _write(folder / "talk.wav", sound[:, None])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=22", "-i", str(folder / "talk.wav"), "-c:a", "aac", "-b:a", "192k",
                    "-pix_fmt", "yuv420p", "-shortest", str(folder / "talk.mp4")], check=True)
    return folder / "talk.wav", folder / "talk.mp4", spans


@pytest.fixture(autouse=True)
def hearing(monkeypatch):
    """Tells the words by their pitch."""
    calls = []

    def hear(self, path, model, work, language):
        sound = _read(path, 1)
        loud = np.convolve(_level(sound) > -30, np.ones(3), "same") > 1
        edges = np.flatnonzero(np.diff(np.r_[0, loud.astype(int), 0]))
        words = []
        for a, b in zip(edges[::2], edges[1::2]):
            if b - a < 8:
                continue
            part = sound[a * SR // 100: b * SR // 100, 0]
            pitch = np.abs(np.fft.rfft(part * np.hanning(len(part)), SR)).argmax()
            words.append({"word": SPEECH[min(len(SPEECH) - 1, round((pitch - 400) / 60))], "start": a / 100, "end": b / 100})
        calls.append((path.name, model))
        return words

    monkeypatch.setattr(SpokenClip, "_hear", hear)
    return calls


def _run(tmp_path, **inputs):
    return SpokenClip().execute({"output_dir": str(tmp_path / "clips"), "quote": QUOTE, **inputs})


def test_a_sentence_is_found_by_listening(recording, tmp_path, hearing):
    wav, _, spans = recording
    result = _run(tmp_path, recording=str(wav))
    best = result.data["matches"][0]
    assert result.success and best["text"] == QUOTE and best["start"] == pytest.approx(spans[6][0], abs=0.05)
    assert best["before"].endswith("many apps today.") and best["after"].startswith("That makes stopping hard.")
    assert hearing == [(hearing[0][0], "tiny")] and _run(tmp_path, recording=str(wav)).success and len(hearing) == 1  # heard once, kept
    missing = _run(tmp_path, recording=str(wav), quote="Nobody ever said such a thing here.")
    assert not missing.success and "not in this recording" in missing.error


def test_the_cut_holds_the_whole_sentence_and_nothing_else(recording, tmp_path):
    _, mp4, spans = recording
    result = _run(tmp_path, action="cut", recording=str(mp4), asset_id="doctor", record=RECORD)
    assert result.success, result.error
    asset, wanted = result.data["asset"], QUOTE.split()
    assert result.data["problems"] == [] and asset["warnings"] == []
    made = probe(asset["path"])
    assert made["has_audio"] and (made["width"], made["height"]) == (640, 360) and made["duration"] == pytest.approx(asset["duration_seconds"], abs=0.01)
    a, b = asset["cut_from"]
    assert spans[5][1] < a <= spans[6][0] + 0.02 and spans[14][1] - 0.02 <= b < spans[15][0]
    assert [w["word"] for w in asset["words"]] == wanted and asset["heard"] == QUOTE
    assert asset["words"][0]["startMs"] == pytest.approx((spans[6][0] - a) * 1000, abs=60) and asset["words"][-1]["endMs"] <= asset["duration_seconds"] * 1000
    assert asset["before"].endswith("apps today.") and asset["after"] == "That makes stopping hard. Thank you all." and asset["context_source"] == "speech recognition"
    assert asset["title"] == "Jo Doe, U.S. Senate hearing, 15 Jan 2026" and asset["rights_status"] == "public_domain" and "levels" not in asset
    scene = sc.clip_cut(asset, "c1", 10.0)
    assert scene["in_seconds"] == 10 and [w["word"] for w in scene["clip"]["words"]] == wanted and scene["clip"]["words"][-1]["pageBreakAfter"] and scene["sourceLabel"] == "U.S. Senate · public domain"

    official = _run(tmp_path, action="cut", recording=str(mp4), asset_id="again", start=spans[6][0], record={**RECORD, "before": "Many apps, Senator.", "after": "That is hard."}).data["asset"]
    assert (official["before"], official["after"], official["context_source"]) == ("Many apps, Senator.", "That is hard.", "transcript")


def test_the_end_can_be_given(recording, tmp_path):
    _, mp4, spans = recording
    asset = _run(tmp_path, action="cut", recording=str(mp4), asset_id="longer", record=RECORD, end=spans[14][1] + 0.4).data["asset"]
    assert spans[14][1] + 0.35 <= asset["cut_from"][1] < spans[15][0] and asset["heard"] == QUOTE


def test_a_sound_only_recording_with_a_cover_picture(recording, tmp_path):
    wav, mp4, _ = recording
    podcast = tmp_path / "podcast.m4a"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=red:s=300x300", "-frames:v", "1", str(tmp_path / "cover.jpg")], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-i", str(tmp_path / "cover.jpg"), "-map", "0:a", "-map", "1:v", "-c:v", "copy",
                    "-disposition:v", "attached_pic", "-c:a", "aac", str(podcast)], check=True)
    assert "width" not in probe(podcast) and probe(mp4)["width"] == 640
    asset = _run(tmp_path, action="cut", recording=str(podcast), asset_id="voice", record={**RECORD, "recording_kind": "podcast", "license": sc.FAIR_USE}).data["asset"]
    assert asset["path"].endswith("voice.m4a") and asset["rights_status"] == "fair_use" and "width" not in asset
    assert len(asset["levels"]) == pytest.approx(asset["duration_seconds"] * tool.LEVELS_PER_SECOND, abs=2) and max(asset["levels"]) == 1 and min(asset["levels"]) < 0.1


def test_a_word_can_be_covered_and_borders_cropped(recording, tmp_path):
    _, mp4, _ = recording
    result = _run(tmp_path, action="cut", recording=str(mp4), asset_id="covered", record=RECORD, bleep=["percent"], crop=[0, 0.25, 1, 0.5], quote=QUOTE.replace("percent", "p*****t"))
    asset = result.data["asset"]
    assert (asset["width"], asset["height"]) == (640, 180) and asset["words"][1]["word"] == "p*****t" and result.data["problems"] == []
    word = asset["words"][1]
    part = _read(asset["path"], 1)[int((word["startMs"] + 60) * SR / 1000): int((word["endMs"] - 60) * SR / 1000), 0]
    assert np.abs(np.fft.rfft(part * np.hanning(len(part)), SR)).argmax() == pytest.approx(1000, abs=5)  # the tone, not the word


def test_the_cut_falls_in_the_quiet():
    t = np.arange(SR * 4) / SR
    sound = (np.sin(2 * np.pi * 300 * t) * (0.02 + 0.3 * (((t > 1) & (t < 1.5)) | ((t > 2) & (t < 3)) | (t > 3.3))))[:, None].astype("float32")
    sound[int(1.7 * SR): int(1.75 * SR)] = sound[int(3.12 * SR): int(3.17 * SR)] = 0
    a, b = quiet_points(sound, 1.5, 2.0, 3.0, 3.3)
    assert a == pytest.approx(1.725, abs=0.03) and b == pytest.approx(3.145, abs=0.03)
    assert quiet_points(sound, 0, 0.0, 3.9, 4.0)[1] <= 4.0


def test_only_the_needed_part_of_a_stream_is_fetched(monkeypatch, tmp_path):
    main = "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nlow/i.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\nhigh/i.m3u8\n"
    part = "#EXTM3U\n#EXT-X-MAP:URI=\"init.mp4\"\n" + "".join(f"#EXTINF:6.0,\np{i}.ts\n" for i in range(100)) + "#EXT-X-ENDLIST\n"
    assert stream_parts(part, "https://senate.example/high/i.m3u8", 100, 110) == ([f"https://senate.example/high/{n}" for n in ("init.mp4", "p16.ts", "p17.ts", "p18.ts")], 96.0)
    with pytest.raises(ValueError, match="nothing at 900 s"):
        stream_parts(part, "https://senate.example/i.m3u8", 900, 910)
    with pytest.raises(ValueError, match="encrypted"):
        stream_parts("#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI=\"k\"\n#EXTINF:6,\na.ts\n", "https://senate.example/i.m3u8", 0, 5)
    fetched = []
    monkeypatch.setattr(SpokenClip, "_text", staticmethod(lambda url: main if url.endswith("master.m3u8") else part))
    monkeypatch.setattr(SpokenClip, "_download", staticmethod(lambda urls, dest, limit: (fetched.extend(urls), dest.write_bytes(b"x"))))
    path, first = SpokenClip()._open("https://senate.example/master.m3u8", (100, 110), tmp_path)
    assert first == 96 and path.is_file() and fetched[1] == "https://senate.example/high/p16.ts"
    with pytest.raises(ValueError, match="start"):
        SpokenClip()._open("https://senate.example/master.m3u8", None, tmp_path)


@pytest.mark.parametrize("url", ["https://www.youtube.com/watch?v=1", "https://rr1.googlevideo.com/a.mp4", "https://vm.tiktok.com/x"])
def test_platforms_that_bar_downloads_are_refused(tmp_path, monkeypatch, url):
    monkeypatch.setattr(SpokenClip, "_download", staticmethod(lambda *a: pytest.fail("went online")))
    result = _run(tmp_path, action="cut", recording=url, asset_id="x", start=5)
    assert not result.success and "bars downloads" in result.error


def test_failures_are_told_plainly(recording, tmp_path, monkeypatch):
    wav, mp4, _ = recording
    assert "no such file" in _run(tmp_path, recording=str(tmp_path / "gone.mp4")).error
    assert "missing" in _run(tmp_path, action="cut", recording=str(wav)).error  # no asset_id
    assert "not near" in _run(tmp_path, action="cut", recording=str(mp4), asset_id="x", start=5, quote="Nobody ever said such a thing here.").error

    class Page:
        ok = True
        __enter__, __exit__ = lambda self: self, lambda self, *a: None
        iter_content = lambda self, chunk_size: iter([b"x" * 600_000] * 3)

    import requests

    monkeypatch.setattr(requests, "get", lambda *a, **k: Page())
    with pytest.raises(ValueError, match="too large"):
        SpokenClip._download(["https://senate.example/a.mp4"], tmp_path / "a.mp4", 1_000_000)
    assert not list(tmp_path.glob("a.mp4*"))
    Page.ok, Page.status_code = False, 403
    with pytest.raises(ValueError, match="senate.example: HTTP 403"):
        SpokenClip._download(["https://senate.example/a.mp4"], tmp_path / "a.mp4", 1_000_000)


def test_a_speech_model_that_cannot_load_is_an_error_not_a_crash(recording, tmp_path, monkeypatch):
    from tools.analysis.transcriber import Transcriber

    monkeypatch.undo()
    monkeypatch.setattr(Transcriber, "execute", lambda self, inputs: (_ for _ in ()).throw(OSError("no connection")))
    result = _run(tmp_path, recording=str(recording[0]))
    assert not result.success and "speech model 'tiny' did not start: OSError: no connection" in result.error
