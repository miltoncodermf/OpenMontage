"""Capture a public web page or PDF as evidence: a crop around the quoted sentence, highlight boxes and a source record.

Runs headless Chromium in a fresh, empty browser context: no window, no cookies from anyone's profile, no logins.
It does not work around bot checks, paywalls or sign-in pages; those return an error so a different source is used.
"""

from __future__ import annotations

import os
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

from lib.evidence import outlet_from_url, plain, sha256_of
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

VIEW_W, VIEW_H, SCALE = 1280, 720, 2
MAX_PDF_BYTES = 40 * 1024 * 1024
BLOCK_MARKERS = ("verify you are human", "checking your browser", "enable javascript and cookies to continue",
                 "access denied", "unusual traffic from your")

# Prefers a "reject" button, then hides whatever fixed consent layer is left. Never presses "accept".
_DISMISS_JS = r"""
() => {
  const no = /^(reject|decline|refuse|deny)( all| cookies| all cookies| optional cookies| non-essential( cookies)?)?$|^(only |use )?(necessary|essential)( cookies)?( only)?$|^continue without accepting$/i;
  let how = null;
  for (const b of document.querySelectorAll('button, [role=button], input[type=button], a')) {
    const t = (b.innerText || b.value || '').trim();
    if (t.length < 40 && no.test(t) && b.getClientRects().length) { b.click(); how = 'declined'; break; }
  }
  const hint = /cookie|consent|gdpr|onetrust|privacy-banner|newsletter-(modal|popup)/i;
  for (const el of document.querySelectorAll('body *')) {
    const s = getComputedStyle(el);
    if ((s.position === 'fixed' || s.position === 'sticky') && hint.test(`${el.id} ${el.className} ${el.getAttribute('aria-label') || ''}`)
        && !el.querySelector('article, main')) {
      el.style.setProperty('display', 'none', 'important'); how = how || 'hidden';
    }
  }
  if (how) for (const el of [document.documentElement, document.body]) el.style.setProperty('overflow', 'auto', 'important');
  return how;
}
"""

_META_JS = r"""
() => {
  const m = (...names) => { for (const n of names) { const e = document.querySelector(`meta[property="${n}"],meta[name="${n}"],meta[itemprop="${n}"]`); if (e && e.content) return e.content; } return ''; };
  let ld = {};
  const walk = (o) => { if (!o || typeof o !== 'object') return; if (Array.isArray(o)) return o.forEach(walk);
    if (o['@graph']) walk(o['@graph']);
    if (o.headline || o.datePublished) ld = { ...o, ...ld }; };
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) { try { walk(JSON.parse(s.textContent)); } catch (e) {} }
  const name = (v) => Array.isArray(v) ? v.map(name).filter(Boolean).join(', ') : (v && typeof v === 'object' ? v.name || '' : v || '');
  const time = document.querySelector('article time[datetime], main time[datetime], time[datetime]');
  const h1 = document.querySelector('h1');
  return {
    title: m('og:title') || name(ld.headline) || (h1 && h1.innerText) || document.title,
    outlet: m('og:site_name') || name(ld.publisher),
    author: name(ld.author) || m('author', 'article:author', 'parsely-author'),
    published_at: m('article:published_time', 'datePublished', 'date', 'DC.date.issued', 'pubdate') || name(ld.datePublished) || (time && time.getAttribute('datetime')) || '',
    modified_at: m('article:modified_time', 'dateModified') || name(ld.dateModified),
    description: m('og:description', 'description'),
    text: (document.body.innerText || '').slice(0, 200000),
    password: [...document.querySelectorAll('input[type=password]')].some((e) => e.getClientRects().length > 0),
  };
}
"""

