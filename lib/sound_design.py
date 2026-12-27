"""Sound for a finished picture: music that dips under the voice, light effects on scene changes, charts and counters, and the
voices of real people in spoken clips (``lib/spoken_clips.py``), for whom the music stops.

    effects = plan_effects(props)                                  # what plays when, and why; edit freely
    report = mix(props, "voice.wav", "bed.wav", "sound.wav", effects)
    sound_problems(report)                                         # must be []
    props["audio"] = {"narration": {"src": "sound.wav"}}           # voice, music and effects in one file
    asset_manifest["assets"] += effect_records(effects)            # licence and credit of every sound used

Only the sounds in ``assets/sfx`` (CC0, see ``sounds.json`` there) are used. ``lib/music_bed.py`` makes a bed when there is no track.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from lib.loudness import TARGET_LUFS, measure, within_target

SR, HOP = 48000, 480  # 10 ms steps
SFX_DIR = Path(__file__).resolve().parents[1] / "assets/sfx"
MUSIC_UNDER_SPEECH_DB = -20.0  # W3C: background at least 20 dB below speech
EFFECTS_DB = -3.0              # documentary restraint: effects are felt more than noticed
MUSIC_LIFT_DB = 9.0            # how far the music comes up when nobody speaks for a while
SHORT_PAUSE, LONG_PAUSE = 0.35, 1.2  # seconds: no lift below the first, full lift from the second
GROUP_GAP = 1.5                # seconds between the effects of two different moments
WHOOSH_GAP = 15.0              # not every cut gets a sound
MAX_PER_MINUTE = 16
# No playful sound while the video speaks of people being hurt.
GRAVE = re.compile(r"\b(kill\w*|dead|deaths?|died|dying|victims?|injur\w+|wounded|casualt\w+|affected|emergency|famine|suicide|murder\w*|war)\b"
                   r"|死亡|遇难|丧生|受灾|受影响|受伤|紧急状态|灾民|战争", re.I)


@lru_cache(maxsize=1)
def library() -> dict[str, Any]:
    return json.loads((SFX_DIR / "sounds.json").read_text(encoding="utf-8"))


def _texts(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [t for k, v in value.items() if k not in ("source", "sourceLabel", "id") for t in _texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in _texts(v)]
    return [value] if isinstance(value, str) else []


def is_grave(cut: dict[str, Any], captions: list[dict[str, Any]]) -> bool:
    """The scene shows or says something about people being hurt."""
    a, b = cut["in_seconds"] * 1000, cut["out_seconds"] * 1000
    said = "".join(str(w["word"]) + ("" if re.search(r"[\u4e00-\u9fff]", str(w["word"])) else " ") for w in captions if w["endMs"] > a and w["startMs"] < b)
    return bool(GRAVE.search(" ".join([said, *_texts(cut)])))


def _scene_sounds(cut: dict[str, Any]) -> list[tuple[float, str, float, str]]:
    """(time in the scene, sound, gain in dB, reason) for what the scene itself animates."""
    kind, out = cut.get("type"), []
    if kind == "graphic_scene":
        t, c = cut["graphic"]["template"], cut["graphic"]["content"]
        if t == "big_number":
            seconds = c.get("seconds") or 1.4
            run = "short" if seconds < 0.8 else "medium" if seconds < 1.6 else "long"
            out = [(c["at"], f"data-countup-{run}", 0, "number counts up"), (c["at"] + seconds, "data-number-land", -2, "number lands")]
        elif t == "bar_chart":
            for i, b in enumerate(c["bars"]):
                out.append((b["at"] + 0.6, "data-bar-grow", 0 if b.get("tone") else -4, f"bar {i + 1} grows"))
        elif t == "line_chart":
            out = [(min(s["at"] for s in c["series"]), "data-chart-reveal", 0, "chart starts to draw")]
            out += [(m["at"], "data-number-land", -5, "value marked") for m in c.get("marks") or []]
        elif t == "scale":
            out = [(i["at"], "pop-small-in", 0, "circle appears") for i in c["items"]]
        elif t == "claim":
            out = [(c["at"], "impact-light-soft", 0, "verdict appears")]
        elif t == "roadmap":
            out = [(c["at"], "swish-soft", 0, "timeline appears")]
        elif t == "status_board":
            out = [(x["at"], "pop-small-in", -2, "line appears") for key in ("known", "unknown") for x in c[key]]
        elif t == "cause_chain":
            out = [(s["at"], "pop-small-in", -2, "step appears") for s in c["steps"]]
        elif t == "chapter":
            out = [(0.3, "whoosh-medium-soft", 0, "chapter card")]
        elif t == "agenda":
            out = [((c.get("at") or 0.15) + 0.1, "whoosh-medium-soft", 0, "chapter opens")] if c.get("current") else [(k["at"], "swish-soft", 0, "chapter is named") for k in c["chapters"]]
        elif t == "stairs":
            out = [(s["at"] + 0.4, "data-bar-grow", 0, "step appears") for s in c["steps"] if s.get("at") is not None and s["at"] >= 0]
        elif t == "cards":
            out = [(k["at"], "pop-small-in", -2, "card appears") for k in c["cards"]]
        elif t == "feed":
            out = [(k["at"], "swish-soft", 0, "swipe") for k in c["clips"][1:]]
        elif t == "wall":
            out = [(c["at"], "data-countup-long", 0, "wall fills"), (c["at"] + c["seconds"], "data-number-land", -2, "number lands")]
        elif t == "endings":
            out = [(x["at"] + 1.1, "pop-small-in", -2, "bar is full") for x in c["things"]] + [(c["feed"]["at"], "swish-soft", 0, "feed starts")]
        elif t == "word_test":
            out = [(w["press"], "click-mouse-soft", 0, "key") for w in c["words"] if w.get("press") is not None]
            out += [(c["score"]["at"] + 0.9, "data-number-land", -2, "score lands")] if c.get("score") else []
        elif t == "star":  # only the star of the explanation; the one that viewers must spot comes without a sound
            out = [(c["at"], "pop-small-in", 0, "star appears")]
        elif t == "brain" and c.get("front"):
            out = [(c["front"]["at"], "swish-soft", -3, "front lights up")]
    elif kind in ("evidence_scene", "document_page"):
        if kind == "document_page":
            out = [(0.05, "foley-paper-slide", 0, "page arrives")]
        out.append((cut["evidence"].get("highlightAt", 0.9), "writing-highlighter", 0, "quote is marked"))
    elif kind == "app_scene":
        c = cut["app"]["content"]
        if cut["app"]["template"] == "browser" and c.get("typeAt") is not None:
            out = [(c["typeAt"], "keyboard-typing-steady-short", 0, "address is typed")]
        out += [(s["at"], "click-mouse-soft", 0, "click") for s in cut["app"].get("steps") or [] if s.get("kind") == "click"]
    return sorted(out)


def _whoosh(cut: dict[str, Any]) -> tuple[float, str]:
    """Time and sound for the change into this scene: on the camera's flight if there is one, else on the cut."""
    graphic = cut.get("graphic") or {}
    views = sorted((graphic.get("content") or {}).get("views") or [], key=lambda v: v["at"])
    if graphic.get("template") in ("map", "globe") and len(views) > 1 and views[1]["at"] < 1:
        return views[1]["at"] + (views[1].get("seconds") or 1.4) * 0.4, "whoosh-slow-soft"
    return 0.0, "whoosh-medium-soft"


