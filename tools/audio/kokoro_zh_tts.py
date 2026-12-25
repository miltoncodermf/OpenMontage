"""Mandarin narration on this machine with Kokoro v1.1-zh: free, no key, no network after the model is downloaded."""

from __future__ import annotations

import importlib.util
import os
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool, Determinism, ExecutionMode, ResourceProfile, RetryPolicy, ToolResult, ToolRuntime, ToolStability, ToolStatus, ToolTier,
)

VOCAB = Path(__file__).with_name("data") / "kokoro_v1_1_zh_vocab.json"  # from hexgrad/Kokoro-82M-v1.1-zh, Apache-2.0
MODEL, VOICES = "kokoro-v1.1-zh.onnx", "voices-v1.1-zh.bin"


def model_dir() -> Path:
    return Path(os.environ.get("KOKORO_ZH_DIR") or Path.home() / ".cache/openmontage/kokoro-zh")


class KokoroZhTTS(BaseTool):
    name = "kokoro_zh_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts_mandarin"  # not "tts": the selector must never give it an English script
    provider = "kokoro_zh"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:kokoro_onnx", "python:misaki", "python:jieba"]
    install_instructions = (
        "pip install kokoro-onnx 'misaki[zh]>=0.9'. Put kokoro-v1.1-zh.onnx and voices-v1.1-zh.bin from "
        "https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1 (380 MB) in ~/.cache/openmontage/kokoro-zh "
        "or in the folder named by KOKORO_ZH_DIR."
    )
    capabilities = ["text_to_speech", "offline_generation"]
    supports = {"voice_cloning": False, "multilingual": False, "offline": True, "native_audio": True, "languages": ["zh"]}
    best_for = ["Mandarin narration for the Chinese version of a video (lib/localized_version.py)"]
    not_good_for = ["English narration", "the owner's own voice"]
    input_schema = {
        "type": "object",
        "required": ["text", "output_path"],
        "properties": {
            "text": {"type": "string", "description": "Chinese text. Digits are read in Mandarin."},
            "output_path": {"type": "string", "description": "A .wav file."},
            "voice": {"type": "string", "default": "zm_010", "description": "zm_... is male, zf_... female; 100 voices."},
            "speed": {"type": "number", "default": 1.0, "minimum": 0.7, "maximum": 1.4},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1500, vram_mb=0, disk_mb=400, network_required=False)
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = ["text", "voice", "speed"]
    side_effects = ["writes a WAV file to output_path"]
    user_visible_verification = ["Listen for wrong readings of names and numbers"]
    _loaded: tuple[Any, Any] | None = None

    def get_status(self) -> ToolStatus:
        ready = all(importlib.util.find_spec(m) for m in ("kokoro_onnx", "misaki", "jieba")) and all((model_dir() / f).is_file() for f in (MODEL, VOICES))
        return ToolStatus.AVAILABLE if ready else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() is not ToolStatus.AVAILABLE:
            return ToolResult(success=False, error=f"{self.name} is not set up. {self.install_instructions}")
        started = time.time()
        try:
            import soundfile as sf

            from lib.pronunciation import spoken

            if KokoroZhTTS._loaded is None:
                from kokoro_onnx import Kokoro
                from misaki import zh

                KokoroZhTTS._loaded = (Kokoro(str(model_dir() / MODEL), str(model_dir() / VOICES), vocab_config=str(VOCAB)), zh.ZHG2P(version="1.1"))
            speaker, reader = KokoroZhTTS._loaded
            sounds, _ = reader(spoken(inputs["text"], "chinese")[0])
            audio, rate = speaker.create(sounds, voice=inputs.get("voice") or "zm_010", speed=float(inputs.get("speed") or 1.0), is_phonemes=True)
            out = Path(inputs["output_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(out), audio, rate)
        except Exception as exc:  # noqa: BLE001 - reported to the agent
            return ToolResult(success=False, error=f"Mandarin speech failed: {exc}")
        return ToolResult(success=True, data={"output": str(out), "voice": inputs.get("voice") or "zm_010", "duration_seconds": round(len(audio) / rate, 3)},
                          artifacts=[str(out)], cost_usd=0.0, duration_seconds=round(time.time() - started, 2))
