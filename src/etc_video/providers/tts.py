"""Local text-to-speech providers (English and Hindi, zero paid cloud APIs)."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from abc import ABC, abstractmethod
from pathlib import Path

from etc_video.schemas import Language, PiperConfig
from etc_video.utils.hashing import CommandError


class TTSProvider(ABC):
    name: str

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        language: Language,
        target_duration_s: float,
        out_path: Path,
    ) -> Path:
        """Write a mono PCM WAV file to out_path and return out_path."""


class SilenceStubTTSProvider(TTSProvider):
    """Generates a gentle low-level tone/silence WAV for CPU smoke tests and CI."""

    name = "silence_stub"

    def synthesize(
        self,
        *,
        text: str,
        language: Language,
        target_duration_s: float,
        out_path: Path,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        words = max(1, len(text.split()))
        # Estimate realistic speech duration (~2.4 wps for EN/HI), respect target minimum
        estimated = max(target_duration_s, round(words / 2.4, 2))
        sample_rate = 24000
        num_frames = int(estimated * sample_rate)

        with wave.open(str(out_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            # Soft ambient chime at start then near-silence so audio stream is valid & non-clipping
            frames = bytearray()
            for i in range(num_frames):
                if i < 3600:
                    env = math.sin(math.pi * i / 3600)
                    sample = int(900 * env * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
                else:
                    sample = 0
                frames.extend(struct.pack("<h", sample))
            wav_file.writeframes(bytes(frames))
        return out_path


class PiperTTSProvider(TTSProvider):
    """Runs local Piper ONNX TTS binary with English or Hindi voice models."""

    name = "piper"

    def __init__(self, config: PiperConfig) -> None:
        self.config = config

    def synthesize(
        self,
        *,
        text: str,
        language: Language,
        target_duration_s: float,
        out_path: Path,
    ) -> Path:
        binary = shutil.which(self.config.binary) or self.config.binary
        if not shutil.which(self.config.binary) and not Path(binary).exists():
            raise RuntimeError(
                f"Piper binary '{self.config.binary}' not found on PATH. "
                "Install piper-tts or switch providers.tts to 'silence_stub'."
            )
        model_path = self.config.models.get(language, "")
        if not model_path or not Path(model_path).exists():
            raise RuntimeError(
                f"Piper voice model for language '{language}' is missing or not configured "
                "(set piper.models."
                f"{language} in config/default.yaml)."
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [binary, "--model", model_path, "--output_file", str(out_path)],
            input=text,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise CommandError(
                f"Piper TTS failed ({proc.returncode}): {(proc.stderr or proc.stdout).strip()}"
            )
        return out_path


class MMSHindiTTSProvider(TTSProvider):
    """Optional local Hugging Face MMS-TTS provider for Hindi (facebook/mms-tts-hin)."""

    name = "mms_hindi"

    def __init__(self, model_id: str = "facebook/mms-tts-hin") -> None:
        self.model_id = model_id

    def synthesize(
        self,
        *,
        text: str,
        language: Language,
        target_duration_s: float,
        out_path: Path,
    ) -> Path:
        if language != "hi":
            raise ValueError("mms_hindi TTS provider only supports language='hi'")
        try:
            import torch
            from transformers import AutoTokenizer, VitsModel
        except ImportError as exc:
            raise RuntimeError(
                "mms_hindi requires optional GPU/ML dependencies. "
                "Install with: pip install '.[gpu]'"
            ) from exc

        tokenizer = AutoTokenizer.from_pretrained(self.model_id)
        model = VitsModel.from_pretrained(self.model_id)
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            waveform = model(**inputs).waveform[0].cpu().numpy()

        sample_rate = int(model.config.sampling_rate)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        clipped = [max(-1.0, min(1.0, float(v))) for v in waveform]
        pcm = b"".join(struct.pack("<h", int(v * 32767)) for v in clipped)
        with wave.open(str(out_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(pcm)
        return out_path
