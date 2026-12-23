"""Local scene visual providers: CPU procedural motion, ComfyUI, Diffusers Wan, and Manim."""

from __future__ import annotations

import json
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from etc_video.render.subtitles import write_scene_card_ass
from etc_video.schemas import BrandConfig, ComfyUIConfig, Language, Scene
from etc_video.utils.hashing import run_cmd


class VisualProvider(ABC):
    name: str

    @abstractmethod
    def generate(
        self,
        *,
        scene: Scene,
        language: Language,
        width: int,
        height: int,
        duration_s: float,
        fps: int,
        out_path: Path,
    ) -> Path:
        """Produce a silent MP4 clip at out_path matching the requested dimensions."""


class ProceduralCPUVisualProvider(VisualProvider):
    """Generates clean local animated slide/motion clips using Pillow + FFmpeg/libass.

    Text overlays (including Hindi Devanagari) are rendered via libass/HarfBuzz so
    conjuncts and matras shape correctly even when Pillow is built without libraqm.
    """

    name = "procedural_cpu"

    def __init__(self, brand: BrandConfig, fonts: dict[str, str]) -> None:
        self.brand = brand
        self.fonts = fonts

    def generate(
        self,
        *,
        scene: Scene,
        language: Language,
        width: int,
        height: int,
        duration_s: float,
        fps: int,
        out_path: Path,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        bg_path = out_path.with_suffix(".bg.png")
        ass_path = out_path.with_suffix(".card.ass")
        _create_gradient_backdrop(
            out_path=bg_path,
            width=width,
            height=height,
            color_top=self.brand.background_dark,
            color_bottom=self.brand.primary_color,
            accent=self.brand.accent_color,
            seed=scene.seed,
        )

        font_name = self.fonts.get(language) or self.fonts.get("en", "Noto Sans")
        write_scene_card_ass(
            out_path=ass_path,
            width=width,
            height=height,
            duration_s=duration_s,
            font_name=font_name,
            brand_name=self.brand.name if self.brand.watermark_enabled else "",
            headline=scene.on_screen_text,
            bullets=scene.formula_or_bullets,
        )

        # Gentle Ken Burns zoom + animated progress bar + HarfBuzz libass card overlay
        total_frames = max(1, int(round(duration_s * fps)))
        zoom_step = 0.0008
        safe_ass = _escape_ffmpeg_filter_path(ass_path)
        bar_h = max(8, height // 180)
        accent_hex = self.brand.accent_color.lstrip("#")
        vf = (
            f"zoompan=z='min(zoom+{zoom_step},1.08)':d={total_frames}"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps},"
            f"drawbox=x=0:y=ih-{bar_h}:w='iw*(t/{duration_s:.3f})':h={bar_h}"
            f":color=0x{accent_hex}@0.95:t=fill,"
            f"ass='{safe_ass}',"
            "format=yuv420p"
        )
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(bg_path),
                "-t",
                f"{duration_s:.3f}",
                "-vf",
                vf,
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-an",
                str(out_path),
            ]
        )
        bg_path.unlink(missing_ok=True)
        ass_path.unlink(missing_ok=True)
        return out_path


