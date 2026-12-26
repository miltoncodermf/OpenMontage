"""Loudness and melody of a recorded sentence, for the ``voices`` scene: what viewers see is measured, not drawn."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

STEP = 0.02
FLOOR, CEILING = 75.0, 480.0  # Hz, the range of speaking voices


def _read(path: str | Path) -> tuple[np.ndarray, int]:
    import soundfile as sf

    sound, rate = sf.read(str(path), always_2d=True)
    return sound.mean(axis=1), rate


def levels(path: str | Path, bars: int = 80) -> list[float]:
    """Loudness (RMS, 0 to 1) in equal parts of the recording. Not scaled, so two recordings can be compared."""
    sound, _ = _read(path)
    return [round(float(np.sqrt(np.mean(part**2))), 4) for part in np.array_split(sound, bars)]


def melody(path: str | Path) -> list[float | None]:
    """Pitch in Hz every 0.02 s, ``None`` where the voice has none (pauses, s, t, f). Found by autocorrelation."""
    sound, rate = _read(path)
    size = int(0.045 * rate)
    window = np.hanning(size)
    shortest, longest = int(rate / CEILING), int(rate / FLOOR)
    quiet = 0.12 * float(np.sqrt(np.mean(sound**2)))
    shape = np.fft.irfft(np.abs(np.fft.rfft(window, 4 * size)) ** 2)[:size]  # what the window itself adds
    found: list[float | None] = []
    for start in range(0, len(sound) - size, int(STEP * rate)):
        part = sound[start : start + size]
        part = part - part.mean()
        if np.sqrt(np.mean(part**2)) < quiet:
            found.append(None)
            continue
        match = np.fft.irfft(np.abs(np.fft.rfft(part * window, 4 * size)) ** 2)[:size]
        match = (match / match[0]) / np.maximum(shape / shape[0], 0.05)
        reach = match[shortest : min(longest, int(0.8 * size))]
        # The first peak that is nearly as good as the best one is the tone itself, not the octave below it.
        peaks = [i for i in range(1, len(reach) - 1) if reach[i - 1] < reach[i] >= reach[i + 1] and reach[i] > 0.85 * reach.max()]
        found.append(round(rate / (shortest + peaks[0]), 1) if peaks and reach[peaks[0]] > 0.5 else None)
    return _steady(found)


def _steady(found: list[float | None]) -> list[float | None]:
    """Drop single readings that jump more than half an octave away from their neighbours."""
    kept = list(found)
    for i, hz in enumerate(found):
        near = [x for x in found[max(0, i - 3) : i + 4] if x]
        if hz and (len(near) < 3 or abs(np.log2(hz / np.median(near))) > 0.5):
            kept[i] = None
    return kept


def voice_shape(path: str | Path, name: str, text: str, at: float) -> dict[str, Any]:
    """One half of the ``voices`` scene, starting at ``at`` seconds."""
    sound, rate = _read(path)
    return {"name": name, "text": text, "levels": levels(path), "melody": melody(path), "at": at, "seconds": round(len(sound) / rate, 2)}
