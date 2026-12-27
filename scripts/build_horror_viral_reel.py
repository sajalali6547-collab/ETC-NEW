#!/usr/bin/env python3
"""Build a high-retention 45s viral Instagram Reel (1080x1920, 24fps)
from Aadhi Raat Ka Station with smart per-scene 9:16 framing, scroll-stopping hook banner,
clean Hindi HarfBuzz subtitles, and -14 LUFS audio."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

WORK = Path("runs/aadhi_raat_ka_station/work")
VIDEO = WORK / "out/video.mp4"
AUDIO = WORK / "audio/master_14lufs.wav"
TL = WORK / "timeline.json"
OUT_DIR = Path("runs/aadhi_raat_ka_station/viral_reel")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def fmt_ass(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def clean_ell(text: str) -> str:
    return text.replace("... ...", "...").replace("… …", "...").strip()


def main() -> int:
    tl = json.loads(TL.read_text(encoding="utf-8"))

    # Curated high-retention 45s viral Reel sequence: Hook (sc14) -> Chase (sc15) -> Climax (sc17) -> Twist (sc20)
    segments = [
        {"id": "14", "t0": 154.44, "t1": 160.19, "crop_expr": "clip((iw-ih*9/16)*(0.38+0.24*t/5.75),0,iw-ih*9/16)"},
        {"id": "15", "t0": 160.19, "t1": 172.72, "crop_expr": "(iw-ih*9/16)*0.48"},
        {"id": "17", "t0": 182.17, "t1": 192.75, "crop_expr": "clip((iw-ih*9/16)*(0.26+0.48*t/10.58),0,iw-ih*9/16)"},
        {"id": "20", "t0": 213.26, "t1": 229.60, "crop_expr": "(iw-ih*9/16)*0.48"},
    ]

    speaker_col = {
        "aarav": ("आरव", "&H0064D2FF&"),
        "meera": ("मीरा", "&H008D8DFF&"),
        "stationmaster": ("स्टेशन मास्टर", "&H009FFFB0&"),
    }

    # Build remapped timeline & clean mobile ASS subtitles
    reel_lines = []
    offset = 0.0
    seg_files = []

    for i, seg in enumerate(segments):
        dur = seg["t1"] - seg["t0"]
        seg_mp4 = OUT_DIR / f"seg_{i:02d}.mp4"
        vf = (
            f"crop=ih*9/16:ih:'{seg['crop_expr']}':0,"
            "scale=1080:1920:flags=lanczos,"
            "format=yuv420p"
        )
        # Mild audio crossfade edges to keep cuts punchy & click-free
        af = f"afade=t=in:st=0:d=0.08,afade=t=out:st={dur-0.12:.3f}:d=0.12"
        subprocess.run(
            [
                "ffmpeg", "-y", "-ss", f"{seg['t0']:.3f}", "-t", f"{dur:.3f}",
                "-i", str(VIDEO),
                "-ss", f"{seg['t0']:.3f}", "-t", f"{dur:.3f}",
                "-i", str(AUDIO),
                "-map", "0:v", "-map", "1:a",
                "-vf", vf, "-af", af,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                str(seg_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        seg_files.append(seg_mp4)

        for lm in tl["lines"]:
            if lm["start_s"] >= seg["t0"] - 0.1 and lm["start_s"] < seg["t1"] - 0.1:
                ls = max(0.0, lm["start_s"] - seg["t0"]) + offset
                le = min(dur, lm["end_s"] - seg["t0"] + 0.18) + offset
                reel_lines.append({
                    "speaker": lm["speaker"],
                    "text": clean_ell(lm["text"]),
                    "start_s": ls,
                    "end_s": le,
                })
        offset += dur

    total_dur = offset
    concat_txt = OUT_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.name}'" for p in seg_files) + "\n", encoding="utf-8")
    joined = OUT_DIR / "joined_raw.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(joined)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Write high-impact Instagram Reel ASS subtitles (top hook + crisp lower captions + end CTA)
    ass_path = OUT_DIR / "viral_reel_9x16.ass"
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Hook,Noto Sans Devanagari,56,&H0064EEFF&,&H00FFFFFF&,&H00000000&,&HBF000000,"
        "-1,0,0,0,100,100,0,0,3,16,0,8,60,60,210,1\n"
        "Style: HookSub,Noto Sans Devanagari,38,&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&HAA000000,"
        "-1,0,0,0,100,100,0,0,3,10,0,8,60,60,315,1\n"
        "Style: Cap,Noto Sans Devanagari,46,&H00FFFFFF&,&H00FFFFFF&,&H00060B12&,&HCC000000,"
        "-1,0,0,0,100,100,0,0,1,4,2,2,72,72,330,1\n"
        "Style: CTA,Noto Sans Devanagari,44,&H009FFFB0&,&H00FFFFFF&,&H0006120D&,&HCC000000,"
        "-1,0,0,0,100,100,0,0,3,14,0,2,70,70,185,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ev = [
        r"Dialogue: 2,0:00:00.00,0:00:03.20,Hook,,0,0,0,,{\fad(120,250)}रात 12 बजे के बाद ये स्टेशन…",
        r"Dialogue: 2,0:00:00.25,0:00:03.20,HookSub,,0,0,0,,{\fad(150,250)}आख़िरी 5 सेकंड मत छोड़ना!",
    ]
    for lm in reel_lines:
        sp = lm["speaker"]
        txt = lm["text"].replace("{", r"\{").replace("}", r"\}")
        if sp in speaker_col:
            name, col = speaker_col[sp]
            rendered = f"{{\\c{col}}}{name}: {{\\c&H00FFFFFF&}}{txt}"
        else:
            rendered = txt
        ev.append(f"Dialogue: 1,{fmt_ass(lm['start_s'])},{fmt_ass(lm['end_s'])},Cap,,0,0,0,,{{\\fad(90,120)}}{rendered}")

    cta_s = max(0.0, total_dur - 3.0)
    ev.append(
        f"Dialogue: 2,{fmt_ass(cta_s)},{fmt_ass(total_dur)},CTA,,0,0,0,,"
        r"{\fad(200,250)}पार्ट 2 के लिए Follow करें"
    )
    ass_path.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")

    # Burn subtitles + keep audio crisp & exact -14 LUFS
    out_mp4 = OUT_DIR / "aadhi_raat_viral_reel_9x16.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(joined),
            "-vf", f"ass='{ass_path}',format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "copy", "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(f"DONE: {out_mp4} ({total_dur:.2f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