class ComfyUIVisualProvider(VisualProvider):
    """Submits a local ComfyUI workflow JSON (Wan 2.1 / LTX-Video / AnimateDiff) over HTTP."""

    name = "comfyui_http"

    def __init__(self, config: ComfyUIConfig) -> None:
        self.config = config

    def generate(
        self,
        *,
        scene: Scene,
        language: Language,
        width: int,
        height: int,
        duration_s: float,
        fps: int,
        out_path: Path,
    ) -> Path:
        if not self.config.workflow_path:
            raise RuntimeError(
                "comfyui_http provider requires comfyui.workflow_path pointing to an exported "
                "ComfyUI API workflow JSON containing {{PROMPT}}, {{NEGATIVE_PROMPT}}, "
                "{{WIDTH}}, {{HEIGHT}}, and {{SEED}} placeholders."
            )
        workflow_raw = Path(self.config.workflow_path).read_text(encoding="utf-8")
        workflow = _render_workflow_template(
            workflow_raw,
            prompt=scene.visual_prompt,
            negative_prompt=scene.negative_prompt,
            width=width,
            height=height,
            seed=scene.seed,
        )

        prompt_id = self._queue_prompt(workflow)
        video_meta = self._wait_for_video(prompt_id)
        self._download_output(video_meta, out_path)
        return out_path

    def _queue_prompt(self, workflow: dict[str, Any]) -> str:
        url = f"{self.config.base_url.rstrip('/')}/prompt"
        req = urllib.request.Request(
            url,
            data=json.dumps({"prompt": workflow}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach local ComfyUI server at {self.config.base_url}"
            ) from exc
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            raise RuntimeError(f"ComfyUI /prompt response missing prompt_id: {data}")
        return str(prompt_id)

    def _wait_for_video(self, prompt_id: str) -> dict[str, str]:
        deadline = time.monotonic() + self.config.timeout_s
        history_url = f"{self.config.base_url.rstrip('/')}/history/{prompt_id}"
        while time.monotonic() < deadline:
            with urllib.request.urlopen(history_url, timeout=30) as resp:
                history = json.loads(resp.read().decode("utf-8"))
            entry = history.get(prompt_id)
            if entry:
                outputs = entry.get("outputs", {})
                for node_out in outputs.values():
                    for key in ("gifs", "videos", "images"):
                        items = node_out.get(key) or []
                        if items:
                            first = items[0]
                            return {
                                "filename": str(first["filename"]),
                                "subfolder": str(first.get("subfolder", "")),
                                "type": str(first.get("type", "output")),
                            }
            time.sleep(2.0)
        raise TimeoutError(f"ComfyUI prompt {prompt_id} timed out after {self.config.timeout_s}s")

    def _download_output(self, meta: dict[str, str], out_path: Path) -> None:
        query = urllib.parse.urlencode(meta)
        url = f"{self.config.base_url.rstrip('/')}/view?{query}"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as resp:
            out_path.write_bytes(resp.read())


class DiffusersWanVisualProvider(VisualProvider):
    """Optional GPU provider using local Wan2.1-T2V-1.3B via Hugging Face Diffusers."""

    name = "wan21_1_3b"

    def __init__(self, model_id: str = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers") -> None:
        self.model_id = model_id
        self._pipe = None

    def _get_pipe(self):
        if self._pipe is None:
            try:
                import torch
                from diffusers import WanPipeline
                from diffusers.utils import export_to_video  # noqa: F401
            except ImportError as exc:
                raise RuntimeError(
                    "wan21_1_3b requires a CUDA GPU and optional deps: pip install '.[gpu]'"
                ) from exc
            if not torch.cuda.is_available():
                raise RuntimeError(
                    "No CUDA GPU detected. Use 'procedural_cpu' here or run on a GPU host."
                )
            self._pipe = WanPipeline.from_pretrained(self.model_id, torch_dtype=torch.bfloat16)
            self._pipe.to("cuda")
        return self._pipe

    def generate(
        self,
        *,
        scene: Scene,
        language: Language,
        width: int,
        height: int,
        duration_s: float,
        fps: int,
        out_path: Path,
    ) -> Path:
        pipe = self._get_pipe()
        import torch
        from diffusers.utils import export_to_video

        gen_w, gen_h = (480, 832) if height > width else (832, 480)
        num_frames = max(17, min(81, int(round(min(duration_s, 5.0) * 16)) // 4 * 4 + 1))
        generator = torch.Generator(device="cuda").manual_seed(scene.seed)
        output = pipe(
            prompt=scene.visual_prompt,
            negative_prompt=scene.negative_prompt,
            height=gen_h,
            width=gen_w,
            num_frames=num_frames,
            generator=generator,
        ).frames[0]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        export_to_video(output, str(out_path), fps=16)
        return out_path


class ManimVisualProvider(VisualProvider):
    """Optional CPU-friendly Manim scene renderer for crisp math/science formulas."""

    name = "manim"

    def generate(
        self,
        *,
        scene: Scene,
        language: Language,
        width: int,
        height: int,
        duration_s: float,
        fps: int,
        out_path: Path,
    ) -> Path:
        if not shutil.which("manim"):
            raise RuntimeError("Manim binary not found. Install with: pip install '.[manim]'")
        if not scene.manim_code.strip():
            raise ValueError(f"Scene '{scene.id}' has visual_mode='manim' but empty manim_code")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        script_path = out_path.with_suffix(".manim.py")
        script_path.write_text(scene.manim_code, encoding="utf-8")
        media_dir = out_path.parent / f".manim_{scene.id}"
        run_cmd(
            [
                "manim",
                "render",
                "-r",
                f"{width},{height}",
                "--fps",
                str(fps),
                "--media_dir",
                str(media_dir),
                "-o",
                out_path.name,
                str(script_path),
                "ETCScene",
            ]
        )
        candidates = list(media_dir.rglob(out_path.name))
        if not candidates:
            raise RuntimeError(f"Manim completed but did not emit {out_path.name}")
        shutil.copy2(candidates[0], out_path)
        return out_path


def _create_gradient_backdrop(
    *,
    out_path: Path,
    width: int,
    height: int,
    color_top: str,
    color_bottom: str,
    accent: str,
    seed: int,
) -> None:
    top = _hex_to_rgb(color_top)
    bot = _hex_to_rgb(color_bottom)
    acc = _hex_to_rgb(accent)

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Subtle geometric grid + decorative corner arcs (seeded variation per scene)
    grid_step = max(48, min(width, height) // 14)
    grid_color = (min(255, top[0] + 18), min(255, top[1] + 22), min(255, top[2] + 34))
    for x in range(0, width, grid_step):
        draw.line([(x, 0), (x, height)], fill=grid_color, width=1)
    for y in range(0, height, grid_step):
        draw.line([(0, y), (width, y)], fill=grid_color, width=1)

    offset = (seed % 5) * 30
    radius = int(min(width, height) * 0.28)
    draw.ellipse(
        [width - radius + offset, -radius // 2, width + radius + offset, radius + radius // 2],
        outline=acc,
        width=4,
    )
    draw.ellipse(
        [-radius - offset, height - radius, radius - offset, height + radius],
        outline=(min(255, bot[0] + 45), min(255, bot[1] + 55), min(255, bot[2] + 80)),
        width=3,
    )
    img.save(out_path)


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Expected 6-digit hex color, got '{value}'")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _escape_ffmpeg_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _render_workflow_template(
    template: str,
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
) -> dict[str, Any]:
    rendered = (
        template.replace("{{PROMPT}}", json.dumps(prompt)[1:-1])
        .replace("{{NEGATIVE_PROMPT}}", json.dumps(negative_prompt)[1:-1])
        .replace('"{{WIDTH}}"', str(width))
        .replace('"{{HEIGHT}}"', str(height))
        .replace('"{{SEED}}"', str(seed))
        .replace("{{WIDTH}}", str(width))
        .replace("{{HEIGHT}}", str(height))
        .replace("{{SEED}}", str(seed))
    )
    parsed = json.loads(rendered)
    if not isinstance(parsed, dict):
        raise ValueError("ComfyUI workflow template must parse to a JSON object")
    return parsed
