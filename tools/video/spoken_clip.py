"""Find a sentence in a recording of a real person and cut it out with its sound, its exact words and its record.

1. ``find``: where are these words spoken? Reads a transcript with times, or listens to the recording, and returns the time
   and the minute of speech before and after, so the excerpt can be judged in context.
2. ``cut``: cuts at the quiet moments around the sentence, listens to the finished clip and lays the words of the quote on
   the times it heard. ``data["problems"]`` lists what the record still lacks (``lib/spoken_clips.clip_problems``).

The recording is a file, a direct download from the owner's own site or podcast feed, or an ``.m3u8`` stream, of which only
the part that is needed is fetched. Video platforms whose terms bar downloads are refused.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

from lib.evidence import outlet_from_url, sha256_of
from lib.footage import load_policy, rights_class
from lib.spoken_clips import CONTEXT_SECONDS, clip_problems, context_warnings, find_words, read_transcript, rights, time_words, title, wording_differences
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

USER_AGENT = "Mozilla/5.0 (compatible; clip-fetcher/1.0)"
LEVELS_PER_SECOND = 15       # SpokenClip.tsx
LEAD, TAIL = 0.35, 0.5       # how far from the first and last word a cut may fall
AROUND = CONTEXT_SECONDS + 12  # seconds listened to on each side of the sentence
DOWNLOAD_SECONDS = 1500
MIN_SCORE = 0.6


def probe(path: Path | str) -> dict[str, Any]:
    """Length, sound and picture size; the cover image inside a podcast file is not a picture."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height:stream_disposition=attached_pic",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=120, check=True).stdout
    info = json.loads(out)
    video = next((s for s in info["streams"] if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    return {"duration": float(info.get("format", {}).get("duration") or 0), "has_audio": any(s.get("codec_type") == "audio" for s in info["streams"]),
            **({"width": int(video["width"]), "height": int(video["height"])} if video else {})}


def quiet_points(sound: Any, before: float, start: float, end: float, after: float) -> tuple[float, float]:
    """Where to cut, in seconds: the quietest moment beside the first and the last word, short of the neighbouring words."""
    import numpy as np

    from lib.sound_design import _level

    level = np.convolve(_level(sound), np.ones(5) / 5, "same")  # 50 ms

    def quietest(a: float, b: float) -> float:
        i = min(max(0, int(a * 100)), len(level) - 1)
        return (i + int(level[i: max(i + 1, int(b * 100))].argmin()) + 0.5) / 100

    return quietest(max(before - 0.04, start - LEAD), start + 0.02), quietest(end - 0.02, min(after + 0.04, end + TAIL))


def stream_parts(playlist: str, url: str, start: float, end: float) -> tuple[list[str], float]:
    """The pieces of an HLS media playlist between two times, and the time at which the first one starts."""
    header, parts, first, at, seconds = [], [], None, 0.0, 0.0
    for line in (raw.strip() for raw in playlist.splitlines()):
        if line.startswith("#EXTINF:"):
            seconds = float(line[8:].split(",")[0])
        elif line.startswith("#EXT-X-MAP:"):
            header = [urllib.parse.urljoin(url, re.search(r'URI="([^"]+)"', line)[1])]
        elif line.startswith("#EXT-X-KEY") and "METHOD=NONE" not in line or line.startswith("#EXT-X-BYTERANGE"):
            raise ValueError("this stream is encrypted or not cut into files; use another copy of the recording")
        elif line and not line.startswith("#"):
            if at + seconds > start and at < end:
                first = at if first is None else first
                parts.append(urllib.parse.urljoin(url, line))
            at += seconds
    if first is None:
        raise ValueError(f"the stream is {at:.0f} s long and has nothing at {start:.0f} s")
    return header + parts, first


class SpokenClip(BaseTool):
    name = "spoken_clip"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "clip_acquisition"
    provider = "spoken_clip"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["cmd:ffmpeg", "python:requests", "python:faster_whisper"]
    install_instructions = "pip install faster-whisper requests   # and ffmpeg; no API keys, the speech model downloads itself"
    capabilities = ["find_words_in_recording", "clip_with_sound", "rights_recording"]
    best_for = ["a real person saying the sentence that proves a point: a hearing, an interview, a talk, a podcast"]
    not_good_for = ["silent footage (footage_scout)", "films, music, sport", "anything from YouTube or another platform that bars downloads"]

    input_schema = {
        "type": "object",
        "required": ["output_dir", "quote"],
        "properties": {
            "action": {"type": "string", "enum": ["find", "cut"], "default": "find"},
            "output_dir": {"type": "string", "description": "Use the same folder for find and cut."},
            "quote": {"type": "string", "description": "The words to find; for cut, exactly as they are spoken, with full stops. Write a swear word as s**t."},
            "recording": {"type": "string", "description": "File, direct download address or .m3u8 stream of the owner's own copy."},
            "transcript": {"type": "string", "description": "A .vtt, .srt or transcriber .json of the recording, if there is one; saves listening to all of it."},
            "start": {"type": "number", "description": "About where the words are, in seconds. Without it the whole recording is searched."},
            "end": {"type": "number", "description": "cut: where it should end, in seconds, when the last word was cut short or the laughter after it belongs to the clip."},
            "asset_id": {"type": "string", "description": "For cut: short name of the clip, also the file name."},
            "record": {"type": "object", "description": "For cut: speaker, speaker_role, event, place, said_on, recording_kind, source_url, official_copy, attribution, license "
                                                        "(for example 'public domain', 'CC BY 4.0' or 'fair-use excerpt'), corroborated_by, in_context, later, supports_line, shows_children, "
                                                        "before and after (from an official transcript; otherwise as heard), "
                                                        "wording_note, file_url when `recording` is a file. See docs/spoken-clips.md."},
            "bleep": {"type": "array", "items": {"type": "string"}, "description": "Words to cover with a tone, as spoken."},
            "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Only to remove black borders: x, y, width, height from 0 to 1."},
            "model": {"type": "string", "default": "small", "description": "Speech model for the sentence and the finished clip."},
            "search_model": {"type": "string", "default": "tiny", "description": "Faster speech model for searching a long recording."},
            "language": {"type": "string", "default": "en"},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=2048, vram_mb=0, disk_mb=3000, network_required=False)
    retry_policy = RetryPolicy(max_retries=0)
    side_effects = ["downloads recordings to <output_dir>/raw", "writes clips and transcripts to <output_dir>"]
    user_visible_verification = ["Read the minute before and after", "Look at the clip: right person, no child who can be recognised", "The owner hears every clip on the approval page"]

    def get_status(self) -> ToolStatus:
        import importlib.util
        import shutil

        ready = shutil.which("ffmpeg") and shutil.which("ffprobe") and importlib.util.find_spec("faster_whisper")
        return ToolStatus.AVAILABLE if ready else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        out_dir = Path(inputs["output_dir"]).resolve()
        (out_dir / "raw").mkdir(parents=True, exist_ok=True)
        try:
            result = self._cut(inputs, out_dir) if inputs.get("action") == "cut" else self._find(inputs, out_dir)
        except (KeyError, ValueError) as exc:
            return ToolResult(success=False, error=f"missing {exc}" if isinstance(exc, KeyError) else str(exc))
        except subprocess.CalledProcessError as exc:
            return ToolResult(success=False, error=f"{exc.cmd[0]}: {str(exc.stderr or '')[-400:]}")
        result.duration_seconds, result.cost_usd = round(time.time() - started, 2), 0.0
        return result

    # ------------------------------------------------------------------ steps

    def _find(self, inputs: dict[str, Any], out_dir: Path) -> ToolResult:
        """Matches carry times in the whole recording."""
        if inputs.get("transcript"):
            path = Path(inputs["transcript"])
        elif not inputs.get("recording"):
            raise ValueError("find needs a recording or a transcript")
        else:
            start = inputs.get("start")
            window = None if start is None else (max(0.0, start - 2 * AROUND), start + 2 * AROUND)
            key = hashlib.sha256(json.dumps([str(inputs["recording"]), window, inputs.get("search_model", "tiny")]).encode()).hexdigest()[:12]
            path = out_dir / f"words-{key}.json"
            if not path.is_file():
                words = self._listen(inputs, window, inputs.get("search_model", "tiny"), out_dir)[0]
                path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
        matches = find_words(read_transcript(path), inputs["quote"])
        good = bool(matches) and matches[0]["score"] >= MIN_SCORE
        return ToolResult(success=good, error=None if good else "these words are not in this recording; see data.matches for the closest",
                          data={"matches": matches, "transcript": str(path)}, artifacts=[str(path)])

    def _cut(self, inputs: dict[str, Any], out_dir: Path) -> ToolResult:
        import numpy as np

        from lib.sound_design import SR, _level, _read

        aid, quote, record = str(inputs["asset_id"]), " ".join(inputs["quote"].split()), dict(inputs.get("record") or {})
        rough = inputs.get("start")
        if rough is None:
            found = self._find(inputs, out_dir)
            if not found.success:
                return found
            rough = found.data["matches"][0]["start"]
        model = inputs.get("model", "small")
        said, source, offset = self._listen(inputs, (max(0.0, rough - AROUND), rough + AROUND + 12), model, out_dir)
        match = next(iter(find_words(said, quote, 1)), None)
        if not match or match["score"] < MIN_SCORE:
            return ToolResult(success=False, error=f"these words are not near {rough:.0f} s; the closest is {match and match['text']!r}", data={"matches": [match] if match else []})
        if inputs.get("end") is not None:
            match = {**match, "end": float(inputs["end"])}
        info, first, last = probe(source), match["first"], match["last"]
        sound, base = self._sound(source, max(0.0, match["start"] - offset - 3), match["end"] - match["start"] + 6)
        local = lambda t: t - offset - base
        a, b = quiet_points(sound, local(said[first - 1]["end"]) if first else 0.0, local(match["start"]), local(match["end"]),
                            local(max(said[last + 1]["start"], match["end"])) if last + 1 < len(said) else len(sound) / SR)
        a, seconds = float(a + base), float(b - a)  # in the file
        tones = [(w["start"] - offset - a, w["end"] - offset - a) for w in said[first:last + 1]
                 if re.sub(r"\W", "", w["word"].lower()) in {re.sub(r"\W", "", x.lower()) for x in inputs.get("bleep") or []}]
        out = out_dir / f"{aid}.{'mp4' if info.get('width') else 'm4a'}"
        self._write_clip(source, a, seconds, out, info, inputs.get("crop"))
        heard = self._hear(out, model, out_dir / "raw", inputs.get("language", "en"))  # the finished clip, before any word is covered
        if not heard:
            raise ValueError("no speech is heard in the clip")
        if tones:
            self._bleep(out, tones)
        made, text = probe(out), " ".join(w["word"] for w in heard)
        url = str(inputs["recording"]) if str(inputs["recording"]).startswith("http") else str(record.pop("file_url", ""))
        asset = {
            **record, "asset_id": aid, "id": aid, "asset_type": "spoken_clip", "type": "spoken_clip", "path": str(out), "provider_id": self.name, "source_tool": self.name,
            "runtime": "local", "source_type": "sourced", "file_url": url, "quote": quote, "heard": text, "words": time_words(quote, heard),
            "before": record.get("before") or match["before"], "after": record.get("after") or match["after"],
            "context_source": "transcript" if record.get("before") and record.get("after") else "speech recognition",
            "cut_from": [round(a + offset, 2), round(a + offset + seconds, 2)],
            "duration_seconds": round(made["duration"], 3), "has_audio": made["has_audio"], "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sha256": sha256_of(out), "cost_estimate_usd": 0.0, "actual_cost_usd": 0.0,
            "warnings": context_warnings(quote, match["before"], match["after"]) + wording_differences(quote, text),
        }
        asset["title"] = title(asset)
        asset["rights_status"] = "fair_use" if rights(asset) == "fair_use" else rights_class(str(asset.get("license") or ""))
        if made.get("width"):
            asset |= {"width": made["width"], "height": made["height"]}
        else:
            loud = np.convolve(10 ** (_level(_read(out, 1)) / 20), np.ones(7) / 7, "same")
            at = np.arange(0, len(loud) / 100, 1 / LEVELS_PER_SECOND)
            asset["levels"] = [round(float(x), 2) for x in np.clip(np.interp(at, np.arange(len(loud)) / 100, loud) / max(np.percentile(loud, 97), 1e-6), 0, 1)]
        return ToolResult(success=True, data={"asset": asset, "problems": clip_problems(asset)}, artifacts=[str(out)])

    # ------------------------------------------------------------------ helpers

    def _listen(self, inputs: dict[str, Any], window: tuple[float, float] | None, model: str, out_dir: Path) -> tuple[list[dict[str, Any]], Path, float]:
        """(words with times in the recording, the file they are in, where that file starts in the recording)."""
        source, offset = self._open(str(inputs["recording"]), window, out_dir / "raw")
        a = max(0.0, window[0] - offset) if window else 0.0
        part = out_dir / "raw" / f"listen-{hashlib.sha256(f'{source}|{window}'.encode()).hexdigest()[:12]}.wav"
        if not part.is_file():
            limit = ["-t", f"{window[1] - window[0]:.3f}"] if window else []
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-i", str(source), *limit, "-vn", "-ac", "1", "-ar", "16000", str(part)],
                           capture_output=True, text=True, timeout=1800, check=True)
        words = self._hear(part, model, out_dir / "raw", inputs.get("language", "en"))
        return [{**w, "start": round(w["start"] + a + offset, 3), "end": round(w["end"] + a + offset, 3)} for w in words], source, offset

    def _hear(self, path: Path, model: str, work: Path, language: str) -> list[dict[str, Any]]:
        from tools.analysis.transcriber import Transcriber

        try:
            result = Transcriber().execute({"input_path": str(path), "model_size": model, "language": language, "output_dir": str(work)})
        except Exception as exc:  # the first use downloads the model
            raise ValueError(f"the speech model {model!r} did not start: {type(exc).__name__}: {str(exc)[:300]}") from exc
        if not result.success:
            raise ValueError(result.error)
        return [{"word": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in result.data["word_timestamps"] if w["word"].strip()]

    @staticmethod
    def _sound(source: Path, start: float, seconds: float) -> tuple[Any, float]:
        import numpy as np

        from lib.sound_design import SR

        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{seconds:.3f}", "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                             capture_output=True, timeout=300, check=True).stdout
        return np.frombuffer(raw, np.float32).reshape(-1, 1), start

    @staticmethod
    def _write_clip(source: Path, start: float, seconds: float, out: Path, info: dict[str, Any], crop: list[float] | None) -> None:
        sound = f"afade=t=in:d=0.03,afade=t=out:st={max(0.0, seconds - 0.08):.3f}:d=0.08"
        steps = [f"crop=iw*{crop[2]}:ih*{crop[3]}:iw*{crop[0]}:ih*{crop[1]}"] if crop else []
        steps += ["yadif=deint=interlaced", "scale=iw*sar:ih", "scale='min(iw,1920)':'min(ih,1920)':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos",
                  "setsar=1", "fps=30"]
        picture = ["-map", "0:v:0", "-vf", ",".join(steps), "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"] if info.get("width") else ["-vn"]
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{seconds:.3f}", "-map", "0:a:0", *picture, "-af", sound,
                        "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)], capture_output=True, text=True, timeout=600, check=True)

    @staticmethod
    def _bleep(path: Path, tones: list[tuple[float, float]]) -> None:
        """A quiet tone instead of a word; the picture is not touched."""
        during = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in tones)
        covered = path.with_name(f"{path.stem}-covered{path.suffix}")
        graph = f"[0:a]volume=0:enable='{during}'[v];sine=f=1000:r=48000,volume=0.12,volume=0:enable='not({during})'[t];[v][t]amix=2:duration=first:normalize=0[a]"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-filter_complex", graph, "-map", "0:v?", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                        "-movflags", "+faststart", str(covered)], capture_output=True, text=True, timeout=300, check=True)
        covered.replace(path)

    def _open(self, recording: str, window: tuple[float, float] | None, raw_dir: Path) -> tuple[Path, float]:
        """The recording as a file, and the time in the recording at which that file starts."""
        if not recording.startswith(("http://", "https://")):
            path = Path(recording)
            if not path.is_file():
                raise ValueError(f"no such file: {recording}")
            return path, 0.0
        rules, host = load_policy()["spoken"], outlet_from_url(recording)
        if any(host == h or host.endswith(f".{h}") for h in rules["refused_hosts"]):
            raise ValueError(f"{host} bars downloads: use the owner's own site, podcast feed or an official archive, or put the words on a card")
        path = urllib.parse.urlparse(recording).path
        if not path.endswith(".m3u8"):
            suffix = Path(path).suffix if len(Path(path).suffix) in (4, 5) else ".media"
            dest = raw_dir / f"{hashlib.sha256(recording.encode()).hexdigest()[:16]}{suffix}"
            if not dest.is_file():
                self._download([recording], dest, int(rules["max_download_mb"]) * 1024 * 1024)
            return dest, 0.0
        if window is None:
            raise ValueError("start: say about where in the stream the words are, or give a transcript")
        url, playlist = recording, self._text(recording)
        if "#EXT-X-STREAM-INF" in playlist:
            if re.search(r"#EXT-X-MEDIA:[^\n]*TYPE=AUDIO[^\n]*URI=", playlist):
                raise ValueError("this stream keeps its sound in a separate file, which is not supported; use another copy of the recording")
            versions = re.findall(r"#EXT-X-STREAM-INF:([^\n]*)\n+([^#\n]+)", playlist.replace("\r", ""))
            size = lambda v: (int((re.search(r"RESOLUTION=\d+x(\d+)", v[0]) or [0, 0])[1]), int((re.search(r"BANDWIDTH=(\d+)", v[0]) or [0, 0])[1]))
            url = urllib.parse.urljoin(url, max((v for v in versions if size(v)[0] <= 1080), key=size)[1].strip())
            playlist = self._text(url)
        parts, first = stream_parts(playlist, url, *window)
        dest = raw_dir / f"{hashlib.sha256('|'.join(parts).encode()).hexdigest()[:16]}.ts"
        if not dest.is_file():
            self._download(parts, dest, int(rules["max_download_mb"]) * 1024 * 1024)
        return dest, first

    @staticmethod
    def _text(url: str) -> str:
        import requests

        r = requests.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
        if not r.ok:
            raise ValueError(f"{outlet_from_url(url)}: HTTP {r.status_code}")
        return r.text

    @staticmethod
    def _download(urls: list[str], dest: Path, max_bytes: int) -> None:
        """One file from one or more pieces, within the size and time limits."""
        import requests

        part, size, deadline = dest.with_name(dest.name + ".part"), 0, time.time() + DOWNLOAD_SECONDS
        try:
            with open(part, "wb") as f:
                for url in urls:
                    with requests.get(url, stream=True, timeout=30, headers={"User-Agent": USER_AGENT}) as r:
                        if not r.ok:
                            raise ValueError(f"{outlet_from_url(url)}: HTTP {r.status_code}")
                        for chunk in r.iter_content(chunk_size=1 << 19):
                            size += len(chunk)
                            if size > max_bytes or time.time() > deadline:
                                raise ValueError("the recording is too large" if size > max_bytes else "the download is too slow")
                            f.write(chunk)
            part.rename(dest)
        except requests.RequestException as exc:
            raise ValueError(f"{outlet_from_url(urls[0])}: {type(exc).__name__}") from exc
        finally:
            part.unlink(missing_ok=True)
