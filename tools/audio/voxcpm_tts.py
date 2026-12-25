"""Narration on this machine with VoxCPM2: free, Apache-2.0, reads a whole passage in a natural voice described in words."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool, Determinism, ExecutionMode, ResourceProfile, RetryPolicy, ToolResult, ToolRuntime, ToolStability, ToolStatus, ToolTier,
)

MODEL = "openbmb/VoxCPM2"


class VoxCPMTTS(BaseTool):
    name = "voxcpm_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts_mandarin"  # not "tts": the selector must never give it an English script
    provider = "voxcpm_local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:voxcpm", "cmd:ffmpeg"]
    install_instructions = (
        "pip install voxcpm (Python 3.10 to 3.13, best in its own environment). The first call downloads 5 GB from Hugging Face; "
        "VOXCPM_MODEL can name a folder that already holds the model."
    )
    capabilities = ["text_to_speech", "offline_generation", "voice_design"]
    supports = {"voice_cloning": True, "multilingual": True, "offline": True, "native_audio": True, "languages": ["zh"]}
    best_for = ["calm Mandarin documentary narration (lib/localized_version.py)"]
    not_good_for = ["copying a real person's voice without their permission"]
    fallback_tools = ["qwen3_tts", "kokoro_zh_tts"]
    input_schema = {
        "type": "object",
        "required": ["text", "output_path"],
        "properties": {
            "text": {"type": "string"},
            "output_path": {"type": "string", "description": "A .wav file."},
            "pronunciations": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Respellings for this script only, {written: said}. config/pronunciation.yaml is always applied."},
            "voice": {"type": "string", "description": "A new voice in words, in Chinese: age, register, manner, pace. For the first passage only."},
            "reference_path": {"type": "string", "description": "An earlier recording made with `voice`, so that later passages keep the same narrator. Leave `voice` out then."},
            "pace": {"type": "number", "minimum": 0.8, "maximum": 1.1, "default": 1.0, "description": "Below 1 slows the finished recording without changing its pitch. The model hurries; 0.9 suits a documentary."},
            "seed": {"type": "integer", "default": 7, "description": "Another seed gives another take."},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=4, ram_mb=8000, vram_mb=0, disk_mb=5000, network_required=False)
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = ["text", "voice", "reference_path", "pace", "seed", "pronunciations"]
    side_effects = ["writes a WAV file to output_path"]
    user_visible_verification = ["Listen for wrong readings and for a voice that changes between passages"]
    _model: Any = None

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if importlib.util.find_spec("voxcpm") else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() is not ToolStatus.AVAILABLE:
            return ToolResult(success=False, error=f"{self.name} is not set up. {self.install_instructions}")
        import soundfile as sf
        import torch

        from lib.pronunciation import spoken

        started, seed = time.time(), int(inputs.get("seed", 7))
        reference = inputs.get("reference_path")
        if reference and not Path(reference).is_file():
            return ToolResult(success=False, error=f"reference_path: {reference} does not exist")
        try:
            if not hasattr(torch.jit, "script"):  # voxcpm still uses it as a speed-up; the newest torch has dropped it
                torch.jit.script = lambda fn=None, *_, **__: fn
            if VoxCPMTTS._model is None:
                from voxcpm import VoxCPM

                VoxCPMTTS._model = VoxCPM.from_pretrained(os.environ.get("VOXCPM_MODEL") or MODEL, load_denoiser=False, optimize=False)
            torch.manual_seed(seed)
            said, names = spoken(str(inputs["text"]), "chinese", inputs.get("pronunciations"))
            text = f"({inputs['voice']})" if inputs.get("voice") else ""
            wave = VoxCPMTTS._model.generate(
                text=text + said, cfg_value=2.0, inference_timesteps=10, **({"reference_wav_path": str(reference)} if reference else {}))
        except Exception as exc:
            return ToolResult(success=False, error=f"VoxCPM2 failed: {exc}")
        rate = VoxCPMTTS._model.tts_model.sample_rate
        out = Path(inputs["output_path"])
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), wave, rate)
        pace = float(inputs.get("pace") or 1.0)
        if pace != 1.0:
            paced = out.with_name(out.stem + "-paced.wav")
            done = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-af", f"atempo={pace}", str(paced)], capture_output=True, text=True)
            if done.returncode:
                return ToolResult(success=False, error=f"ffmpeg could not change the pace: {done.stderr[-300:]}")
            paced.replace(out)
        return ToolResult(success=True, data={"provider": self.provider, "output": str(out), "audio_duration_seconds": round(len(wave) / rate / pace, 2), "pronunciations": names},
                          artifacts=[str(out)], seed=seed, model=MODEL, duration_seconds=round(time.time() - started, 2))
