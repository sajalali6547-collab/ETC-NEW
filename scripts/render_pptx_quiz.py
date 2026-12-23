#!/usr/bin/env python3
"""Convert an Assamese GK Quiz PPTX deck into a 1080p MP4 video with native Assamese TTS.

Uses strictly free/local open-source tools (zero paid APIs):
- Speech: sulabhkatiyar/indic-tiny-tts-assamese (ONNX Runtime, CPU-fast, 24 kHz)
- Text shaping: FFmpeg libass + HarfBuzz (Noto Sans Bengali for flawless Assamese conjuncts)
- Visuals: Extracted PPTX Brahmaputra sunset & bamboo-Gamosa frame + Pillow rounded UI cards
- SFX: Synthesized tick-tock countdown ticks & emerald reveal chime
"""

from __future__ import annotations

import argparse
import math
import re
import struct
import subprocess
import sys
import wave
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

WIDTH = 1920
HEIGHT = 1080
FPS = 30
SAMPLE_RATE = 48000
FONT_NAME = "Noto Sans Bengali"

ASSAMESE_DIGITS = ["০", "১", "২", "৩", "৪", "৫", "৬", "৭", "৮", "৯"]


@dataclass
class QuizSlide:
    number: int
    total: int
    badge: str
    timer_text: str
    question: str
    options: list[tuple[str, str]]  # [("A", "..."), ("B", "..."), ...]
    answer_letter: str
    answer_text: str
    explanation: str
    note_question: str
    note_reveal: str


@dataclass
class DeckData:
    title_top: str
    title_main: str
    title_sub: str
    title_tags: str
    intro_note: str
    outro_title: str
    outro_body: str
    outro_cta: str
    outro_note: str
    questions: list[QuizSlide]
    intro_image: Path
    frame_image: Path


