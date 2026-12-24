"""WS7: sourced clips are chosen by eye, short, silent, licensed and never repeated."""

import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from lib import footage as ft
from lib import visual_match as vm
from lib.evidence import source_label
from tools.video import footage_scout as fs
from tools.video import stock_sources
from tools.video.stock_sources import Candidate

BRIEF = {"id": "flood", "line": "Rain floods the coast.", "era": "any", "queries": ["flood coast"],
         "must_show": [["flood", "flooding"], ["coast"]]}
POLICY = ft.load_policy()


@pytest.mark.parametrize("text,kind", [
    ("NASA Media Usage Guidelines (public domain with caveats)", "public_domain"),
    ("CC0 1.0", "public_domain"),
    ("http://creativecommons.org/publicdomain/mark/1.0/", "public_domain"),
    ("Public Domain (Prelinger Archives)", "public_domain"),
    ("CC BY-SA 4.0", "attribution"),
    ("https://creativecommons.org/licenses/by/4.0/", "attribution"),
    ("http://creativecommons.org/licenses/by-nc-sa/4.0/", "restricted"),
    ("CC BY-ND 2.0", "restricted"),
    ("Not stated (see the archive.org item page)", "unknown"),
    ("", "unknown"),
])
def test_rights_class(text, kind):
    assert ft.rights_class(text) == kind


def test_policy_modes():
    assert ft.rights_problem("CC BY 4.0", {**POLICY, "mode": "cited"}) == ""
    assert ft.rights_problem("CC BY 4.0", {**POLICY, "mode": "strict"})
    for mode in ("cited", "strict"):
        assert ft.rights_problem("CC0", {**POLICY, "mode": mode}) == ""
        assert ft.rights_problem("CC BY-NC 4.0", {**POLICY, "mode": mode})
        assert ft.rights_problem("", {**POLICY, "mode": mode})


def test_archive_upload_without_a_licence_is_not_called_public_domain():
    from tools.video.stock_sources.archive_org import _license_from_collection

    assert ft.rights_class(_license_from_collection("opensource_movies")) == "unknown"
    assert ft.rights_class(_license_from_collection("prelinger")) == "public_domain"


def test_accents_do_not_hide_a_match():
    c = Candidate("nasa", "1", "", "", "video", source_tags="A look at El Niño over the Pacific", license="CC0")
    brief = {"line": "x", "era": "any", "must_show": [["el nino"], ["pacific"]]}
    assert vm.judge(c, brief)["refused"] == []


def test_steady_shots_split_at_cuts_and_skip_dark_and_blank_parts():
    rng = np.random.default_rng(1)
    a, b = (rng.integers(60, 200, (54, 96), dtype=np.uint8) for _ in range(2))
    dark, blank = np.zeros((54, 96), np.uint8), np.full((54, 96), 200, np.uint8)
    shots = fs.steady_shots(np.stack([a] * 20 + [b] * 25 + [dark] * 20 + [blank] * 20 + [a] * 5), 2.2)
    assert [(s["start"], s["seconds"]) for s in shots] == [(0.0, 3.8), (4.0, 4.8)]


def _source(tmp_path, monkeypatch, **changes):
    film = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=6", "-f", "lavfi", "-i",
                    "sine=d=6", "-shortest", "-pix_fmt", "yuv420p", str(film)], check=True)
    cand = Candidate(**{**dict(source="fake", source_id="1", source_url="https://example.org/1", download_url="https://example.org/f.mp4",
                               kind="video", license="CC BY 4.0", creator="P. Hoto", source_tags="Flooding on the coast",
                               extra={"title": "Flooding on the coast", "date": "2024-05-01"}), **changes})
    src = SimpleNamespace(name="fake", is_available=lambda: True, search=lambda q, f: [cand])
    monkeypatch.setattr(stock_sources, "get_source", lambda name: src)

    def download(self, c, raw_dir, max_bytes, preview=False):
        return film

    monkeypatch.setattr(fs.FootageScout, "_download", download)


def test_look_then_cut_gives_a_short_silent_labelled_clip(tmp_path, monkeypatch):
    _source(tmp_path, monkeypatch)
    out = tmp_path / "clips"
    look = fs.FootageScout().execute({"briefs": [BRIEF], "output_dir": str(out), "sources": ["fake"]})
    assert look.success, look.error
    entry = look.data["briefs"][0]
    assert entry["shots"] and (out / "look_flood.jpg").is_file()
    cut = fs.FootageScout().execute({"action": "cut", "output_dir": str(out), "picks": [{"shot": entry["shots"][0], "asset_id": "c1"}]})
    assert cut.success, cut.error
    clip = cut.data["assets"][0]
    assert not clip["has_audio"] and not fs.probe(clip["path"])["has_audio"]
    assert 2 <= clip["duration_seconds"] <= 4.3 and clip["width"] == 1920
    assert source_label(clip) == "P. Hoto / Fake, 2024 · CC BY 4.0"
    assert ft.source_key(clip) == "fake_1@0"
    from lib.research_contract import asset_rights_problems

    assert asset_rights_problems({"assets": [clip]}) == []


@pytest.mark.parametrize("changes,why", [
    ({"license": "CC BY-NC 4.0"}, "restricted"),
    ({"source_tags": "A cat", "extra": {}}, "does not mention"),
])
def test_look_refuses(tmp_path, monkeypatch, changes, why):
    _source(tmp_path, monkeypatch, **changes)
    r = fs.FootageScout().execute({"briefs": [BRIEF], "output_dir": str(tmp_path / "o"), "sources": ["fake"]})
    assert not r.success and why in str(r.data["briefs"][0]["refused"])