# Finds the quote across element boundaries, ignoring whitespace, case and curly quotes, and returns its line boxes.
_FIND_JS = r"""
(quote) => {
  const fold = (c) => ({ '\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2013': '-', '\u2014': '-', '\u00a0': ' ' }[c] || c).toLowerCase();
  const chars = [], at = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let space = true, block = null;
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const p = n.parentElement;
    if (!p || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA)$/.test(p.tagName) || !p.getClientRects().length) continue;
    const b = p.closest('p,li,div,td,h1,h2,h3,h4,h5,h6,blockquote,section,article,figcaption');
    if (block && b !== block && !space) { chars.push(' '); at.push(null); space = true; }
    block = b;
    for (let i = 0; i < n.data.length; i++) {
      const c = fold(n.data[i]);
      if (/\s/.test(c) || c === '\u00ad') { if (c !== '\u00ad' && !space) { chars.push(' '); at.push([n, i]); space = true; } }
      else { chars.push(c[0]); at.push([n, i]); space = false; }
    }
  }
  const q = [...quote].map(fold).join('').replace(/\s+/g, ' ').trim();
  const s = chars.join('').indexOf(q);
  if (!q || s < 0) return [];
  const hits = at.slice(s, s + q.length).filter(Boolean);
  const r = document.createRange();
  const rects = [];
  let k = 0;
  while (k < hits.length) {                       // one range per text node
    let e = k; while (e + 1 < hits.length && hits[e + 1][0] === hits[k][0]) e++;
    r.setStart(hits[k][0], hits[k][1]); r.setEnd(hits[e][0], hits[e][1] + 1);
    for (const c of r.getClientRects()) if (c.width > 1 && c.height > 1) rects.push({ x: c.left + scrollX, y: c.top + scrollY, w: c.width, h: c.height });
    k = e + 1;
  }
  return rects;
}
"""


def merge_lines(rects: list[dict[str, float]]) -> list[dict[str, float]]:
    """Join the boxes of one text line (links and bold words split a line into several)."""
    lines: list[dict[str, float]] = []
    for r in sorted(rects, key=lambda r: (r["y"], r["x"])):
        last = lines[-1] if lines else None
        if last and min(last["y"] + last["h"], r["y"] + r["h"]) - max(last["y"], r["y"]) > 0.5 * min(last["h"], r["h"]):
            x2, y2 = max(last["x"] + last["w"], r["x"] + r["w"]), max(last["y"] + last["h"], r["y"] + r["h"])
            last["x"], last["y"] = min(last["x"], r["x"]), min(last["y"], r["y"])
            last["w"], last["h"] = x2 - last["x"], y2 - last["y"]
        else:
            lines.append(dict(r))
    return lines


def _normalise(boxes: list[dict[str, float]], left: float, top: float, w: float, h: float) -> list[dict[str, float]]:
    out = []
    for b in boxes:
        x1, y1 = max(0.0, (b["x"] - left) / w), max(0.0, (b["y"] - top) / h)
        x2, y2 = min(1.0, (b["x"] + b["w"] - left) / w), min(1.0, (b["y"] + b["h"] - top) / h)
        if x2 > x1 and y2 > y1:
            out.append({"x": round(x1, 5), "y": round(y1, 5), "w": round(x2 - x1, 5), "h": round(y2 - y1, 5)})
    return out


def _iso_date(raw: str) -> str:
    raw = plain(raw)
    m = re.match(r"(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y/%m/%d", "%Y%m%d"):
        try:
            return time.strftime("%Y-%m-%d", time.strptime(raw, fmt))
        except ValueError:
            continue
    return ""


def _visible_date(text: str) -> str:
    """The first full date near the top of the page, for sites whose metadata has none."""
    months = "January|February|March|April|May|June|July|August|September|October|November|December"
    m = re.search(rf"\b(\d{{1,2}} (?:{months}) \d{{4}}|(?:{months}) \d{{1,2}}, \d{{4}})\b", text[:1500])
    return _iso_date(m.group(1)) if m else ""


def _date_note(hidden: str, visible: str) -> str:
    """Metadata may hold the day a draft was made, while readers see the release date."""
    if not hidden:
        return "date read from the page text; check it"
    return f"the page shows {visible} but its metadata says {hidden}; check which is right" if visible and visible != hidden else ""


class CaptureError(RuntimeError):
    pass


