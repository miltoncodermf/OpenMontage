"""A quiet music bed made from scratch with numpy: soft pads, a slow pluck and a light pulse. No samples, no model, no rights to clear.

Give each video its own ``mood`` and ``seed`` so that two videos do not share a tune.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

SR = 48000
MOODS: dict[str, dict[str, Any]] = {  # chords as MIDI notes, bass first; each lasts two bars
    "calm": {"bpm": 84, "chords": [[45, 57, 60, 64, 71], [41, 57, 60, 65, 67], [48, 55, 60, 64, 67], [43, 55, 59, 62, 69]]},
    "curious": {"bpm": 96, "chords": [[48, 55, 60, 64, 71], [45, 55, 60, 64, 67], [41, 57, 60, 64, 67], [43, 55, 60, 62, 67]]},
    "serious": {"bpm": 72, "chords": [[38, 57, 62, 65, 69], [46, 53, 58, 62, 69], [41, 57, 60, 65, 67], [45, 55, 60, 64, 67]]},
}


def make_bed(out: Path | str, seconds: float, mood: str = "calm", seed: int = 0) -> Path:
    """Write a stereo WAV of ``seconds``. ``seed`` moves the key and the plucked pattern."""
    import numpy as np

    if mood not in MOODS:
        raise ValueError(f"unknown mood {mood!r}; use one of {', '.join(MOODS)}")
    beat, chords = 60 / MOODS[mood]["bpm"], MOODS[mood]["chords"]
    shift, step, n = (seed * 5) % 7 - 3, 7 if seed % 2 == 0 else 3, int(seconds * SR)
    left, right = np.zeros(n), np.zeros(n)

    def add(at: float, sound: Any, gain_left: float, gain_right: float) -> None:
        i = int(at * SR)
        part = sound[: max(0, n - i)]
        left[i:i + len(part)] += part * gain_left
        right[i:i + len(part)] += part * gain_right

    def hz(note: int) -> float:
        return 440 * 2 ** ((note + shift - 69) / 12)

    span = beat * 8
    pad_t, pluck_t, pulse_t = (np.arange(int(s * SR)) / SR for s in (span + 2, 1.1, 0.25))
    pad_env = np.clip(pad_t / 1.6, 0, 1) * np.clip((span + 2 - pad_t) / 2, 0, 1)
    pulse = np.sin(2 * np.pi * (48 * pulse_t - 0.6 * np.exp(-pulse_t * 30))) * np.exp(-pulse_t * 14)
    pads = []
    for chord in chords:
        sides = []
        for detune in (-0.0025, 0.0025):
            sides.append(sum(np.sin(2 * np.pi * hz(note) * (1 + detune) * h * pad_t + q) / h ** 1.9 * (0.07 if q == 0 else 0.04)
                             for q, note in enumerate(chord) for h in (1, 2, 3, 4)) * pad_env)
        pads.append(sides)
    for bar in range(int(seconds / span) + 1):
        at, chord = bar * span, chords[bar % 4]
        add(at, pads[bar % 4][0], 1, 0.4)
        add(at, pads[bar % 4][1], 0.4, 1)
        for i in range(16):
            if (i * step + bar * 3 + seed) % 5 in (0, 2, 3):
                f, pan = hz(chord[1 + (i * 3 + bar) % 4] + 12), 0.5 + 0.35 * np.sin(i * 1.7)
                pluck = (np.sin(2 * np.pi * f * pluck_t) + 0.35 * np.sin(4 * np.pi * f * pluck_t) * np.exp(-pluck_t * 6)) * np.exp(-pluck_t * 4.2)
                add(at + i * beat / 2, pluck * np.clip(pluck_t / 0.004, 0, 1) * 0.07, 1 - pan, pan)
        if bar:
            for i in range(8):
                add(at + i * beat, pulse * (0.13 if i % 2 == 0 else 0.06), 1, 1)
    dry = np.stack([left, right], 1)
    wet, delay = dry.copy(), int(0.31 * SR)
    for gain, k in ((0.28, 1), (0.12, 2)):
        if delay * k < n:
            wet[delay * k:] += dry[:-delay * k, ::-1] * gain
    wet *= 0.25 / max(1e-9, float(np.abs(wet).max()))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", "lowpass=f=3800", "-c:a", "pcm_s24le", str(out)],
                   input=wet.astype("float32").tobytes(), check=True, capture_output=True)
    return Path(out)