def test_cut_needs_a_shot_from_a_sheet(tmp_path):
    r = fs.FootageScout().execute({"action": "cut", "output_dir": str(tmp_path), "picks": [{"shot": "flood-9"}]})
    assert not r.success and "flood-9" in r.error


def _clip(aid, key, **extra):
    return {"asset_id": aid, "asset_type": "sourced_clip", "path": f"/x/{aid}.mp4", "source_key": key, "license": "CC0",
            "duration_seconds": 4.2, "has_audio": False, **extra}


def _cut(cid, name, start, end):
    return {"id": cid, "type": "video", "source": f"/x/{name}.mp4", "in_seconds": start, "out_seconds": end}


def test_footage_problems_and_ledger(tmp_path):
    good = {"assets": [_clip("a", "nasa_1"), _clip("b", "nasa_2")]}
    cuts = [_cut("s1", "a", 0, 4), _cut("s2", "b", 4, 7), {"id": "s3", "type": "diagram", "in_seconds": 7, "out_seconds": 28}]
    assert ft.footage_problems(cuts, good) == []
    assert ft.real_world_share(cuts, good) == 0.25

    bad = {"assets": [_clip("a", "nasa_1", has_audio=True), _clip("b", "nasa_1", duration_seconds=2.5, license="CC BY-NC")]}
    text = " ".join(ft.footage_problems([_cut("s1", "a", 0, 6), _cut("s2", "b", 6, 9)], bad))
    for part in ("runs 6.0 s", "sound", "same footage as s1", "restricted", "freeze"):
        assert part in text

    ledger = tmp_path / "l.json"
    ft.record_use(ledger, "v1", cuts, good)
    ft.record_use(ledger, "v1", cuts, good)
    assert len(ft.load_ledger(ledger)) == 1
    assert ft.footage_problems(cuts, good, ledger=ft.load_ledger(ledger), video_id="v1") == []
    assert len(ft.footage_problems(cuts, good, ledger=ft.load_ledger(ledger), video_id="v2")) == 2
    for i in range(5):
        ft.record_use(ledger, f"n{i}", [], good)
    assert ft.footage_problems(cuts, good, ledger=ft.load_ledger(ledger), video_id="v2") == []


def test_two_shots_of_one_film_download_it_once(tmp_path, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor

    import requests

    calls = []

    class Response:
        ok, status_code, headers = True, 200, {"Content-Length": "4"}

        def __enter__(self):
            calls.append(1)
            return self

        def __exit__(self, *a):
            return False

        def iter_content(self, chunk_size):
            time.sleep(0.1)
            yield b"film"

    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    cand = Candidate("fake", "once", "", "https://example.org/f.mp4", "video")
    with ThreadPoolExecutor(2) as pool:
        paths = list(pool.map(lambda _: fs.FootageScout()._download(cand, tmp_path, 100), range(2)))
    assert len(calls) == 1 and paths[0] == paths[1] and paths[0].read_bytes() == b"film"


def test_a_photo_brief_gives_an_upright_labelled_picture(tmp_path, monkeypatch):
    from PIL import Image

    photo = tmp_path / "p.jpg"
    exif = Image.Exif()
    exif[274] = 6  # taken with the camera turned
    Image.new("RGB", (1200, 1800), "#3366aa").save(photo, exif=exif)
    _source(tmp_path, monkeypatch, kind="image", thumbnail_url="https://example.org/t.jpg")
    monkeypatch.setattr(fs.FootageScout, "_download", lambda self, c, raw_dir, max_bytes, preview=False: photo)
    monkeypatch.setattr(fs.FootageScout, "_photo_preview", lambda self, c: Image.new("RGB", (400, 270), "#3366aa"))
    out = tmp_path / "o"
    look = fs.FootageScout().execute({"briefs": [{**BRIEF, "kind": "photo"}], "output_dir": str(out), "sources": ["fake"]})
    assert look.success, look.data
    cut = fs.FootageScout().execute({"action": "cut", "output_dir": str(out), "picks": [{"shot": look.data["briefs"][0]["shots"][0]}]})
    assert cut.success, cut.error
    pic = cut.data["assets"][0]
    assert (pic["asset_type"], pic["width"], pic["height"], pic["source_key"]) == ("sourced_image", 1800, 1200, "fake_1")
    assert source_label(pic) == "P. Hoto / Fake, 2024 · CC BY 4.0"
    from lib.research_contract import asset_rights_problems

    assert asset_rights_problems({"assets": [pic]}) == []


def test_archive_search_for_open_licences():
    from tools.video.stock_sources.archive_org import _open_license_queries, _widest_video_file

    tries = [q for _, q in _open_license_queries("flooded village road")]
    assert len(tries) == 2 and all("licenseurl:" in q and " OR village" not in q for q in tries)
    files = [{"name": "a.mp4", "width": "640", "size": "900"}, {"name": "a_hd.mp4", "width": "1920", "size": "5000"},
             {"name": "master.mov", "width": "3840", "size": str(10**10)}, {"name": "a.jpg", "width": "4000", "size": "10"}]
    assert _widest_video_file(files)["name"] == "a_hd.mp4"
