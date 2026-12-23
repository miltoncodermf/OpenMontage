"""WS4: web evidence capture, labels, vetting and photo matching. Pages are served from loopback; nothing goes online."""

from __future__ import annotations

import functools
import http.server
import json
import threading
from datetime import date

import pytest
from PIL import Image

from lib import evidence as ev
from lib import visual_match as vm
from lib.attributions import build_attributions, format_attributions
from lib.research_contract import asset_rights_problems
from tools.capture import web_evidence as we
from tools.video.scene_plan_adapter import ScenePlanAdapter
from tools.video.stock_sources.base import Candidate

QUOTE = "The tropical Pacific's surface warmed by more than one degree in the test year"
# The quoted words sit on a pure green background, so pixels prove where the highlight box landed.
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Fallback title</title>
<meta property="og:site_name" content="Test Weather Desk"><meta property="og:title" content="Warm water &amp; you">
<script type="application/ld+json">{"@type":"NewsArticle","datePublished":"2026-12-01T08:00:00Z","author":[{"name":"A. Writer"}]}</script>
<style>body{margin:0;font:22px/1.5 sans-serif} main{width:760px;margin:40px auto} .q{background:#0f0}
#cookie-consent{position:fixed;inset:auto 0 0 0;height:400px;background:#f0f;z-index:9}</style></head><body>
<main><h1>Warm water</h1><p style="height:1500px">Intro.</p>
<p>Before it. <span class="q">The tropical <a href="#">Pacific\u2019s</a>   surface warmed by <b>more than
one degree</b> in the test year</span>. After it.</p><p style="height:1500px">End.</p></main>
<div id="cookie-consent"><button onclick="window.accepted=1">Accept all</button>
<button onclick="this.parentElement.remove()">Reject all</button></div></body></html>"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    (root / "article.html").write_text(PAGE, encoding="utf-8")
    (root / "login.html").write_text("<title>Sign in</title><input type=password>", encoding="utf-8")
    (root / "bot.html").write_text("<title>Wait</title><p>Verify you are human to continue</p>", encoding="utf-8")
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "Issued 10 December 2026", fontsize=14)
        doc.new_page().insert_text((72, 300), "Rainfall was far above normal in the region.", fontsize=14)
        doc.save(str(root / "report.pdf"))

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture
def tool(monkeypatch):
    pytest.importorskip("playwright.sync_api")
    if not we._chromium_path():
        pytest.skip("no Chromium installed")
    t = we.WebEvidence()
    monkeypatch.setattr(t, "_url_problem", lambda url: None if "//127.0.0.1" in url else "blocked")
    return t


def _capture(tool, url, tmp_path, **kw):
    return tool.execute({"url": url, "output_dir": str(tmp_path / "ev"), "archive_lookup": False, "asset_id": "a1", **kw})


def test_highlight_lands_on_the_quote_and_banner_is_declined(tool, site, tmp_path):
    res = _capture(tool, f"{site}/article.html", tmp_path, quote=QUOTE)
    assert res.success, res.error
    a = res.data["asset"]
    assert (a["outlet"], a["title"], a["author"], a["published_at"]) == ("Test Weather Desk", "Warm water & you", "A. Writer", "2026-12-01")
    assert a["consent_banner"] == "declined" and a["approval"]["status"] == "pending"
    im = Image.open(a["path"]).convert("RGB")
    assert im.size == (a["width"], a["height"])
    green = inside = magenta = 0
    px = im.load()
    for y in range(0, im.height, 4):
        for x in range(0, im.width, 4):
            magenta += px[x, y] == (255, 0, 255)
            if px[x, y] == (0, 255, 0):
                green += 1
                inside += any(b["x"] <= x / im.width <= b["x"] + b["w"] and b["y"] <= y / im.height <= b["y"] + b["h"]
                              for b in a["highlight_boxes"])
    assert magenta == 0 and green > 500 and inside / green > 0.95
    area = sum(b["w"] * b["h"] for b in a["highlight_boxes"]) * im.width * im.height / 16
    assert area < green * 1.6  # the box is not simply the whole page


@pytest.mark.parametrize("page,quote,message", [
    ("article.html", "This sentence is not there", "word for word"),
    ("login.html", "", "login"),
    ("bot.html", "", "bot check"),
    ("missing.html", "", "HTTP 404"),
])
def test_unusable_pages_fail_with_a_reason(tool, site, tmp_path, page, quote, message):
    res = _capture(tool, f"{site}/{page}", tmp_path, quote=quote)
    assert not res.success and message in res.error