def _shown(cut: dict[str, Any], at: float) -> float:
    """When a moment of the scene is on screen, in seconds after the cut starts. In a translated version the scene follows
    another voice and runs faster or slower (``scene_clock``); in a short it may start part-way in."""
    clock = cut.get("scene_clock")
    if not clock:
        return at - float(cut.get("scene_offset_seconds") or 0)
    for (t0, s0), (t1, s1) in zip(clock, clock[1:]):
        if s0 <= at <= s1:
            return t0 + (at - s0) * (t1 - t0) / max(s1 - s0, 1e-6)
    return at - clock[0][1] if at < clock[0][1] else clock[-1][0] + at - clock[-1][1]


def plan_effects(props: dict[str, Any], quiet: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Effects in time order. ``quiet`` names cut ids that get none; scenes about people being hurt get none anyway.

    ``at`` is the moment on screen; the sound is shifted so that its own peak meets it.
    """
    cuts, captions = props["cuts"], props.get("captions") or []
    silent = {c["id"] for c in cuts if c["id"] in quiet or c.get("type") == "spoken_clip" or is_grave(c, captions)}
    plan: list[dict[str, Any]] = []

    def put(cut: dict[str, Any], at: float, sound: str, gain: float, why: str, rate: float = 1.0) -> None:
        plan.append({"sound": sound, "at": round(at, 3), "gain_db": gain, "rate": rate, "cut": cut["id"], "why": why})

    last = -GROUP_GAP
    for cut in cuts:
        if cut["id"] in silent:
            continue
        start, end, previous, repeats = cut["in_seconds"], cut["out_seconds"], None, 0
        for at, sound, gain, why in _scene_sounds(cut):
            t = start + _shown(cut, at)
            if not cut["in_seconds"] <= t < end - 0.1 or (previous is None and t - last < GROUP_GAP) or (previous is not None and t - last < 0.3):
                continue
            repeats = repeats + 1 if sound == previous else 0
            put(cut, t, sound, gain, why, round(min(1.12, 1 + 0.04 * repeats), 2))  # a row of bars or labels steps up a little
            previous, last = sound, t
    taken, last = [e["at"] for e in plan], -WHOOSH_GAP
    for cut in cuts[1:]:
        at, sound = _whoosh(cut)
        t = cut["in_seconds"] + _shown(cut, at)
        if cut["id"] in silent or cut.get("scene_offset_seconds") or t - last < WHOOSH_GAP or any(abs(t - x) < 0.7 for x in taken):
            continue
        put(cut, t, sound, 0, "scene changes")
        last = t
    return sorted(plan, key=lambda e: e["at"])


def _read(path: Path | str, channels: int, filters: str = "") -> Any:
    import numpy as np

    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vn", *(["-af", filters] if filters else []), "-ar", str(SR), "-ac", str(channels), "-f", "f32le", "-"]
    raw = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True, timeout=600).stdout, np.float32)
    return raw.reshape(-1, channels)


def _write(path: Path | str, sound: Any, filters: str = "") -> None:
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(sound.shape[1]), "-i", "-", *(["-af", filters] if filters else []),
           "-ar", str(SR), "-c:a", "pcm_s24le", str(path)]
    subprocess.run(cmd, input=sound.astype("float32").tobytes(), capture_output=True, check=True, timeout=600)


def _level(sound: Any) -> Any:
    """RMS in dB for every 10 ms."""
    import numpy as np

    n = len(sound) // HOP
    return 10 * np.log10((sound[: n * HOP] ** 2).mean(axis=1).reshape(n, HOP).mean(axis=1) + 1e-12)


def speech_mask(voice: Any) -> Any:
    """True for every 10 ms in which somebody speaks; pauses inside a phrase count as speech."""
    import numpy as np

    level = _level(voice)
    active = level > np.percentile(level, 90) - 28
    edges = np.flatnonzero(np.diff(np.r_[False, ~active, False].astype(int)))
    for a, b in zip(edges[::2], edges[1::2]):
        if (b - a) * HOP / SR < SHORT_PAUSE and a > 0 and b < len(active):
            active[a:b] = True
    return active


def music_lift(speech: Any, lift_db: float = MUSIC_LIFT_DB) -> Any:
    """How far the music rises above its level under speech, in dB, for every 10 ms.

    The rise is small in a breath and full in a long pause, and it is over before the next word starts.
    """
    import numpy as np

    lift = np.zeros(len(speech))
    edges = np.flatnonzero(np.diff(np.r_[False, ~speech, False].astype(int)))
    for a, b in zip(edges[::2], edges[1::2]):
        seconds = (b - a) * HOP / SR
        top = lift_db * float(np.clip((seconds - SHORT_PAUSE) / (LONG_PAUSE - SHORT_PAUSE), 0, 1))
        t = (np.arange(b - a) + 0.5) * HOP / SR
        rise = np.ones(b - a) if a == 0 else np.clip(t / min(0.8, seconds * 0.55), 0, 1)
        fall = np.ones(b - a) if b == len(speech) else np.clip((seconds - t) / min(0.4, seconds * 0.4), 0, 1)
        x = np.minimum(rise, fall)
        lift[a:b] = top * x * x * (3 - 2 * x)
    return lift


def _fit(music: Any, n: int, overlap: float = 2.0) -> Any:
    """Loop a short track with a crossfade; cut a long one."""
    import numpy as np

    if not len(music):
        raise ValueError("the music is empty, or music_offset is past its end")
    k = min(int(overlap * SR), len(music) // 3)
    out = music
    fade = np.sqrt(np.linspace(0, 1, k, dtype="float32"))[:, None]
    while len(out) < n:
        out = np.concatenate([out[:-k], out[-k:] * fade[::-1] + music[:k] * fade, music[k:]])
    return out[:n].copy()


def mix(props: dict[str, Any], voice: Path | str, music: Path | str | None, out: Path | str, effects: list[dict[str, Any]], *,
        music_db: float = MUSIC_UNDER_SPEECH_DB, lift_db: float = MUSIC_LIFT_DB, effects_db: float = EFFECTS_DB, music_offset: float = 0.0,
        fade_in: float = 0.5, fade_out: float = 1.5) -> dict[str, Any]:
    """Write voice, music and effects as one mastered file as long as the picture, and return what was measured.

    ``music_db`` is the music's level against the voice while it speaks; ``effects_db`` moves all effects together.
    """
    import numpy as np

    seconds = max(c["out_seconds"] for c in props["cuts"]) + float(props.get("tailPaddingSeconds") or 0)
    n = round(seconds * SR)
    spoken = _read(voice, 1)
    if len(spoken) > n + SR // 10:
        raise ValueError(f"the voice runs {len(spoken) / SR:.1f} s but the picture ends at {seconds:.1f} s")
    voice_track = np.zeros((n, 1), "float32")
    voice_track[: len(spoken)] = spoken[:n]
    voice_track *= 10 ** ((TARGET_LUFS - measure(Path(voice))["integrated_lufs"]) / 20)
    # Real people speak as loud as the narrator, and nothing plays under them.
    t, music_on, narrated, silent_clips = np.arange(n) / SR, np.ones(n), np.ones(n // HOP, bool), []
    clips = [c for c in props["cuts"] if c.get("type") == "spoken_clip"]
    for c in clips:
        a, b = c["in_seconds"], c["out_seconds"]
        said, skipped = _read(c["source"], 1, "highpass=f=70"), round(float(c.get("scene_offset_seconds") or 0) * SR)
        said, loudness = said[skipped: skipped + min(n, round(b * SR)) - round(a * SR)].copy(), measure(Path(c["source"]))["integrated_lufs"]
        if loudness < -50:
            silent_clips.append(c["id"])
            continue
        k = min(len(said), SR // 50)
        said[:k] *= np.linspace(0, 1, k, dtype="float32")[:, None]
        said[len(said) - k:] *= np.linspace(1, 0, k, dtype="float32")[:, None]
        voice_track[round(a * SR): round(a * SR) + len(said)] += said * 10 ** ((TARGET_LUFS - loudness) / 20)
        music_on = np.minimum(music_on, np.maximum(np.clip((a - 0.05 - t) / 0.5, 0, 1), np.clip((t - b) / 0.8, 0, 1)))
        narrated[int(a * SR / HOP): int(b * SR / HOP) + 1] = False
    speech = speech_mask(voice_track)
    narrated &= speech
    total = np.repeat(voice_track, 2, axis=1)

    margin = None
    if music:
        with tempfile.TemporaryDirectory() as tmp:
            bed = Path(tmp) / "bed.wav"
            # Room for the voice where consonants live.
            _write(bed, _fit(_read(music, 2, "equalizer=f=2800:t=o:w=1.5:g=-4")[int(music_offset * SR):], n))
            music_track = _read(bed, 2)[:n] * 10 ** ((TARGET_LUFS + music_db - measure(bed)["integrated_lufs"]) / 20)
        lift = music_lift(speech, lift_db)
        gain = 10 ** (np.interp(np.arange(n), (np.arange(len(lift)) + 0.5) * HOP, lift) / 20)
        gain *= np.clip(t / max(fade_in, 0.01), 0, 1) * np.clip((seconds - t) / max(fade_out, 0.01), 0, 1) * music_on
        music_track *= gain[:, None].astype("float32")
        margin = float(np.median(_level(voice_track)[narrated]) - np.median(_level(music_track)[narrated]))
        total += music_track

    sounds, loudest = library()["sounds"], None
    fx = np.zeros((n, 2), "float32")
    for e in effects:
        info = sounds[e["sound"]]
        wave, rate = _read(SFX_DIR / f"{e['sound']}.flac", 2), float(e.get("rate", 1.0))
        if rate != 1:
            x = np.arange(int(len(wave) / rate)) * rate
            wave = np.stack([np.interp(x, np.arange(len(wave)), wave[:, c]) for c in (0, 1)], 1).astype("float32")
        i = round((e["at"] - info["sync"] / rate) * SR)
        wave = wave[max(0, -i):][: max(0, n - max(0, i))]
        fx[max(0, i): max(0, i) + len(wave)] += wave * 10 ** ((e["gain_db"] + effects_db) / 20)
    if effects:
        loudest = float(np.percentile(_level(voice_track)[speech], 95) - _level(fx).max())
        total += fx

    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "raw.wav"
        _write(raw, total * 0.5)
        push, ceiling = TARGET_LUFS - measure(raw)["integrated_lufs"], 0.8
        master = lambda: _write(out, total * 0.5, f"volume={push:.2f}dB,alimiter=limit={ceiling:.3f}:attack=2:release=60:level=0")
        master()
        # The limiter takes a little loudness away; give it back once.
        if (short := TARGET_LUFS - measure(Path(out))["integrated_lufs"]) > 0.3:
            push += short
            master()
        # Between two samples the wave can rise above the limit; then a second pass with a lower one.
        if (peak := measure(Path(out))["true_peak_dbtp"]) > -1.1:
            ceiling *= 10 ** ((-1.4 - peak) / 20)
            master()
    return {"output": str(out), "seconds": round(seconds, 2), "effects": len(effects), "effects_per_minute": round(len(effects) / seconds * 60, 1),
            "music_below_voice_db": margin and round(margin, 1), "loudest_effect_below_voice_db": loudest and round(loudest, 1),
            "spoken_clips": len(clips), "silent_clips": silent_clips,
            "pause_share": round(float(1 - speech.mean()), 3), **measure(Path(out))}


def sound_problems(report: dict[str, Any]) -> list[str]:
    """What is wrong with a mix; ``[]`` means it can be used."""
    out = []
    if not within_target(report):
        out.append(f"loudness {report['integrated_lufs']:.1f} LUFS, peak {report['true_peak_dbtp']:.1f} dBTP; want {TARGET_LUFS:g} ±1 and at most -1")
    out += [f"{name}: nothing is heard in this spoken clip" for name in report.get("silent_clips") or []]
    if (m := report["music_below_voice_db"]) is not None and m < 17:
        out.append(f"music is only {m} dB below the voice; lower music_db")
    if (e := report["loudest_effect_below_voice_db"]) is not None and e < 3:
        out.append(f"an effect is only {e} dB below the voice; lower effects_db or that effect")
    if report["effects_per_minute"] > MAX_PER_MINUTE:
        out.append(f"{report['effects_per_minute']} effects a minute; at most {MAX_PER_MINUTE}")
    return out


def effect_records(effects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Asset manifest entries, with licence and credit, for every sound file used."""
    lib = library()
    src, out = lib["source"], []
    for name in sorted({e["sound"] for e in effects}):
        out.append({"id": f"sfx-{name}", "asset_id": f"sfx-{name}", "type": "sfx", "path": f"assets/sfx/{name}.flac", "sha256": lib["sounds"][name]["sha256"],
                    "scene_ids": sorted({e["cut"] for e in effects if e["sound"] == name}), "rights_status": "cleared", "license": src["license"],
                    "source_url": src["source_url"], "attribution": src["attribution"], "retrieved_at": src["retrieved_at"]})
    return out


def replace_sound(video: Path | str, sound: Path | str, out: Path | str) -> Path:
    """The same picture, untouched, with the new sound."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(sound), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-movflags", "+faststart", str(out)], capture_output=True, check=True, timeout=600)
    return Path(out)
