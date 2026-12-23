"""Script/storyboard provider interfaces and local implementations."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from etc_video.schemas import AspectRatio, Language, OllamaConfig, Storyboard


class ScriptProvider(ABC):
    name: str

    @abstractmethod
    def load_or_generate(
        self,
        *,
        topic: str | None,
        input_path: Path | None,
        language: Language,
        aspect_ratios: list[AspectRatio],
        job_id: str | None,
        brand: str,
    ) -> Storyboard:
        """Return a validated Storyboard object."""


class JsonFileScriptProvider(ScriptProvider):
    name = "json_file"

    def load_or_generate(
        self,
        *,
        topic: str | None,
        input_path: Path | None,
        language: Language,
        aspect_ratios: list[AspectRatio],
        job_id: str | None,
        brand: str,
    ) -> Storyboard:
        if input_path is None:
            raise ValueError("json_file script provider requires --input path to a JSON file")
        data = json.loads(input_path.read_text(encoding="utf-8"))
        if job_id:
            data["job_id"] = job_id
        if language:
            data.setdefault("language", language)
        if aspect_ratios:
            data["aspect_ratios"] = list(aspect_ratios)
        if brand:
            data.setdefault("brand", brand)
        return Storyboard.model_validate(data)


class OllamaScriptProvider(ScriptProvider):
    """Generates a schema-validated Storyboard from a local Ollama server (no paid APIs)."""

    name = "ollama"

    def __init__(self, config: OllamaConfig) -> None:
        self.config = config

    def load_or_generate(
        self,
        *,
        topic: str | None,
        input_path: Path | None,
        language: Language,
        aspect_ratios: list[AspectRatio],
        job_id: str | None,
        brand: str,
    ) -> Storyboard:
        if not topic:
            raise ValueError("ollama script provider requires --topic")
        resolved_job_id = job_id or _slugify(topic)
        prompt = _build_prompt(topic=topic, language=language, brand=brand, job_id=resolved_job_id)

        raw = self._call_ollama(prompt)
        try:
            payload = _extract_json(raw)
            payload["job_id"] = resolved_job_id
            payload["language"] = language
            payload["aspect_ratios"] = list(aspect_ratios)
            payload["brand"] = brand
            return Storyboard.model_validate(payload)
        except Exception as exc:
            # One guided repair retry against local Ollama
            repair_prompt = (
                f"Fix the following JSON so it strictly matches this schema error: {exc}\n"
                f"Return ONLY valid JSON.\n\nOriginal:\n{raw}"
            )
            repaired = self._call_ollama(repair_prompt)
            payload = _extract_json(repaired)
            payload["job_id"] = resolved_job_id
            payload["language"] = language
            payload["aspect_ratios"] = list(aspect_ratios)
            payload["brand"] = brand
            return Storyboard.model_validate(payload)

    def _call_ollama(self, prompt: str) -> str:
        url = f"{self.config.base_url.rstrip('/')}/api/generate"
        body: dict[str, Any] = {
            "model": self.config.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach local Ollama server at {self.config.base_url}. "
                "Start Ollama (`ollama serve`) and ensure the model is pulled."
            ) from exc
        response_text = data.get("response", "")
        if not isinstance(response_text, str) or not response_text.strip():
            raise RuntimeError("Ollama returned an empty response")
        return response_text


def _build_prompt(*, topic: str, language: Language, brand: str, job_id: str) -> str:
    lang_label = "Hindi (Devanagari script)" if language == "hi" else "English"
    return (
        f"You are an educational video scriptwriter for {brand}.\n"
        f"Write a concise 4-scene animated lesson storyboard about: {topic}\n"
        f"Narration and on_screen_text MUST be in {lang_label}.\n"
        "visual_prompt MUST be in descriptive English suitable for a text-to-video model.\n"
        "Return ONLY JSON matching this exact shape:\n"
        "{\n"
        f'  "job_id": "{job_id}",\n'
        '  "title": "Lesson title",\n'
        '  "subject": "Math/Science/etc",\n'
        f'  "language": "{language}",\n'
        '  "scenes": [\n'
        "    {\n"
        '      "id": "scene_01",\n'
        '      "narration_text": "Spoken line for the scene",\n'
        '      "on_screen_text": "Short headline (3-7 words)",\n'
        '      "formula_or_bullets": ["Optional short bullet or formula"],\n'
        '      "visual_prompt": "Cinematic educational animation description",\n'
        '      "visual_mode": "ai_video",\n'
        '      "target_duration_s": 5.0,\n'
        '      "transition": "fade"\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in LLM output")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object")
    return parsed


def _slugify(value: str) -> str:
    out = "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")
    while "__" in out:
        out = out.replace("__", "_")
    return out[:48] or "lesson"
