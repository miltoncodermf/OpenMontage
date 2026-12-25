"""Narration on this machine with Qwen3-TTS: free, Apache-2.0, and it follows directions about feeling, pace and pauses."""

from __future__ import annotations

import importlib.util
import os
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool, Determinism, ExecutionMode, ResourceProfile, RetryPolicy, ToolResult, ToolRuntime, ToolStability, ToolStatus, ToolTier,
)

MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"  # the 0.6B model does not follow directions
SPEAKERS = ("Uncle_Fu", "Dylan", "Vivian", "Serena", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee")


class Qwen3TTS(BaseTool):
    name = "qwen3_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts_mandarin"  # not "tts": the selector must never give it an English script
    provider = "qwen3_local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:qwen_tts"]
    install_instructions = (
        "pip install qwen-tts (Python 3.12 or 3.13, best in its own environment). The first call downloads 4.5 GB from Hugging Face; "
        "QWEN3_TTS_MODEL can name a folder that already holds the model."
    )
    capabilities = ["text_to_speech", "offline_generation", "directed_delivery"]
    supports = {"voice_cloning": False, "multilingual": True, "offline": True, "native_audio": True, "languages": ["zh"]}
    best_for = ["Mandarin narration with feeling and changes of pace (lib/localized_version.py)"]
    not_good_for = ["the owner's own voice"]
    fallback_tools = ["kokoro_zh_tts"]
    input_schema = {
        "type": "object",
        "required": ["text", "output_path"],
        "properties": {
            "text": {"type": "string"},
            "output_path": {"type": "string", "description": "A .wav file."},
            "instruct": {"type": "string", "description": "How to say it, in Chinese: feeling, pace, where to pause, which words weigh more."},
            "speaker": {"type": "string", "enum": list(SPEAKERS), "default": "Uncle_Fu", "description": "Uncle_Fu: warm, low, older man. Dylan: young man. Vivian, Serena: young women."},
            "seed": {"type": "integer", "default": 7, "description": "Another seed gives another take."},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=4, ram_mb=7000, vram_mb=0, disk_mb=4600, network_required=False)
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = ["text", "instruct", "speaker", "seed"]
    side_effects = ["writes a WAV file to output_path"]
    user_visible_verification = ["Listen for wrong tones, names and numbers, and whether the feeling fits the line"]
    _model: Any = None

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if importlib.util.find_spec("qwen_tts") else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() is not ToolStatus.AVAILABLE:
            return ToolResult(success=False, error=f"{self.name} is not set up. {self.install_instructions}")
        import soundfile as sf
        import torch

        from lib.pronunciation import spoken

        started, seed = time.time(), int(inputs.get("seed", 7))
        speaker = inputs.get("speaker") or "Uncle_Fu"
        if speaker not in SPEAKERS:
            return ToolResult(success=False, error=f"speaker: one of {', '.join(SPEAKERS)}")
        try:
            if Qwen3TTS._model is None:
                from qwen_tts import Qwen3TTSModel

                Qwen3TTS._model = Qwen3TTSModel.from_pretrained(os.environ.get("QWEN3_TTS_MODEL") or MODEL, device_map="cuda:0" if torch.cuda.is_available() else "cpu", dtype=torch.bfloat16)
            torch.manual_seed(seed)
            text, _ = spoken(str(inputs["text"]), "chinese")
            waves, rate = Qwen3TTS._model.generate_custom_voice(
                text=text, language="Chinese", speaker=speaker, instruct=inputs.get("instruct") or "", max_new_tokens=200 + 12 * len(text))
        except Exception as exc:
            return ToolResult(success=False, error=f"Qwen3-TTS failed: {exc}")
        out = Path(inputs["output_path"])
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), waves[0], rate)
        return ToolResult(success=True, data={"provider": self.provider, "speaker": speaker, "output": str(out), "audio_duration_seconds": round(len(waves[0]) / rate, 2)},
                          artifacts=[str(out)], seed=seed, model=MODEL, duration_seconds=round(time.time() - started, 2))
