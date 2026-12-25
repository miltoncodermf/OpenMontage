"""Apple Silicon MLX Text-to-Speech provider with dynamic sample rate and fallback."""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
from lib.heavy_lock import heavy_if
from pathlib import Path
from typing import Any, Optional

import numpy as np
import soundfile as sf

from lib.pronunciation import spoken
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

logger = logging.getLogger(__name__)


class MlxTTSProvider(BaseTool):
    name = "mlx_tts"
    version = "1.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "mlx"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []
    agent_skills = ["text-to-speech"]

    capabilities = [
        "text_to_speech",
        "offline_generation",
        "apple_silicon_mlx",
        "dynamic_sample_rate",
        "word_timestamps",
    ]

    supports = {
        "voice_cloning": False,
        "multilingual": True,
        "offline": True,
        "native_audio": True,
        "mlx": True,
    }

    best_for = [
        "high-naturalness local narration on Apple Silicon Mac",
        "offline voiceover with zero API costs",
        "precise word-timestamp alignment",
    ]

    input_schema = {
        "type": "object",
        "required": ["text"],
        "properties": {
            "text": {
                "type": "string",
                "description": "Text to synthesize into speech",
            },
            "voice": {
                "type": "string",
                "default": "af_heart",
                "description": "Voice identifier (e.g. af_heart, af_bella, am_adam)",
            },
            "speed": {
                "type": "number",
                "default": 1.0,
                "description": "Speech speed multiplier",
            },
            "output_path": {
                "type": "string",
                "description": "Target WAV file path",
            },
            "allow_fallback": {
                "type": "boolean",
                "default": True,
                "description": "Whether to allow fallback to Piper TTS if Kokoro MLX fails",
            },
            "pronunciations": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Respellings for this script only, {written: said}. config/pronunciation.yaml is always applied."},
            "voice_profile": {
                "type": "string",
                "description": "Path to a locked voice_profile.json (topic-tutorial presenter voice). Synthesis is "
                               "seeded (reproducible to float32 jitter) and polished with the profile's fixed chain; no Piper fallback is used.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=1024, vram_mb=0, disk_mb=350, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, backoff_seconds=1.0)
    idempotency_key_fields = ["text", "voice", "speed", "pronunciations"]
    side_effects = ["writes WAV audio to output_path"]
    user_visible_verification = [
        "Listen to generated audio for clarity, natural prosody, and absence of clipping",
        "Verify dynamic sample rate matches audio container metadata",
    ]

    def __init__(self) -> None:
        super().__init__()
        self._kokoro_instance = None

    def get_status(self) -> ToolStatus:
        """Return AVAILABLE if KokoroTTS is importable, DEGRADED if only Piper is present."""
        try:
            from kokoro_mlx import KokoroTTS  # noqa: F401
            return ToolStatus.AVAILABLE
        except Exception:
            pass
        if shutil.which("piper"):
            return ToolStatus.DEGRADED
        return ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def _get_kokoro(self):
        if self._kokoro_instance is None:
            from kokoro_mlx import KokoroTTS
            self._kokoro_instance = KokoroTTS.from_pretrained()
        return self._kokoro_instance

    def release_memory(self) -> None:
        """Release MLX model weights and clear Apple Silicon Metal cache."""
        self._kokoro_instance = None
        try:
            import mlx.core as mx
            if hasattr(mx, "clear_cache"):
                mx.clear_cache()
            elif hasattr(mx, "metal") and hasattr(mx.metal, "clear_cache"):
                mx.metal.clear_cache()
        except Exception:
            pass

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        text = str(inputs.get("text", "")).strip()
        # Batches longer than ~30 s of speech (~450 chars) take the host-wide heavy lock (spec §5.7/§9).
        heavy = len(text) > 450
        if inputs.get("voice_profile"):
            try:
                import json as _j

                heavy = heavy or _j.loads(Path(inputs["voice_profile"]).read_text(encoding="utf-8")).get("engine") == "chatterbox"
            except (OSError, ValueError):
                pass
        with heavy_if(heavy, "mlx_tts:batch"):
            return self._execute(inputs)

    def _execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        text = str(inputs.get("text", "")).strip()
        if not text:
            return ToolResult(success=False, error="Text input cannot be empty")

        if inputs.get("voice_profile"):
            return self._execute_voice_profile(inputs, text, started)

        voice = str(inputs.get("voice", "af_heart"))
        speed = float(inputs.get("speed", 1.0))
        allow_fallback = bool(inputs.get("allow_fallback", True))
        output_path_str = inputs.get("output_path", "narration.wav")
        output_path = Path(output_path_str).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            kokoro = self._get_kokoro()
            said, names = spoken(text, "kokoro", inputs.get("pronunciations"))
            try:
                res = kokoro.generate(said, voice=voice, speed=speed)
            except TypeError:
                res = kokoro.generate(said, voice=voice)

            audio_data = np.asarray(res.audio, dtype=np.float32)
            if audio_data.size == 0:
                raise RuntimeError("KokoroTTS returned an empty audio array")

            sample_rate = int(getattr(res, "sample_rate", 24000))
            sf.write(str(output_path), audio_data, sample_rate)

            duration_s = round(len(audio_data) / float(sample_rate), 3)
            timestamps = self._build_word_timestamps(text, duration_s, audio_path=output_path)
            elapsed = round(time.time() - started, 2)

            return ToolResult(
                success=True,
                data={
                    "provider": "mlx",
                    "model": f"kokoro-mlx/{voice}",
                    "sample_rate": sample_rate,
                    "duration_s": duration_s,
                    "word_count": len(text.split()),
                    "timestamps": timestamps,
                    "pronunciations": names,
                    "output": str(output_path),
                    "format": "wav",
                },
                artifacts=[str(output_path)],
                duration_seconds=elapsed,
                cost_usd=0.0,
                model=voice,
            )
        except Exception as mlx_err:
            logger.warning("Kokoro MLX synthesis failed (%s); allow_fallback=%s", mlx_err, allow_fallback)
            if not allow_fallback:
                return ToolResult(
                    success=False,
                    error=f"Kokoro MLX synthesis failed and allow_fallback=False: {mlx_err}",
                )
            return self._fallback_piper(inputs, str(output_path), started, f"Kokoro MLX fallback ({mlx_err})")

    def _execute_voice_profile(self, inputs: dict[str, Any], text: str, started: float) -> ToolResult:
        """Deterministic synthesis from a locked voice_profile.json (spec D9, §5.6)."""
        import json as _json
        import tempfile

        from lib import voice_lab

        prof_path = Path(inputs["voice_profile"])
        if not prof_path.is_file():
            return ToolResult(success=False, error=f"voice_profile not found: {prof_path}")
        prof = _json.loads(prof_path.read_text(encoding="utf-8"))
        engine = prof.get("engine")
        if engine == "chatterbox":
            return self._execute_chatterbox_profile(inputs, text, started, prof_path, prof)
        if engine != "kokoro":
            return ToolResult(
                success=False,
                error=f"voice profile engine {engine!r} is not available in mlx_tts ('kokoro' and 'chatterbox' are wired). "
                      "Ask the owner before switching engines.",
            )
        output_path = Path(inputs.get("output_path", "narration.wav")).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            kokoro = self._get_kokoro()
            said, names = spoken(text, "kokoro", inputs.get("pronunciations"))
            res = voice_lab.kokoro_synthesize(kokoro, said, prof["recipe"], seed=prof.get("seed", 1234))
            audio = np.asarray(res.audio, dtype=np.float32)
            if audio.size == 0:
                raise RuntimeError("empty audio")
            sr = int(getattr(res, "sample_rate", 24000))
            with tempfile.TemporaryDirectory() as td:
                raw = Path(td) / "raw.wav"
                sf.write(str(raw), audio, sr)
                voice_lab.polish(raw, output_path)
        except Exception as exc:  # noqa: BLE001 — no silent fallback to another voice
            return ToolResult(success=False, error=f"voice-profile synthesis failed: {exc}")
        info = sf.info(str(output_path))
        duration_s = round(info.frames / float(info.samplerate), 3)
        return ToolResult(
            success=True,
            data={
                "provider": "mlx", "model": f"kokoro-mlx/{prof.get('candidate_id', 'profile')}",
                "sample_rate": int(info.samplerate), "duration_s": duration_s, "word_count": len(text.split()),
                "timestamps": self._build_word_timestamps(text, duration_s, audio_path=output_path),
                "output": str(output_path), "format": "wav", "voice_profile": str(prof_path), "pronunciations": names,
                "voice_profile_sha256": __import__("hashlib").sha256(prof_path.read_bytes()).hexdigest(),
            },
            artifacts=[str(output_path)], duration_seconds=round(time.time() - started, 2), cost_usd=0.0,
            model=prof.get("candidate_id"),
        )

    def _execute_chatterbox_profile(self, inputs: dict[str, Any], text: str, started: float, prof_path: Path, prof: dict[str, Any]) -> ToolResult:
        """Locked Chatterbox voice: per-sentence ASR-checked synthesis, speed factor, polish chain (no silent fallback)."""
        from lib import chatterbox_voice

        output_path = Path(inputs.get("output_path", "narration.wav")).resolve()
        try:
            rep = chatterbox_voice.synthesize_narration(prof_path, text, output_path, pronunciations=inputs.get("pronunciations"))
        except Exception as exc:  # noqa: BLE001 — never substitute another voice silently
            return ToolResult(success=False, error=f"chatterbox voice-profile synthesis failed (no fallback voice used): {exc}")
        info = sf.info(str(output_path))
        duration_s = round(info.frames / float(info.samplerate), 3)  # measured on the slowed, polished file
        return ToolResult(
            success=True,
            data={
                "provider": "mlx", "model": f"chatterbox/{prof.get('candidate_id', 'profile')}",
                "sample_rate": int(info.samplerate), "duration_s": duration_s, "word_count": len(text.split()),
                "timestamps": self._build_word_timestamps(text, duration_s, audio_path=output_path),
                "output": str(output_path), "format": "wav", "voice_profile": str(prof_path),
                "voice_profile_sha256": __import__("hashlib").sha256(prof_path.read_bytes()).hexdigest(),
                "speed": rep["speed"], "time_stretch": rep["time_stretch"], "synthesis": rep,
                **({"warning": rep["warning"]} if rep["warning"] else {}),
            },
            artifacts=[str(output_path)], duration_seconds=round(time.time() - started, 2), cost_usd=0.0,
            model=prof.get("candidate_id"),
        )

    def _fallback_piper(self, inputs: dict[str, Any], output_path: str, started: float, reason: str) -> ToolResult:
        from tools.audio.piper_tts import PiperTTS

        piper = PiperTTS()
        if piper.get_status() != ToolStatus.AVAILABLE:
            return ToolResult(
                success=False,
                error=f"Both Kokoro MLX and Piper fallback failed: {reason}. Piper status: unavailable",
            )

        piper_inputs = {
            "text": inputs.get("text", ""),
            "output_path": output_path,
            "speed": inputs.get("speed", 1.0),
        }
        res = piper.execute(piper_inputs)
        if not res.success:
            return ToolResult(success=False, error=f"Piper fallback execution failed: {res.error}")

        info = sf.info(output_path)
        sample_rate = int(info.samplerate)
        duration_s = round(float(info.duration), 3)
        timestamps = self._build_word_timestamps(str(inputs.get("text", "")), duration_s)
        elapsed = round(time.time() - started, 2)

        return ToolResult(
            success=True,
            data={
                "provider": "piper_fallback",
                "model": "piper/en_US-lessac-medium",
                "sample_rate": sample_rate,
                "duration_s": duration_s,
                "word_count": len(str(inputs.get("text", "")).split()),
                "timestamps": timestamps,
                "output": str(output_path),
                "format": "wav",
                "fallback_reason": reason,
            },
            artifacts=[str(output_path)],
            duration_seconds=elapsed,
            cost_usd=0.0,
            model="en_US-lessac-medium",
        )

    def _build_word_timestamps(
        self, text: str, total_duration_s: float, audio_path: Path | str | None = None
    ) -> list[dict[str, Any]]:
        """Compute word timestamps.

        Uses acoustic energy VAD alignment via AlignmentProvider when the synthesized audio
        file is available. Falls back to character-length proxy duration modeling when
        raw audio waveform is not provided.
        """
        if audio_path:
            p = Path(audio_path)
            if p.is_file():
                try:
                    from tools.audio.alignment_provider import AlignmentProvider
                    aligner = AlignmentProvider()
                    res = aligner.execute({"audio_path": str(p), "text": text})
                    if res.success and res.data.get("timestamps"):
                        return res.data["timestamps"]
                except Exception as align_err:
                    logger.debug("AlignmentProvider fallback: %s", align_err)

        words = text.split()
        if not words or total_duration_s <= 0:
            return []

        total_ms = total_duration_s * 1000.0
        weights: list[float] = []
        pause_weights: list[float] = []

        for idx, word in enumerate(words):
            clean = word.strip(".,!?:;\"'()-—")
            # Base heuristic weight: character proxy
            char_weight = max(1.5, float(len(clean)))
            # Add trailing pause weight for clause/sentence boundaries (except after the final word)
            pause_w = 0.0
            if idx < len(words) - 1:
                if word.endswith((".", "!", "?")):
                    pause_w = 4.5
                elif word.endswith((",", ";", ":", "—")):
                    pause_w = 2.2
            weights.append(char_weight)
            pause_weights.append(pause_w)

        total_units = sum(weights) + sum(pause_weights)
        ms_per_unit = total_ms / max(1.0, total_units)

        timestamps: list[dict[str, Any]] = []
        current_ms = 0.0

        for word, w_units, p_units in zip(words, weights, pause_weights):
            speak_ms = w_units * ms_per_unit
            gap_ms = p_units * ms_per_unit
            start_ms = round(current_ms, 1)
            end_ms = round(current_ms + speak_ms, 1)
            timestamps.append({
                "word": word,
                "startMs": start_ms,
                "endMs": end_ms,
            })
            current_ms += speak_ms + gap_ms

        if timestamps:
            timestamps[-1]["endMs"] = min(round(total_ms, 1), max(timestamps[-1]["startMs"] + 50.0, round(total_ms, 1)))

        return timestamps
