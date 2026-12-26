"""The voices scene shows measured loudness and melody, so the measurement has to be right."""

import numpy as np
import pytest

from lib.voice_shape import levels, melody, voice_shape

sf = pytest.importorskip("soundfile")
RATE = 24000


def _voice(path, hz, loud=0.3):
    """A buzzing tone with overtones, like a voice, that glides from ``hz[0]`` to ``hz[1]``, then half a second of silence."""
    pitch = np.linspace(*hz, RATE)
    phase = 2 * np.pi * np.cumsum(pitch) / RATE
    tone = sum(np.sin(k * phase) / k for k in range(1, 8))
    sf.write(path, np.concatenate([loud * tone / np.abs(tone).max(), np.zeros(RATE // 2)]), RATE)
    return path


def test_a_rising_voice_is_drawn_rising(tmp_path):
    line = melody(_voice(tmp_path / "up.wav", (120, 240)))
    heard = [hz for hz in line if hz]
    assert heard[2] == pytest.approx(125, abs=8) and heard[-2] == pytest.approx(235, abs=12)
    assert line[-5:] == [None] * 5  # nothing is drawn where nobody speaks


def test_the_louder_recording_has_the_taller_bars(tmp_path):
    loud, calm = (levels(_voice(tmp_path / f"{v}.wav", (150, 150), v)) for v in (0.6, 0.2))
    assert max(loud) == pytest.approx(3 * max(calm), rel=0.05) and len(loud) == 80


def test_one_half_of_the_scene(tmp_path):
    shape = voice_shape(_voice(tmp_path / "a.wav", (150, 180)), "At the table", "I had a sandwich.", 2.0)
    assert shape["seconds"] == 1.5 and shape["at"] == 2.0 and shape["name"] == "At the table"