def test_pdf_quote_is_found_on_its_page(tool, site, tmp_path):
    res = _capture(tool, f"{site}/report.pdf", tmp_path, quote="Rainfall was far above normal")
    assert res.success, res.error
    a = res.data["asset"]
    # The visible issue date, not the file's own creation date (today).
    assert a["published_at"] == "2026-12-10" and any("date read" in w for w in a["warnings"])
    assert a["pdf_page"] == 2 and a["evidence_kind"] == "document" and len(a["highlight_boxes"]) == 1


@pytest.mark.parametrize("day,kept", [("20261203", False), ("20261219", True)])
def test_a_snapshot_older_than_the_page_is_not_cited(tool, site, tmp_path, monkeypatch, day, kept):
    snap = f"https://web.archive.org/web/{day}000000/https://example.org/report.pdf"
    monkeypatch.setattr(tool, "_archived_url", lambda url: (snap, ""))
    a = _capture(tool, f"{site}/report.pdf", tmp_path, archive_lookup=True).data["asset"]
    assert a["archived_url"] == (snap if kept else "")
    assert kept or any("older than this version" in w for w in a["warnings"])


def test_private_addresses_are_refused(tmp_path):
    for url in ("http://127.0.0.1/x", "http://localhost/x", "file:///etc/passwd"):
        assert not we.WebEvidence().execute({"url": url, "output_dir": str(tmp_path)}).success


def test_capture_never_uses_a_profile_or_window():
    import inspect

    src = inspect.getsource(we)
    assert '"headless": True' in src
    for forbidden in ("launch_persistent_context", "user_data_dir", "storage_state", "add_cookies"):
        assert forbidden not in src


# ------------------------------------------------------------------ records, labels, vetting

@pytest.fixture
def manifest(tmp_path):
    Image.new("RGB", (1600, 900), "#3377aa").save(tmp_path / "a.png")
    return {"assets": [
        {"asset_id": "web1", "asset_type": "web_evidence", "path": "a.png", "width": 1600, "height": 900, "outlet": "Desk",
         "title": "T", "quote": "Warm water rises here.", "published_at": "2026-12-01", "source_url": "https://example.org/a",
         "archived_url": "https://web.archive.org/web/1/https://example.org/a", "highlight_boxes": [{"x": .1, "y": .1, "w": .2, "h": .1}],
         "rights_status": "third_party_cited", "license": "Copyrighted page", "attribution": "Desk, “T”", "retrieved_at": "2026-12-23"},
        {"asset_id": "pic1", "asset_type": "sourced_image", "path": "a.png", "source_url": "https://example.org/p",
         "rights_status": "open", "license": "CC BY 4.0", "attribution": "P. Hoto", "retrieved_at": "2026-12-23"},
        {"asset_id": "voice", "asset_type": "narration", "path": "v.wav"},
    ]}


def test_label_description_and_sources_come_from_one_record(manifest):
    a = manifest["assets"][0]
    assert ev.source_label(a) == "Desk · 1 Dec 2026"
    assert ev.source_label(manifest["assets"][1]) == "P. Hoto · CC BY 4.0"
    entries = build_attributions(manifest)
    assert [e["asset_id"] for e in entries] == ["web1", "pic1"]
    assert "archived: https://web.archive.org" in format_attributions(entries)
    assert [s["on_screen_label"] for s in ev.build_sources(manifest)] == ["Desk · 1 Dec 2026", "P. Hoto · CC BY 4.0"]
    assert asset_rights_problems(manifest) == []
    del a["license"]
    assert "web1" in asset_rights_problems(manifest)[0]


def test_approval_is_required_and_voided_by_a_changed_file(manifest, tmp_path):
    assert len(ev.vetting_problems(manifest, tmp_path)) == 2
    for a in manifest["assets"][:2]:
        ev.set_approval(a, "approved", by="owner", project_dir=tmp_path)
    assert ev.vetting_problems(manifest, tmp_path) == []
    Image.new("RGB", (1600, 900), "red").save(tmp_path / "a.png")
    assert all("changed after" in p for p in ev.vetting_problems(manifest, tmp_path))
    with pytest.raises(ValueError):
        ev.set_approval(manifest["assets"][0], "approved", by=" ", project_dir=tmp_path)


def test_vetting_sheet_numbers_match_assets(manifest, tmp_path):
    assert ev.build_vetting_sheet(manifest, tmp_path / "sheet.jpg", tmp_path) == ["web1", "pic1"]
    assert Image.open(tmp_path / "sheet.jpg").width > 1200


def _plan(visual_type, req, **beat):
    return {"version": "2.0", "sections": [{"section_id": "s1", "script_section_id": "s1", "visual_beats": [
        {"beat_id": "b1", "visual_type": visual_type, "asset_requirements": [req], "duration_hint_seconds": 4, **beat}]}]}


