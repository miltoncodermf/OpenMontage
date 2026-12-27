import shutil
import subprocess

import numpy as np
import pytest

from lib.motion_check import motion_problems

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
W, H, FPS = 320, 180, 30


def film(tmp_path, seconds, draw):
    """``draw(frame, i)`` paints on a page with a box that slides slowly, so that a good film is never still."""
    frames = np.full((round(seconds * FPS), H, W, 3), 230, np.uint8)
    for i, f in enumerate(frames):
        f[40:100, 20 + i % 200: 100 + i % 200] = (60, 60, 160)
        draw(f, i)
    path = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", "-crf", "10", str(path)],
                   input=frames.tobytes(), check=True)
    return path


def test_a_calm_film_has_no_faults(tmp_path):
    assert motion_problems(film(tmp_path, 4, lambda f, i: None)) == []


def test_an_empty_page_is_named_with_its_scene(tmp_path):
    def draw(f, i):
        if 60 <= i < 72:
            f[:] = 230
            f[145:160, 100:220] = 20  # the caption alone does not fill a page
    found = motion_problems(film(tmp_path, 4, draw), {"cuts": [{"id": "one", "in_seconds": 0}, {"id": "two", "in_seconds": 2.0}]})
    assert found == ["two at 0:02.0: the page is empty for 0.4 s"]


def test_one_wrong_frame(tmp_path):
    def draw(f, i):
        if i == 50:
            f[:] = 90
    assert motion_problems(film(tmp_path, 4, draw)) == ["0:01.7: the picture flickers for one frame"]


def test_a_stuck_picture_but_not_the_closing_screen(tmp_path):
    def draw(f, i):
        f[:] = 230
        f[40:100, 20 + min(i, 30): 100 + min(i, 30)] = (60, 60, 160)
    path = film(tmp_path, 6, draw)
    assert len(motion_problems(path, {"cuts": [{"id": "chart", "in_seconds": 0}]})) == 1
    assert motion_problems(path, {"cuts": [{"id": "end-card-1", "in_seconds": 0}]}) == []


def test_fast_flashes_on_a_part_of_the_picture(tmp_path):
    def draw(f, i):
        if i % 6 < 3:
            f[110:150, 40:140] = 20
    found = motion_problems(film(tmp_path, 3, draw))
    assert len(found) == 1 and "flashes more than three times a second" in found[0]