def parse_pptx(pptx_path: Path, media_out_dir: Path) -> DeckData:
    """Extract slides, speaker notes, and embedded background images from the quiz PPTX."""
    media_out_dir.mkdir(parents=True, exist_ok=True)
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}

    with zipfile.ZipFile(pptx_path) as z:
        slide_names = sorted(
            [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
            key=lambda x: int(re.search(r"\d+", x).group()),
        )

        # Extract the two embedded artwork PNGs
        intro_img = media_out_dir / "intro_bg.png"
        frame_img = media_out_dir / "quiz_frame.png"
        intro_img.write_bytes(z.read("ppt/media/image1.png"))
        frame_img.write_bytes(z.read("ppt/media/image2.png"))

        def read_paragraphs(xml_path: str, *, skip_num: str | None = None) -> list[str]:
            if xml_path not in z.namelist():
                return []
            root = ET.fromstring(z.read(xml_path))
            out: list[str] = []
            for p in root.findall(".//a:p", ns):
                txt = "".join(t.text or "" for t in p.findall(".//a:t", ns)).strip()
                if txt and txt != skip_num:
                    out.append(txt)
            return out

        s1 = read_paragraphs(slide_names[0])
        n1 = " ".join(read_paragraphs("ppt/notesSlides/notesSlide1.xml", skip_num="1"))

        last_num = str(len(slide_names))
        slast = read_paragraphs(slide_names[-1])
        nlast = " ".join(
            read_paragraphs(f"ppt/notesSlides/notesSlide{last_num}.xml", skip_num=last_num)
        )

        questions: list[QuizSlide] = []
        total_q = len(slide_names) - 2
        for idx, sname in enumerate(slide_names[1:-1], start=1):
            slide_num = re.search(r"\d+", sname).group()
            lines = read_paragraphs(sname)
            note_lines = read_paragraphs(
                f"ppt/notesSlides/notesSlide{slide_num}.xml", skip_num=slide_num
            )
            badge = lines[0] if len(lines) > 0 else f"প্ৰশ্ন {idx} / {total_q}"
            timer_text = lines[1] if len(lines) > 1 else "৫ ছেকেণ্ড"
            question = lines[2] if len(lines) > 2 else ""

            options: list[tuple[str, str]] = []
            answer_raw = ""
            explanation = ""
            for line in lines[3:]:
                m = re.match(r"^([ABCD])\)\s*(.+)$", line)
                if m:
                    options.append((m.group(1), m.group(2).strip()))
                elif line.startswith("শুদ্ধ উত্তৰ:"):
                    answer_raw = line.split(":", 1)[1].strip()
                elif line.startswith("ব্যাখ্যা:"):
                    explanation = line.split(":", 1)[1].strip()

            ans_match = re.match(r"^([ABCD])\)\s*(.+)$", answer_raw)
            ans_letter = ans_match.group(1) if ans_match else "A"
            ans_text = ans_match.group(2).strip() if ans_match else answer_raw

            # Split speaker notes cleanly around "[৫ ছেকেণ্ড বিৰতি]"
            joined_note = " ".join(note_lines)
            if "ছেকেণ্ড বিৰতি]" in joined_note:
                parts = re.split(r"\[[^\]]*ছেকেণ্ড বিৰতি\]", joined_note, maxsplit=1)
                note_q = parts[0].strip()
                note_rev = parts[1].strip()
            else:
                opts_spoken = " ".join(f"{let}, {txt}।" for let, txt in options)
                note_q = f"প্ৰশ্ন {idx}: {question} {opts_spoken}"
                note_rev = f"শুদ্ধ উত্তৰ হ'ল {ans_letter}, {ans_text}। ব্যাখ্যা: {explanation}"

            questions.append(
                QuizSlide(
                    number=idx,
                    total=total_q,
                    badge=badge,
                    timer_text=timer_text.replace("⏱", "").strip(),
                    question=question,
                    options=options,
                    answer_letter=ans_letter,
                    answer_text=ans_text,
                    explanation=explanation,
                    note_question=clean_for_tts(note_q),
                    note_reveal=clean_for_tts(note_rev),
                )
            )

    return DeckData(
        title_top=s1[0] if len(s1) > 0 else "অসম সাধাৰণ জ্ঞান কুইজ",
        title_main=s1[1] if len(s1) > 1 else "ব্ৰহ্মপুত্ৰ নদী",
        title_sub=s1[2] if len(s1) > 2 else "",
        title_tags=s1[3] if len(s1) > 3 else "",
        intro_note=clean_for_tts(n1),
        outro_title=slast[0] if len(slast) > 0 else "ধন্যবাদ!",
        outro_body=slast[1] if len(slast) > 1 else "",
        outro_cta=slast[2] if len(slast) > 2 else "",
        outro_note=clean_for_tts(nlast),
        questions=questions,
        intro_image=intro_img,
        frame_image=frame_img,
    )


def clean_for_tts(text: str) -> str:
    """Normalize quiz notation so the Assamese TTS reads option letters and pauses smoothly."""
    cleaned = text.replace("⏱", "").replace("•", "।").replace("|", "।")
    # Convert option labels like "A)" -> "এ," for natural spoken Assamese flow
    replacements = {
        r"\bA\)\s*": "অপচন এ, ",
        r"\bB\)\s*": "অপচন বি, ",
        r"\bC\)\s*": "অপচন চি, ",
        r"\bD\)\s*": "অপচন ডি, ",
    }
    for pat, repl in replacements.items():
        cleaned = re.sub(pat, repl, cleaned)
    cleaned = cleaned.replace("(", ", ").replace(")", ", ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def run_cmd(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{detail}")


def ffprobe_duration(path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(proc.stdout.strip())


def escape_ass_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def esc_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def wrap_text(text: str, max_chars: int) -> str:
    """Wrap Assamese/English text at word boundaries using explicit ASS line breaks."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        candidate = f"{cur} {w}".strip()
        if len(candidate) <= max_chars or not cur:
            cur = candidate
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return r"\N".join(lines)


def fmt_ass(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def ass_header() -> str:
    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{FONT_NAME},44,&H00FFFFFF,&H00FFFFFF,&H00000000,&H66000000,"
        "0,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )


def build_intro_outro_bg(src_img: Path, out_img: Path) -> None:
    img = Image.open(src_img).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    # Soft dark vignette backdrop so Assamese title pops over the golden sunset river
    draw.rectangle([0, 0, WIDTH, HEIGHT], fill=(8, 18, 34, 95))
    draw.rounded_rectangle(
        [200, 175, WIDTH - 200, HEIGHT - 175],
        radius=36,
        fill=(10, 22, 40, 180),
        outline=(245, 158, 11, 235),
        width=5,
    )
    Image.alpha_composite(img, overlay).convert("RGB").save(out_img)


def build_quiz_card_bg(
    frame_img: Path,
    out_img: Path,
    *,
    reveal_letter: str | None = None,
) -> None:
    """Draw structured quiz UI cards neatly inside the authentic bamboo-Gamosa PPTX frame."""
    img = Image.open(frame_img).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img, "RGBA")

    # Top badges: left Question counter pill, right Timer pill
    draw.rounded_rectangle([185, 138, 495, 206], radius=34, fill=(139, 30, 36, 255))
    draw.rounded_rectangle(
        [1405, 138, 1735, 206],
        radius=34,
        fill=(15, 23, 42, 240),
        outline=(245, 158, 11, 255),
        width=3,
    )

    # Question container card (rich deep navy for high contrast over cream parchment)
    draw.rounded_rectangle(
        [185, 228, 1735, 412],
        radius=26,
        fill=(15, 28, 48, 248),
        outline=(180, 130, 50, 230),
        width=4,
    )

    # 2x2 Option cards
    option_boxes = {
        "A": (185, 442, 935, 578),
        "B": (985, 442, 1735, 578),
        "C": (185, 608, 935, 744),
        "D": (985, 608, 1735, 744),
    }
    for letter, (x1, y1, x2, y2) in option_boxes.items():
        if reveal_letter == letter:
            fill = (6, 95, 70, 255)  # Deep emerald green
            border = (16, 185, 129, 255)
            badge_fill = (16, 185, 129, 255)
            bwidth = 6
        elif reveal_letter is not None:
            fill = (255, 251, 245, 215)
            border = (180, 170, 155, 190)
            badge_fill = (120, 113, 108, 210)
            bwidth = 3
        else:
            fill = (255, 252, 246, 250)
            border = (139, 30, 36, 220)
            badge_fill = (139, 30, 36, 255)
            bwidth = 4
        draw.rounded_rectangle([x1, y1, x2, y2], radius=22, fill=fill, outline=border, width=bwidth)
        # Letter circle badge
        cx, cy = x1 + 66, (y1 + y2) // 2
        draw.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=badge_fill)

    if reveal_letter is not None:
        # Explanation panel with bright golden left accent bar
        draw.rounded_rectangle(
            [185, 774, 1735, 938],
            radius=22,
            fill=(15, 23, 42, 248),
            outline=(16, 185, 129, 220),
            width=3,
        )
        draw.rounded_rectangle([185, 774, 203, 938], radius=10, fill=(245, 158, 11, 255))
    else:
        # Countdown progress track (bar animates via FFmpeg drawbox during 5s countdown)
        draw.rounded_rectangle(
            [185, 818, 1560, 868],
            radius=25,
            fill=(226, 215, 198, 255),
            outline=(139, 30, 36, 190),
            width=3,
        )
        # Countdown digit circle on right
        draw.ellipse(
            [1595, 782, 1715, 902],
            fill=(139, 30, 36, 255),
            outline=(245, 158, 11, 255),
            width=5,
        )

    img.convert("RGB").save(out_img)


def synthesize_countdown_sfx(out_path: Path, seconds: int = 5) -> None:
    """Synthesize subtle 1 Hz wooden tick-tock countdown SFX (48 kHz mono WAV)."""
    total_frames = int(seconds * SAMPLE_RATE)
    frames = bytearray()
    for i in range(total_frames):
        t_sec = i / SAMPLE_RATE
        sec_idx = int(t_sec)
        local_t = t_sec - sec_idx
        val = 0.0
        if local_t < 0.075:
            freq = 920.0 if sec_idx % 2 == 0 else 740.0
            env = math.exp(-local_t * 58.0)
            val = 0.24 * env * math.sin(2.0 * math.pi * freq * local_t)
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<h", sample))
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))


def synthesize_reveal_chime(out_path: Path, duration_s: float = 0.65) -> None:
    """Synthesize a warm two-note ascending chime for answer reveal."""
    total_frames = int(duration_s * SAMPLE_RATE)
    frames = bytearray()
    for i in range(total_frames):
        t = i / SAMPLE_RATE
        val = 0.0
        if t < 0.35:
            val += 0.18 * math.exp(-t * 9.0) * math.sin(2.0 * math.pi * 587.33 * t)
        if t >= 0.10:
            t2 = t - 0.10
            val += 0.22 * math.exp(-t2 * 6.5) * math.sin(2.0 * math.pi * 880.0 * t2)
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<h", sample))
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))


def concat_wav_with_silence(parts: list[Path | float], out_path: Path) -> None:
    """Concatenate 48 kHz mono WAV files and silence durations (in seconds)."""
    cmd = ["ffmpeg", "-y"]
    inputs: list[str] = []
    filters: list[str] = []
    idx = 0
    for item in parts:
        if isinstance(item, float):
            cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-t",
                    f"{item:.3f}",
                    "-i",
                    f"anullsrc=r={SAMPLE_RATE}:cl=mono",
                ]
            )
            filters.append(f"[{idx}:a]")
        else:
            cmd.extend(["-i", str(item)])
            filters.append(f"[{idx}:a]")
        idx += 1
    fc = f"{''.join(filters)}concat=n={idx}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
    cmd.extend(
        [
            "-filter_complex",
            fc,
            "-map",
            "[aout]",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            str(out_path),
        ]
    )
    _ = inputs
    run_cmd(cmd)


def to_48k_mono(src_wav: Path, dst_wav: Path) -> None:
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_wav),
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            str(dst_wav),
        ]
    )


def write_intro_ass(deck: DeckData, duration_s: float, out_path: Path) -> None:
    end = fmt_ass(duration_s)
    events = [
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,300)\\fs44\\b1\\c&H000B9EF5&\\fad(250,200)}}{esc_ass(deck.title_top)}",
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,465)\\fs106\\b1\\c&H00FFFFFF&\\shad3\\fad(300,200)}}{esc_ass(deck.title_main)}",
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,615)\\fs46\\c&H00E2E8F0&\\fad(350,200)}}{esc_ass(deck.title_sub)}",
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,750)\\fs38\\b1\\c&H006CE5FF&\\fad(400,200)}}{esc_ass(deck.title_tags)}",
    ]
    out_path.write_text(ass_header() + "\n".join(events) + "\n", encoding="utf-8")


def write_outro_ass(deck: DeckData, duration_s: float, out_path: Path) -> None:
    end = fmt_ass(duration_s)
    body = wrap_text(deck.outro_body, 52)
    events = [
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,350)\\fs98\\b1\\c&H000B9EF5&\\fad(250,250)}}{esc_ass(deck.outro_title)}",
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,545)\\fs46\\c&H00FFFFFF&\\fad(300,250)}}{body}",
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,735)\\fs42\\b1\\c&H00B7E76E&\\fad(350,250)}}{esc_ass(deck.outro_cta)}",
    ]
    out_path.write_text(ass_header() + "\n".join(events) + "\n", encoding="utf-8")


def write_question_ass(
    q: QuizSlide,
    *,
    phase: str,  # "ask" or "reveal"
    duration_s: float,
    ask_voice_dur_s: float,
    countdown_s: int,
    out_path: Path,
) -> None:
    end = fmt_ass(duration_s)
    events: list[str] = []

    # Top badges
    events.append(
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(340,172)\\fs34\\b1\\c&H00FFFFFF&}}{esc_ass(q.badge)}"
    )
    events.append(
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(1570,172)\\fs32\\b1\\c&H006CE5FF&}}{esc_ass(q.timer_text)}"
    )

    # Question text (wrapped safely inside 1460px card)
    q_size = 50 if len(q.question) <= 60 else 44
    q_wrap = wrap_text(q.question, 46 if q_size == 50 else 54)
    events.append(
        f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
        f"{{\\pos(960,320)\\fs{q_size}\\b1\\c&H00FFFFFF&}}{q_wrap}"
    )

    # Option cards text
    coords = {
        "A": (251, 510, 326),
        "B": (1051, 510, 1126),
        "C": (251, 676, 326),
        "D": (1051, 676, 1126),
    }
    for letter, opt_text in q.options:
        bx, cy, tx = coords[letter]
        events.append(
            f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
            f"{{\\pos({bx},{cy})\\fs42\\b1\\c&H00FFFFFF&}}{letter}"
        )
        is_winner = phase == "reveal" and letter == q.answer_letter
        txt_color = "&H00FFFFFF&" if is_winner else "&H00221C1A&"
        bold_tag = r"\b1" if is_winner else ""
        opt_size = 42 if len(opt_text) <= 22 else 36
        label = esc_ass(opt_text) + ("  ✓" if is_winner else "")
        events.append(
            f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
            f"{{\\an4\\pos({tx},{cy})\\fs{opt_size}{bold_tag}\\c{txt_color}&}}{label}"
        )

    if phase == "ask":
        # Show static "5" while question is being read, then count 5 -> 4 -> 3 -> 2 -> 1
        read_end = max(0.0, ask_voice_dur_s)
        if read_end > 0.05:
            events.append(
                f"Dialogue: 0,0:00:00.00,{fmt_ass(read_end)},Default,,0,0,0,,"
                f"{{\\pos(1655,842)\\fs56\\b1\\c&H00FFFFFF&}}{ASSAMESE_DIGITS[countdown_s]}"
            )
        for step in range(countdown_s):
            t0 = read_end + step
            t1 = read_end + step + 1.0
            digit = ASSAMESE_DIGITS[max(0, countdown_s - step)]
            events.append(
                f"Dialogue: 0,{fmt_ass(t0)},{fmt_ass(t1)},Default,,0,0,0,,"
                f"{{\\pos(1655,842)\\fs62\\b1\\c&H006CE5FF&}}{digit}"
            )
    else:
        ans_line = f"শুদ্ধ উত্তৰ: {q.answer_letter}) {q.answer_text}"
        exp_wrapped = wrap_text(f"ব্যাখ্যা: {q.explanation}", 72)
        events.append(
            f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
            f"{{\\an4\\pos(230,814)\\fs38\\b1\\c&H00B7E76E&\\fad(180,120)}}{esc_ass(ans_line)}"
        )
        events.append(
            f"Dialogue: 0,0:00:00.00,{end},Default,,0,0,0,,"
            f"{{\\an4\\pos(230,884)\\fs32\\c&H00F8FAFC&\\fad(220,120)}}{exp_wrapped}"
        )

    out_path.write_text(ass_header() + "\n".join(events) + "\n", encoding="utf-8")


def render_static_ass_segment(
    *,
    bg_png: Path,
    ass_path: Path,
    audio_wav: Path,
    duration_s: float,
    out_mp4: Path,
    countdown_start_s: float | None = None,
    countdown_s: int = 5,
    ken_burns: bool = False,
) -> None:
    safe_ass = escape_ass_path(ass_path)
    filters: list[str] = []
    if ken_burns:
        total_frames = max(1, int(round(duration_s * FPS)))
        filters.append(
            f"zoompan=z='min(zoom+0.00025,1.05)':d={total_frames}"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={WIDTH}x{HEIGHT}:fps={FPS}"
        )
    else:
        filters.append(f"fps={FPS}")

    if countdown_start_s is not None:
        # Smooth shrinking golden bar spanning x=191..1554 (width=1363) during the 5s timer
        bar_w = 1363
        t0 = f"{countdown_start_s:.3f}"
        filters.append(
            f"drawbox=x=191:y=824:w={bar_w}:h=38:color=0xF59E0B@0.95:t=fill:enable='lt(t,{t0})'"
        )
        # Draw shrinking bar in 25 smooth steps for FFmpeg drawbox compatibility
        steps = 25
        for k in range(steps):
            s0 = countdown_start_s + (k / steps) * countdown_s
            s1 = countdown_start_s + ((k + 1) / steps) * countdown_s
            w = max(8, int(bar_w * (1.0 - k / steps)))
            col = "0xF59E0B" if k < 15 else "0xDC2626"
            filters.append(
                f"drawbox=x=191:y=824:w={w}:h=38:color={col}@0.95:t=fill"
                f":enable='between(t,{s0:.3f},{s1:.3f})'"
            )

    filters.append(f"ass='{safe_ass}'")
    filters.append("format=yuv420p")

    img_input = ["-i", str(bg_png)] if ken_burns else ["-loop", "1", "-i", str(bg_png)]
    run_cmd(
        [
            "ffmpeg",
            "-y",
            *img_input,
            "-i",
            str(audio_wav),
            "-t",
            f"{duration_s:.3f}",
            "-vf",
            ",".join(filters),
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-shortest",
            str(out_mp4),
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render Assamese GK Quiz PPTX to 1080p MP4.")
    parser.add_argument("pptx", type=Path)
    parser.add_argument(
        "--model-dir", type=Path, default=Path("assets/voices/indic-tiny-tts-assamese")
    )
    parser.add_argument("--voice", choices=["female", "male"], default="female")
    parser.add_argument("--work-dir", type=Path, default=Path("runs/brahmaputra_quiz_as"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--countdown", type=int, default=5)
    args = parser.parse_args(argv)

    work = args.work_dir
    audio_dir = work / "audio"
    seg_dir = work / "segments"
    ui_dir = work / "ui"
    ass_dir = work / "ass"
    for d in (audio_dir, seg_dir, ui_dir, ass_dir):
        d.mkdir(parents=True, exist_ok=True)

    print("[1/5] Parsing PPTX slides and speaker notes...")
    deck = parse_pptx(args.pptx, ui_dir)
    print(f"      Found {len(deck.questions)} questions + intro + outro")

    print(f"[2/5] Loading native Assamese ONNX TTS ({args.model_dir}, voice={args.voice})...")
    sys.path.insert(0, str(args.model_dir.resolve()))
    from indic_tiny_tts import TinyTTSOnnx

    tts = TinyTTSOnnx.from_pretrained(str(args.model_dir))

    def synth_48k(text: str, out_wav: Path) -> float:
        if out_wav.exists() and out_wav.stat().st_size > 1000:
            return ffprobe_duration(out_wav)
        raw_wav = out_wav.with_suffix(".24k.wav")
        wav_arr = tts.synthesize(text, voice=args.voice, seed=0)
        tts.save_wav(wav_arr, str(raw_wav))
        to_48k_mono(raw_wav, out_wav)
        raw_wav.unlink(missing_ok=True)
        return ffprobe_duration(out_wav)

    tick_wav = audio_dir / "tick.wav"
    chime_wav = audio_dir / "chime.wav"
    synthesize_countdown_sfx(tick_wav, seconds=args.countdown)
    synthesize_reveal_chime(chime_wav)

    print("[3/5] Building Brahmaputra & Bamboo-Gamosa UI templates...")
    intro_bg = ui_dir / "intro_card.png"
    ask_bg = ui_dir / "quiz_ask.png"
    build_intro_outro_bg(deck.intro_image, intro_bg)
    build_quiz_card_bg(deck.frame_image, ask_bg, reveal_letter=None)
    reveal_bgs: dict[str, Path] = {}
    for letter in ("A", "B", "C", "D"):
        p = ui_dir / f"quiz_reveal_{letter}.png"
        build_quiz_card_bg(deck.frame_image, p, reveal_letter=letter)
        reveal_bgs[letter] = p

    print("[4/5] Synthesizing Assamese speech & rendering segments...")
    segments: list[Path] = []

    # Intro segment
    intro_raw = audio_dir / "intro_voice.wav"
    synth_48k(deck.intro_note, intro_raw)
    intro_mix = audio_dir / "intro_mix.wav"
    concat_wav_with_silence([0.35, intro_raw, 0.45], intro_mix)
    intro_dur = ffprobe_duration(intro_mix)
    intro_ass = ass_dir / "intro.ass"
    write_intro_ass(deck, intro_dur, intro_ass)
    intro_mp4 = seg_dir / "00_intro.mp4"
    render_static_ass_segment(
        bg_png=intro_bg,
        ass_path=intro_ass,
        audio_wav=intro_mix,
        duration_s=intro_dur,
        out_mp4=intro_mp4,
        ken_burns=True,
    )
    segments.append(intro_mp4)
    print(f"      [intro] {intro_dur:.1f}s")

    # 15 Question segments (Ask + 5s Countdown, then Reveal + Explanation)
    for q in deck.questions:
        tag = f"q{q.number:02d}"
        q_voice = audio_dir / f"{tag}_ask.wav"
        r_voice = audio_dir / f"{tag}_reveal.wav"
        synth_48k(q.note_question, q_voice)
        synth_48k(q.note_reveal, r_voice)

        ask_mix = audio_dir / f"{tag}_ask_mix.wav"
        concat_wav_with_silence([0.2, q_voice, 0.25, tick_wav], ask_mix)
        ask_voice_dur = 0.2 + ffprobe_duration(q_voice) + 0.25
        ask_dur = ffprobe_duration(ask_mix)

        ask_ass = ass_dir / f"{tag}_ask.ass"
        write_question_ass(
            q,
            phase="ask",
            duration_s=ask_dur,
            ask_voice_dur_s=ask_voice_dur,
            countdown_s=args.countdown,
            out_path=ask_ass,
        )
        ask_mp4 = seg_dir / f"{q.number:02d}a_ask.mp4"
        render_static_ass_segment(
            bg_png=ask_bg,
            ass_path=ask_ass,
            audio_wav=ask_mix,
            duration_s=ask_dur,
            out_mp4=ask_mp4,
            countdown_start_s=ask_voice_dur,
            countdown_s=args.countdown,
        )
        segments.append(ask_mp4)

        rev_mix = audio_dir / f"{tag}_rev_mix.wav"
        concat_wav_with_silence([chime_wav, 0.1, r_voice, 0.5], rev_mix)
        rev_dur = ffprobe_duration(rev_mix)
        rev_ass = ass_dir / f"{tag}_rev.ass"
        write_question_ass(
            q,
            phase="reveal",
            duration_s=rev_dur,
            ask_voice_dur_s=0.0,
            countdown_s=args.countdown,
            out_path=rev_ass,
        )
        rev_mp4 = seg_dir / f"{q.number:02d}b_reveal.mp4"
        render_static_ass_segment(
            bg_png=reveal_bgs[q.answer_letter],
            ass_path=rev_ass,
            audio_wav=rev_mix,
            duration_s=rev_dur,
            out_mp4=rev_mp4,
        )
        segments.append(rev_mp4)
        print(f"      [{tag}] ask={ask_dur:.1f}s + reveal={rev_dur:.1f}s")

    # Outro segment
    outro_raw = audio_dir / "outro_voice.wav"
    synth_48k(deck.outro_note, outro_raw)
    outro_mix = audio_dir / "outro_mix.wav"
    concat_wav_with_silence([0.3, outro_raw, 0.8], outro_mix)
    outro_dur = ffprobe_duration(outro_mix)
    outro_ass = ass_dir / "outro.ass"
    write_outro_ass(deck, outro_dur, outro_ass)
    outro_mp4 = seg_dir / "99_outro.mp4"
    render_static_ass_segment(
        bg_png=intro_bg,
        ass_path=outro_ass,
        audio_wav=outro_mix,
        duration_s=outro_dur,
        out_mp4=outro_mp4,
        ken_burns=True,
    )
    segments.append(outro_mp4)
    print(f"      [outro] {outro_dur:.1f}s")

    # Final lossless stream concat + faststart
    print("[5/5] Concatenating full quiz video...")
    out_mp4 = args.output or (work / "outputs" / "brahmaputra_gk_quiz_as_16x9.mp4")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    concat_txt = work / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in segments) + "\n",
        encoding="utf-8",
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
    )
    final_dur = ffprobe_duration(out_mp4)
    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"\nDONE! {out_mp4} ({final_dur / 60:.2f} min, {size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