def _compile(plan, manifest, tmp_path):
    return ScenePlanAdapter(project_dir=tmp_path).compile(plan, manifest, [], {"s1": 4.0})["cuts"][0]


def test_adapter_builds_evidence_cuts_and_labels_stock(manifest, tmp_path):
    import jsonschema

    schema = json.loads(open("schemas/artifacts/scene_plan.schema.json", encoding="utf-8").read())
    for kind in sorted(ev.EVIDENCE_VISUAL_TYPES):
        plan = _plan(kind, "web1")
        jsonschema.validate(plan, schema)
        cut = _compile(plan, manifest, tmp_path)
        assert cut["type"] == kind and cut["evidence"]["label"] == "Desk · 1 Dec 2026" and cut["evidence"]["boxes"]
    assert _compile(_plan("sourced_image", "pic1"), manifest, tmp_path)["sourceLabel"] == "P. Hoto · CC BY 4.0"
    with pytest.raises(ValueError, match="names no online asset"):
        _compile(_plan("quote_card", "nope"), manifest, tmp_path)
    with pytest.raises(ValueError, match="not part of the captured quote"):
        _compile(_plan("quote_card", "web1", evidence_spec={"quote": "Invented words"}), manifest, tmp_path)


# ------------------------------------------------------------------ photo choice

TODAY = date(2026, 12, 23)
PRIVACY = {"line": "Your photos stay private on your own computer", "era": "current",
           "must_show": [["laptop", "computer", "phone"], ["padlock", "lock", "password", "fingerprint"]], "avoid": ["museum"]}


def _cand(cid, tags, when="2025-03-01", lic="CC BY-SA 4.0", width=4000):
    return Candidate(source="wikimedia", source_id=cid, source_url="", download_url="", kind="image", width=width, license=lic,
                     source_tags=tags, extra={"title": f"File:{cid}.jpg", "date": when})


def test_unrelated_and_outdated_photos_are_refused():
    got = vm.shortlist([
        _cand("beach", "Family on a beach, private holiday"),
        _cand("old", "Computer with a lock", when="1996-05-01"),
        _cand("small", "Laptop with padlock", width=640),
        _cand("nc", "Laptop with padlock", lic="CC BY-NC 2.0"),
        _cand("museum", "Computer lock in a museum"),
        _cand("clock", "Computer beside a clock"),
        _cand("good", "Laptop with a padlock on the keyboard"),
    ], PRIVACY, today=TODAY)
    assert [p["candidate"].source_id for p in got["picks"]] == ["good"]
    reasons = {r["clip_id"]: " ".join(r["reasons"]) for r in got["refused"]}
    assert "does not mention: laptop, padlock" in reasons["wikimedia_beach"] and "dated 1996" in reasons["wikimedia_old"]
    assert "does not mention: padlock" in reasons["wikimedia_clock"]


def test_no_match_says_so_instead_of_settling():
    got = vm.shortlist([_cand("beach", "Beach")], PRIVACY, today=TODAY)
    assert got["picks"] == [] and "web evidence" in got["advice"]
    with pytest.raises(ValueError, match="at least two things"):
        vm.shortlist([], {"line": "x", "era": "current", "must_show": [["privacy"]]})


def test_agent_has_to_look_at_the_picture():
    ok = {"asset_id": "p", "visual_check": {"shows": "a padlock on a laptop keyboard", "clear_without_narration": True, "looks_current": True}}
    assert vm.look_problems(ok) == []
    assert len(vm.look_problems({"asset_id": "p"})) == 3
    ok["visual_check"]["clear_without_narration"] = False
    assert "without the narration" in vm.look_problems(ok)[0]


def test_a_busy_photo_search_waits_and_never_loosens_the_query(monkeypatch):
    from types import SimpleNamespace

    import requests

    from tools.video.stock_sources import wikimedia
    from tools.video.stock_sources.base import SearchFilters

    asked = []

    def get(url, params, **kw):
        asked.append(params["gsrsearch"])
        return SimpleNamespace(status_code=200, headers={}, raise_for_status=lambda: None,
                               json=lambda: {"error": {"code": "cirrussearch-too-busy-error"}})

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(wikimedia.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="too-busy"):
        wikimedia.WikimediaSource().search("laptop padlock", SearchFilters(kind="image"))
    assert asked == ["filetype:bitmap laptop padlock"] * 3


def test_a_date_that_differs_from_the_metadata_is_flagged():
    from tools.capture.web_evidence import _date_note

    assert _date_note("2026-12-03", "2026-12-03") == ""
    assert _date_note("2026-12-03", "") == ""
    assert "shows 2026-12-03" in _date_note("2026-11-30", "2026-12-03")
    assert "check it" in _date_note("", "2026-12-03")
