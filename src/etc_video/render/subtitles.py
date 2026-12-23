"""SRT and styled ASS subtitle generators with Devanagari-safe HarfBuzz rendering."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from etc_video.schemas import AspectRatioSpec, BrandConfig, WordTimestamp


def write_srt(
    words: Sequence[WordTimestamp], out_path: Path, *, max_words_per_cue: int = 6
) -> Path:
    """Write a clean sidecar .srt file grouped into short readable cues."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cues = _chunk_words(words, max_words=max_words_per_cue)
    lines: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        start_ts = _fmt_srt_time(cue[0].start_s)
        end_ts = _fmt_srt_time(cue[-1].end_s)
        text = " ".join(w.word for w in cue)
        lines.extend([str(idx), f"{start_ts} --> {end_ts}", text, ""])
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def write_ass_captions(
    words: Sequence[WordTimestamp],
    out_path: Path,
    *,
    ratio_spec: AspectRatioSpec,
    font_name: str,
    brand: BrandConfig,
    max_words_per_cue: int = 5,
) -> Path:
    """Write Reels/YouTube-style ASS captions with active-word highlight and safe margins."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cues = _chunk_words(words, max_words=max_words_per_cue)
    primary = _hex_to_ass_bgr(brand.text_color)
    highlight = _hex_to_ass_bgr(brand.accent_color)
    outline = "&H00000000"
    back = "&H99000000"
    margin_lr = max(48, ratio_spec.width // 14)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {ratio_spec.width}\n"
        f"PlayResY: {ratio_spec.height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Caption,{font_name},{ratio_spec.subtitle_font_size},{primary},{highlight},"
        f"{outline},{back},-1,0,0,0,100,100,0,0,1,4,2,2,{margin_lr},{margin_lr},"
        f"{ratio_spec.subtitle_margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    for cue in cues:
        for active_idx, active_word in enumerate(cue):
            start_ts = _fmt_ass_time(active_word.start_s)
            end_ts = _fmt_ass_time(max(active_word.end_s, active_word.start_s + 0.08))
            parts: list[str] = []
            for idx, item in enumerate(cue):
                escaped = _escape_ass_text(item.word)
                if idx == active_idx:
                    parts.append(f"{{\\c{highlight}\\b1}}{escaped}{{\\c{primary}}}")
                else:
                    parts.append(escaped)
            line = " ".join(parts)
            events.append(f"Dialogue: 0,{start_ts},{end_ts},Caption,,0,0,0,,{line}")

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def write_scene_card_ass(
    *,
    out_path: Path,
    width: int,
    height: int,
    duration_s: float,
    font_name: str,
    brand_name: str,
    headline: str,
    bullets: Sequence[str],
) -> Path:
    """Write an ASS overlay for procedural scene cards (brand badge, headline, formulas)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_vertical = height > width
    title_size = int(width * (0.068 if is_vertical else 0.044))
    bullet_size = int(width * (0.042 if is_vertical else 0.028))
    brand_size = int(width * (0.030 if is_vertical else 0.019))
    margin_lr = max(60, width // 12)
    top_margin = int(height * (0.06 if is_vertical else 0.05))
    end_ts = _fmt_ass_time(max(0.5, duration_s))

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Brand,{font_name},{brand_size},&H000B9EF5,&H000B9EF5,&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,1,0,1,2,1,8,{margin_lr},{margin_lr},{top_margin},1\n"
        f"Style: Headline,{font_name},{title_size},&H00FCFAF8,&H00FCFAF8,&H00000000,&H99000000,"
        f"-1,0,0,0,100,100,0,0,1,4,2,5,{margin_lr},{margin_lr},0,1\n"
        f"Style: Bullet,{font_name},{bullet_size},&H00E2E8F0,&H00E2E8F0,&H00000000,&H99000000,"
        f"0,0,0,0,100,100,0,0,1,3,1,5,{margin_lr},{margin_lr},0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    if brand_name:
        events.append(
            f"Dialogue: 0,0:00:00.00,{end_ts},Brand,,0,0,0,,{_escape_ass_text(brand_name)}"
        )

    center_x = width // 2
    headline_y = int(height * (0.34 if is_vertical else 0.36))
    if headline:
        events.append(
            f"Dialogue: 0,0:00:00.00,{end_ts},Headline,,0,0,0,,"
            f"{{\\pos({center_x},{headline_y})\\fad(220,180)}}{_escape_ass_text(headline)}"
        )

    bullet_start_y = int(height * (0.50 if is_vertical else 0.54))
    step_y = int(bullet_size * 1.9)
    for idx, bullet in enumerate(bullets[:4]):
        y = bullet_start_y + idx * step_y
        start_s = min(duration_s * 0.6, 0.25 + idx * 0.35)
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(start_s)},{end_ts},Bullet,,0,0,0,,"
            f"{{\\pos({center_x},{y})\\fad(200,160)}}{_escape_ass_text(bullet)}"
        )

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def _chunk_words(words: Sequence[WordTimestamp], *, max_words: int) -> list[list[WordTimestamp]]:
    chunks: list[list[WordTimestamp]] = []
    current: list[WordTimestamp] = []
    for word in words:
        current.append(word)
        ends_sentence = word.word.endswith((".", "!", "?", "।"))
        if len(current) >= max_words or ends_sentence:
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    return chunks


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hours, rem = divmod(cs_total, 360_000)
    minutes, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _hex_to_ass_bgr(hex_color: str) -> str:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Expected 6-digit hex color, got '{hex_color}'")
    rr, gg, bb = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H00{bb}{gg}{rr}".upper()


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")
