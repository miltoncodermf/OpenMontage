"""Faults that only show in motion, from one reading of the finished file.

    python -m lib.motion_check film.mp4 [props.json]        # with the props, every finding names its scene

- an empty page: nothing but the caption for a quarter of a second or more, as when a scene waits for its first word
- a flicker: the picture jumps away for one frame and comes back
- a stuck picture: no change at all for four seconds (closing screens are left out)
- flashes: more than three a second on over 5 % of the picture (WCAG 2.3.1); big numbers that count up fast do this
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

CELLS = (32, 18)
FLASH_AREA = 0.05  # a quarter of a 10-degree field, for a video that fills a phone or a laptop screen; ordinary swipes stay below it
CAPTIONS = {"wide": (0.76, 0.92), "tall": (0.70, 0.92)}  # rows that hold the caption, as shares of the height


def _read(path: Path) -> tuple[np.ndarray, np.ndarray, float]:
    """(grey frames, small colour frames in linear light, frames per second)."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(path)],
                           capture_output=True, text=True, check=True)
    stream = json.loads(probe.stdout)["streams"][0]
    w, h = stream["width"], stream["height"]
    above, below = stream["r_frame_rate"].split("/")
    size = (160, max(2, round(80 * h / w) * 2)) if w >= h else (max(2, round(80 * w / h) * 2), 160)
    with tempfile.TemporaryDirectory() as tmp:
        grey, colour = Path(tmp) / "grey", Path(tmp) / "colour"
        graph = f"[0:v]split[a][b];[a]scale={size[0]}:{size[1]}:flags=area,format=gray[g];[b]scale={CELLS[0]}:{CELLS[1]}:flags=area,format=rgb24[c]"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-filter_complex", graph, "-map", "[g]", "-f", "rawvideo", str(grey), "-map", "[c]", "-f", "rawvideo", str(colour)],
                       check=True, capture_output=True)
        g = np.fromfile(grey, np.uint8).reshape(-1, size[1], size[0])
        c = np.fromfile(colour, np.uint8).reshape(-1, CELLS[0] * CELLS[1], 3).astype(np.float32) / 255
    return g, np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4), int(above) / int(below)


def _runs(flags: np.ndarray, at_least: float) -> list[tuple[int, int]]:
    """(first, length) of every unbroken stretch of true values."""
    idx = np.flatnonzero(flags)
    return [(int(r[0]), len(r)) for r in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1) if len(r) and len(r) >= at_least]


def _swings(x: np.ndarray, step: float, darker_than: float) -> list[int]:
    """Frames where one cell has finished a change of at least ``step`` since the last turning point."""
    out, last, way = [], x[0], 0
    for i, v in enumerate(x):
        if way and (v - last) * way > 0:
            last = v  # still going the same way
        elif abs(v - last) >= step and min(v, last) < darker_than:
            way = 1 if v > last else -1
            last = v
            out.append(i)
    return out


def _flashes(cells: np.ndarray, fps: float) -> list[tuple[int, float]]:
    """(frame, share of the picture) where too much of it flashes, one entry for each stretch."""
    light = cells @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    red = np.maximum(0, cells[..., 0] - cells[..., 1] - cells[..., 2])
    found = []
    for x, step, darker in ((light, 0.1, 0.8), (red, 0.19, 9)):
        hit = np.zeros(x.shape, bool)
        for c in np.flatnonzero(np.ptp(x, axis=0) >= step):
            s = _swings(x[:, c], step, darker)
            for a, b in zip(s, s[6:]):  # seven swings: more than three flashes
                if b - a < fps:
                    hit[a:b, c] = True
        share = hit.mean(axis=1)
        found += [(a, float(share[a:a + n].max())) for a, n in _runs(share > FLASH_AREA, 1)]
    return sorted(found)


def motion_problems(path: Path | str, props: dict[str, Any] | None = None) -> list[str]:
    grey, cells, fps = _read(Path(path))
    n, h, w = grey.shape
    cuts = (props or {}).get("cuts") or []

    def where(frame: int) -> str:
        t = frame / fps
        cut = next((c for c in reversed(cuts) if c["in_seconds"] <= t + 0.5 / fps), None)
        return (f"{cut['id']} at " if cut else "") + f"{int(t // 60)}:{t % 60:04.1f}"

    problems = []
    top, bottom = CAPTIONS["wide" if w >= h else "tall"]
    rows = np.ones(h, bool)
    rows[int(h * top): int(h * bottom)] = False
    page = grey[:, rows].reshape(n, -1).astype(np.int16)
    drawn = (np.abs(page - np.median(page, axis=1).astype(np.int16)[:, None]) > 14).mean(axis=1)
    edge = round(fps)  # a film may open from an empty page and close on one
    for a, k in _runs(drawn < 0.004, 0.24 * fps):
        if a > edge / 2 and a + k < n - edge:
            problems.append(f"{where(a)}: the page is empty for {k / fps:.1f} s")
    whole = grey.reshape(n, -1).astype(np.int16)
    step = np.abs(np.diff(whole, axis=0)).mean(axis=1)
    over = np.abs(whole[2:] - whole[:-2]).mean(axis=1)
    for i in np.flatnonzero((step[:-1] > 2.5) & (step[1:] > 2.5) & (over < 0.35 * np.minimum(step[:-1], step[1:]))):
        problems.append(f"{where(int(i) + 1)}: the picture flickers for one frame")
    for a, k in _runs(step < 0.02, 4 * fps):
        if "end-card" not in where(a):
            problems.append(f"{where(a)}: the picture stands still for {k / fps:.1f} s")
    problems += [f"{where(a)}: {share:.0%} of the picture flashes more than three times a second" for a, share in _flashes(cells, fps)]
    return problems


if __name__ == "__main__":
    found = motion_problems(sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else None)
    print("\n".join(found) or "no faults in motion")
    sys.exit(1 if found else 0)