class WebEvidence(BaseTool):
    name = "web_evidence"
    version = "1.0.0"
    tier = ToolTier.SOURCE
    capability = "visuals"
    provider = "web_evidence"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.LOCAL
    dependencies = ["python:playwright"]
    install_instructions = (
        "pip install playwright pymupdf && playwright install chromium. "
        "To use an installed Chromium instead, set OPENMONTAGE_CHROMIUM to its path."
    )
    agent_skills = ["playwright-recording"]
    capabilities = ["web_page_capture", "quote_highlight", "pdf_page_capture", "source_recording"]
    best_for = ["showing the exact sentence of a public article, report or PDF that backs a narration line"]
    not_good_for = ["pages behind a login or paywall", "video clips"]

    input_schema = {
        "type": "object",
        "required": ["url", "output_dir"],
        "properties": {
            "url": {"type": "string", "description": "Public http(s) page or PDF."},
            "output_dir": {"type": "string", "description": "Destination under projects/<id>/assets/evidence/."},
            "quote": {"type": "string", "description": "Exact sentence on the page to crop to and highlight. Capture fails if it is not there."},
            "asset_id": {"type": "string"},
            "supports_line": {"type": "string", "description": "The narration line this proves; shown on the vetting sheet."},
            "outlet": {"type": "string", "description": "Overrides the site name found on the page."},
            "published_at": {"type": "string", "description": "YYYY-MM-DD, only when the page shows a date its metadata lacks."},
            "archive_lookup": {"type": "boolean", "default": True},
            "timeout_seconds": {"type": "number", "default": 45},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=800, vram_mb=0, disk_mb=30, network_required=True)
    retry_policy = RetryPolicy(max_retries=0)
    side_effects = ["loads one public page", "asks archive.org for an existing snapshot", "writes PNGs to output_dir"]

    def get_status(self) -> ToolStatus:
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            return ToolStatus.UNAVAILABLE
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    # Overridden in tests, which serve pages from loopback.
    def _url_problem(self, url: str) -> str | None:
        from tools.ingestion.universal_ingestor import _validate_public_url

        problem = _validate_public_url(url)
        # Behind an HTTPS proxy the machine itself often has no DNS; the proxy resolves and filters named hosts.
        if problem and problem.startswith("DNS resolution failed") and _proxy():
            return None
        return problem

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        url, quote = str(inputs["url"]), plain(inputs.get("quote") or "")
        problem = self._url_problem(url)
        if problem:
            return ToolResult(success=False, error=problem)
        out_dir = Path(inputs["output_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        aid = re.sub(r"[^A-Za-z0-9_-]+", "_", str(inputs.get("asset_id") or f"evidence_{int(started * 1000)}"))
        timeout = float(inputs.get("timeout_seconds") or 45)
        try:
            is_pdf = urllib.parse.urlparse(url).path.lower().endswith(".pdf")
            shot = (self._capture_pdf if is_pdf else self._capture_page)(url, quote, out_dir, aid, timeout)
        except CaptureError as exc:
            return ToolResult(success=False, error=str(exc))
        except Exception as exc:  # noqa: BLE001 - surfaced verbatim
            return ToolResult(success=False, error=f"capture failed: {type(exc).__name__}: {str(exc).splitlines()[0][:300]}")

        outlet = plain(inputs.get("outlet") or shot.pop("outlet")) or outlet_from_url(shot["source_url"])
        published = _iso_date(str(inputs.get("published_at") or "")) or shot.pop("published_at", "")
        shot.pop("published_at", None)
        host = outlet_from_url(shot["source_url"])
        us_gov = host.endswith((".gov", ".mil"))
        note = shot.pop("date_note", "")
        warnings = ["no publication date found on the page"] if not published else ([note] if note and not inputs.get("published_at") else [])
        archived, archive_note = self._archived_url(shot["source_url"]) if inputs.get("archive_lookup", True) else ("", "lookup skipped")
        stamp = re.search(r"/web/(\d{4})(\d{2})(\d{2})", archived)
        if stamp and published and "-".join(stamp.groups()) < published:
            # Pages that are rewritten in place: an older snapshot holds a different text.
            archived, archive_note = "", "the newest snapshot is older than this version"
        if not archived:
            warnings.append(f"no archived copy recorded ({archive_note})")
        record = {
            "asset_id": aid, "id": aid, "asset_type": "web_evidence", "type": "image",
            "provider_id": self.name, "runtime": "local", "source_type": "captured",
            **shot,
            "outlet": outlet, "published_at": published, "archived_url": archived, "quote": quote,
            "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "rights_status": "us_government_page" if us_gov else "third_party_cited",
            "license": "US government web page (check for third-party images)" if us_gov else "Copyrighted page, short excerpt shown with source",
            "attribution": f"{outlet}, “{shot['title']}”" if shot["title"] else outlet,
            "supports_line": plain(inputs.get("supports_line") or ""),
            "warnings": warnings,
            "sha256": sha256_of(shot["path"]),
            "approval": {"status": "pending"},
            "status": "validated", "cost_estimate_usd": 0.0, "actual_cost_usd": 0.0,
        }
        return ToolResult(success=True, data={"asset": record, "asset_id": aid, "path": record["path"]},
                          artifacts=[record["path"]], duration_seconds=round(time.time() - started, 2), cost_usd=0.0)

    # ------------------------------------------------------------------ pages

    def _capture_page(self, url: str, quote: str, out_dir: Path, aid: str, timeout: float) -> dict[str, Any]:
        from playwright.sync_api import TimeoutError as PwTimeout
        from playwright.sync_api import sync_playwright

        launch: dict[str, Any] = {"headless": True}
        if _chromium_path():
            launch["executable_path"] = _chromium_path()
        if _proxy():
            launch["proxy"] = {"server": _proxy(), "bypass": "127.0.0.1,localhost"}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**launch)
            try:
                ctx = browser.new_context(viewport={"width": VIEW_W, "height": VIEW_H}, device_scale_factor=SCALE,
                                          accept_downloads=False, locale="en-US", reduced_motion="reduce",
                                          service_workers="block")
                checked: dict[str, bool] = {}

                def guard(route) -> None:
                    target = route.request.url
                    if target.startswith(("data:", "blob:")):
                        return route.continue_()
                    origin = "/".join(target.split("/", 3)[:3])
                    if origin not in checked:
                        checked[origin] = self._url_problem(target) is None
                    return route.continue_() if checked[origin] else route.abort()

                ctx.route("**/*", guard)
                page = ctx.new_page()
                page.on("dialog", lambda d: d.dismiss())
                resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
                if resp is None or resp.status >= 400:
                    raise CaptureError(f"page answered HTTP {resp.status if resp else 'nothing'}")
                try:
                    page.wait_for_load_state("networkidle", timeout=8000)
                except PwTimeout:
                    pass  # pages with analytics never go idle
                consent = page.evaluate(_DISMISS_JS)
                page.wait_for_timeout(400)
                meta = page.evaluate(_META_JS)
                text = plain(meta.pop("text"))
                if len(text) < 1500 and any(m in text.lower() for m in BLOCK_MARKERS):
                    raise CaptureError("the site shows a bot check or refuses automated visits; use another source")
                if meta.pop("password") and len(text) < 1500:
                    raise CaptureError("the page asks for a login; only public pages are captured")

                page_png = out_dir / f"{aid}_page.png"
                page.evaluate("() => scrollTo(0, 0)")
                page.screenshot(path=str(page_png))
                doc_h = page.evaluate("() => document.documentElement.scrollHeight")
                boxes: list[dict[str, float]] = []
                top = 0.0
                if quote:
                    boxes = merge_lines(page.evaluate(_FIND_JS, quote))
                    if not boxes:
                        raise CaptureError("the quote is not on the page word for word; copy it exactly or drop it")
                    y1, y2 = min(b["y"] for b in boxes), max(b["y"] + b["h"] for b in boxes)
                    if y2 - y1 > VIEW_H * 0.8:
                        raise CaptureError("the quote is too long for one frame; use one or two sentences")
                    top = max(0.0, min((y1 + y2) / 2 - VIEW_H / 2, max(0, doc_h - VIEW_H)))
                    page.evaluate("(y) => scrollTo(0, y)", top)
                    page.wait_for_timeout(500)  # lazy images
                    # Late-loading content moves text: measure again at the final scroll position.
                    boxes = merge_lines(page.evaluate(_FIND_JS, quote))
                    top = float(page.evaluate("() => scrollY"))
                crop_png = out_dir / f"{aid}.png"
                page.screenshot(path=str(crop_png))
                norm = _normalise(boxes, 0, top, VIEW_W, VIEW_H)
                if quote and not norm:
                    raise CaptureError("the page moved the quote out of view while it was captured; try again")
                return {
                    "path": str(crop_png), "page_image_path": str(page_png),
                    "width": VIEW_W * SCALE, "height": VIEW_H * SCALE,
                    "title": plain(meta["title"]), "outlet": plain(meta["outlet"]), "author": plain(meta["author"]),
                    "published_at": _iso_date(meta["published_at"]) or _visible_date(text),
                    "date_note": _date_note(_iso_date(meta["published_at"]), _visible_date(text)),
                    "modified_at": _iso_date(meta["modified_at"]),
                    "description": plain(meta["description"]), "source_url": page.url.split("#")[0],
                    "highlight_boxes": norm, "consent_banner": consent or "none", "evidence_kind": "page",
                }
            finally:
                browser.close()

    # ------------------------------------------------------------------ PDFs

    def _capture_pdf(self, url: str, quote: str, out_dir: Path, aid: str, timeout: float) -> dict[str, Any]:
        import pymupdf

        body, final_url = self._download_pdf(url, timeout)
        with pymupdf.open(stream=body, filetype="pdf") as doc:
            index, rects = 0, []
            if quote:
                for i, pg in enumerate(doc):
                    rects = pg.search_for(quote)
                    if rects:
                        index = i
                        break
                else:
                    raise CaptureError("the quote is not in the PDF word for word (scanned PDFs have no text)")
            pg = doc[index]
            w, h = pg.rect.width, pg.rect.height
            zoom = min(3.0, 2400 / max(w, h))
            path = out_dir / f"{aid}.png"
            pix = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            pix.save(str(path))
            boxes = merge_lines([{"x": r.x0, "y": r.y0, "w": r.width, "h": r.height} for r in rects])
            info = doc.metadata or {}
            first = plain(doc[0].get_text())
            return {
                "path": str(path), "width": pix.width, "height": pix.height, "title": plain(info.get("title") or ""),
                "outlet": "", "author": plain(info.get("author") or ""), "published_at": _visible_date(first),
                "date_note": "date read from the first page; check it",
                "source_url": final_url, "highlight_boxes": _normalise(boxes, 0, 0, w, h), "pdf_page": index + 1,
                "evidence_kind": "document",
            }

    def _download_pdf(self, url: str, timeout: float) -> tuple[bytes, str]:
        import requests

        for _ in range(5):
            problem = self._url_problem(url)
            if problem:
                raise CaptureError(problem)
            with requests.get(url, timeout=timeout, stream=True, allow_redirects=False,
                              headers={"User-Agent": "OpenMontage-web-evidence/1.0"}) as r:
                if r.is_redirect:
                    url = urllib.parse.urljoin(url, r.headers["Location"])
                    continue
                if r.status_code != 200:
                    raise CaptureError(f"PDF answered HTTP {r.status_code}")
                body = b""
                for chunk in r.iter_content(1 << 16):
                    body += chunk
                    if len(body) > MAX_PDF_BYTES:
                        raise CaptureError("PDF is larger than 40 MB")
                return body, url
        raise CaptureError("too many redirects")

    # ------------------------------------------------------------------ archive

    def _archived_url(self, url: str) -> tuple[str, str]:
        import requests

        try:
            r = requests.get("https://archive.org/wayback/available", params={"url": url}, timeout=15)
            r.raise_for_status()
            snap = ((r.json().get("archived_snapshots") or {}).get("closest") or {})
        except Exception as exc:  # noqa: BLE001 - the capture is still valid without a snapshot
            return "", f"archive.org lookup failed: {type(exc).__name__}"
        return (snap["url"].replace("http://", "https://", 1), "") if snap.get("available") else ("", "none exists")


def _proxy() -> str:
    return os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""


def _chromium_path() -> str:
    for p in (os.environ.get("OPENMONTAGE_CHROMIUM"), "/opt/pw-browsers/chromium"):
        if p and Path(p).exists():
            return str(p)
    return ""
