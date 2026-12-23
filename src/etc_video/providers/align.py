"""Local timestamp alignment providers for English and Hindi captions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from etc_video.schemas import Language, WhisperConfig, WordTimestamp


class AlignProvider(ABC):
    name: str

    @abstractmethod
    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: Language,
        duration_s: float,
    ) -> list[WordTimestamp]:
        """Return monotonically ordered word timestamps spanning [0, duration_s]."""


class HeuristicAlignProvider(AlignProvider):
    """Distributes narration words across the audio duration weighted by word length."""

    name = "heuristic"

    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: Language,
        duration_s: float,
    ) -> list[WordTimestamp]:
        words = [w for w in text.strip().split() if w]
        if not words or duration_s <= 0:
            return []

        # Keep small lead-in and tail padding so captions feel natural
        lead = min(0.08, duration_s * 0.05)
        usable = max(0.1, duration_s - lead - min(0.12, duration_s * 0.05))
        weights = [
            max(1, len(w)) + (2 if w.endswith((",", ".", "!", "?", "।")) else 0) for w in words
        ]
        total_weight = float(sum(weights))

        result: list[WordTimestamp] = []
        cursor = lead
        for idx, (word, weight) in enumerate(zip(words, weights, strict=True)):
            span = usable * (weight / total_weight)
            end = lead + usable if idx == len(words) - 1 else min(duration_s, cursor + span)
            result.append(WordTimestamp(word=word, start_s=round(cursor, 3), end_s=round(end, 3)))
            cursor = end
        return result


class FasterWhisperAlignProvider(AlignProvider):
    """Local CTranslate2 faster-whisper aligner supporting English and Hindi."""

    name = "faster_whisper"

    def __init__(self, config: WhisperConfig) -> None:
        self.config = config
        self._model = None

    def _get_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise RuntimeError(
                    "faster_whisper aligner requires optional package. "
                    "Install with: pip install '.[whisper]'"
                ) from exc
            self._model = WhisperModel(
                self.config.model_size,
                device=self.config.device,
                compute_type=self.config.compute_type,
            )
        return self._model

    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: Language,
        duration_s: float,
    ) -> list[WordTimestamp]:
        model = self._get_model()
        segments, _ = model.transcribe(
            str(audio_path),
            language=language,
            word_timestamps=True,
            initial_prompt=text,
        )
        words: list[WordTimestamp] = []
        for seg in segments:
            for item in seg.words or []:
                token = item.word.strip()
                if not token:
                    continue
                start_s = max(0.0, min(duration_s, float(item.start)))
                end_s = max(start_s, min(duration_s, float(item.end)))
                words.append(
                    WordTimestamp(word=token, start_s=round(start_s, 3), end_s=round(end_s, 3))
                )
        if not words:
            return HeuristicAlignProvider().align(
                audio_path=audio_path, text=text, language=language, duration_s=duration_s
            )
        return words
