"""Build a 10.0s 1080x1920 24fps outdoor lifestyle fashion Reel locally from 2 generated 9:16 hero stills
with Dutch-tilt skyward intro, dreamy bokeh-to-sharp rack focus pull, golden-hour portrait push-in,
smooth flash transitions, and a synthesized breezy chill beat mastered to -14 LUFS.
"""

import json
import os
import re
import subprocess
import wave
import numpy as np

ART_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/4255936d-8eb0-4270-8766-cabd986c57eb"
S_REAR = os.path.join(ART_DIR, "reel_s2_rear_hair_1798545337480.jpg")
S_SKY = os.path.join(ART_DIR, "reel_s4_golden_loop_1798545346966.jpg")

OUT_DIR = os.path.abspath("runs/outdoor_fashion_reel_10s")
os.makedirs(OUT_DIR, exist_ok=True)
RAW_WAV = os.path.join(OUT_DIR, "bgm_raw.wav")
MASTER_WAV = os.path.join(OUT_DIR, "bgm_10s.wav")
OUT_MP4 = os.path.join(OUT_DIR, "outdoor_fashion_reel_9x16_10s.mp4")

SR = 48000
DUR = 10.0
N = int(SR * DUR)
W, H, FPS = 1080, 1920, 24


def synth_audio():
    """Synthesize a warm breezy outdoor lo-fi chord groove synced to reel cuts (0, 2.4, 5.0, 8.0s)."""
    rng = np.random.default_rng(7)
    t = np.arange(N, dtype=np.float64) / SR
    mix_l = np.zeros(N, dtype=np.float64)
    mix_r = np.zeros(N, dtype=np.float64)

    # Warm major-7th Rhodes-style chords aligned to our 4 cuts (0, 2.4, 5.0, 8.0s)
    chords = [
        (0.0, 2.4, [174.61, 220.00, 261.63, 329.63]),  # Fmaj7
        (2.4, 2.6, [164.81, 196.00, 246.94, 293.66]),  # Em7
        (5.0, 3.0, [146.83, 174.61, 220.00, 261.63]),  # Dm7
        (8.0, 2.0, [130.81, 164.81, 196.00, 246.94]),  # Cmaj7
    ]
    for t0, dc, freqs in chords:
        i0 = int(t0 * SR)
        m = min(int(dc * SR), N - i0)
        tau = np.arange(m, dtype=np.float64) / SR
        env = (1.0 - np.exp(-tau / 0.045)) * np.exp(-tau / (dc * 0.92))
        sig_l = np.zeros(m, dtype=np.float64)
        sig_r = np.zeros(m, dtype=np.float64)
        for k, f in enumerate(freqs):
            det = 1.0 + 0.0022 * ((k % 2) * 2 - 1)
            vib = 0.002 * np.sin(2.0 * np.pi * 4.2 * tau)
            note = (
                0.65 * np.sin(2.0 * np.pi * f * (1.0 + vib) * tau)
                + 0.25 * np.sin(2.0 * np.pi * 2.0 * f * tau) * np.exp(-tau / 0.45)
                + 0.10 * np.sin(2.0 * np.pi * 3.0 * f * tau) * np.exp(-tau / 0.22)
            )
            pan = -0.35 + 0.23 * k
            sig_l += note * np.sqrt(0.5 * (1.0 - pan))
            sig_r += note * np.sqrt(0.5 * (1.0 + pan)) * det
        mix_l[i0:i0 + m] += sig_l * env * 0.085
        mix_r[i0:i0 + m] += sig_r * env * 0.085

    # Soft lo-fi kick on every 0.5s beat (120 BPM chill pulse)
    for bt in np.arange(0.0, DUR, 0.50):
        i0 = int(bt * SR)
        m = min(int(0.16 * SR), N - i0)
        tau = np.arange(m, dtype=np.float64) / SR
        freq = 128.0 * np.exp(-tau / 0.032) + 46.0
        ph = 2.0 * np.pi * np.cumsum(freq) / SR
        kick = np.sin(ph) * (1.0 - np.exp(-tau / 0.004)) * np.exp(-tau / 0.068) * 0.26
        mix_l[i0:i0 + m] += kick
        mix_r[i0:i0 + m] += kick

    # Light airy shaker / hi-hat on offbeats (0.25, 0.75, ...)
    for st in np.arange(0.25, DUR, 0.50):
        i0 = int(st * SR)
        m = min(int(0.055 * SR), N - i0)
        tau = np.arange(m, dtype=np.float64) / SR
        n = rng.standard_normal(m)
        # simple high-pass difference
        hp = np.diff(n, prepend=n[0])
        sh = hp * np.exp(-tau / 0.015) * 0.045
        pan = 0.25 if int(st * 4) % 2 == 0 else -0.25
        mix_l[i0:i0 + m] += sh * np.sqrt(0.5 * (1.0 - pan))
        mix_r[i0:i0 + m] += sh * np.sqrt(0.5 * (1.0 + pan))

    # Gentle soft cut whoosh transitions right at 2.4, 5.0, 8.0s
    for wt in [2.32, 4.92, 7.92]:
        i0 = int(wt * SR)
        m = min(int(0.24 * SR), N - i0)
        u = np.arange(m, dtype=np.float64) / m
        env = np.sin(np.pi * u) ** 1.8
        noise = rng.standard_normal(m)
        cs = np.cumsum(np.pad(noise, (18, 0), mode="edge"))
        lp = (cs[18:] - cs[:-18]) / 18.0
        mix_l[i0:i0 + m] += lp * env * 0.08
        mix_r[i0:i0 + m] += lp * env * 0.08

    # Smooth edges
    fade_in = np.clip(t / 0.15, 0.0, 1.0)
    fade_out = np.clip((DUR - t) / 0.35, 0.0, 1.0)
    em = np.sin(0.5 * np.pi * fade_in) * np.sin(0.5 * np.pi * fade_out)
    mix_l = np.nan_to_num(mix_l * em)
    mix_r = np.nan_to_num(mix_r * em)
    peak = max(1e-6, float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)))))
    if peak > 0.9:
        mix_l *= 0.9 / peak
        mix_r *= 0.9 / peak

    inter = np.empty(N * 2, dtype=np.int16)
    inter[0::2] = np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16)
    inter[1::2] = np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(RAW_WAV, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(inter.tobytes())

    p1 = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV, "-af", "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    stats = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S).group(0))
    af2 = (
        f"loudnorm=I=-14:TP=-1.0:LRA=9"
        f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}:linear=true"
    )
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV, "-af", af2, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", MASTER_WAV], check=True)
    print(f"Audio mastered: {MASTER_WAV}")


def render_clip(name, img_path, frames, filter_str):
    out = os.path.join(OUT_DIR, f"{name}.mp4")
    cmd = [
        "ffmpeg", "-y", "-hide_banner",
        "-loop", "1", "-framerate", str(FPS), "-i", img_path,
        "-frames:v", str(frames),
        "-vf", filter_str,
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        out,
    ]
    subprocess.run(cmd, check=True)
    return out


def main():
    synth_audio()

    # Shot 1 (0.0-2.5s = 60f): Dynamic Dutch-tilted (-11deg -> -2deg) skyward push-in on S_SKY
    # Scale to 1680x2986 before rotate so NO wedge edges ever appear inside 1080x1920 crop!
    s1 = render_clip(
        "s1", S_SKY, 60,
        "scale=1680:2986:force_original_aspect_ratio=increase,crop=1680:2986,"
        "rotate=angle='(-0.19+0.15*(n/60))':ow=1680:oh=2986:fillcolor=black,"
        "crop=1080:1920:x='(in_w-1080)/2+20*sin(n/14)':y='(in_h-1920)/2-45*(n/60)',"
        "eq=saturation=1.10:contrast=1.04:brightness=0.02,format=yuv420p"
    )

    # Shot 2 (2.5-5.1s = 63f): Rear roadside dreamy bokeh-to-sharp rack focus pull!
    s2 = os.path.join(OUT_DIR, "s2.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner",
        "-loop", "1", "-framerate", str(FPS), "-i", S_REAR,
        "-frames:v", "63",
        "-filter_complex",
        "[0:v]scale=1160:2062:force_original_aspect_ratio=increase,crop=1160:2062,"
        "crop=1080:1920:x='(in_w-1080)/2-14*sin(n/20)':y='(in_h-1920)/2+35*(n/63)',split=2[sharp][b0];"
        "[b0]gblur=sigma=34[blur];"
        "[sharp][blur]blend=all_expr='A*min(1,max(0,(T-0.38)/1.10))+B*(1-min(1,max(0,(T-0.38)/1.10)))',"
        "eq=saturation=1.08:contrast=1.03,format=yuv420p[v]",
        "-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", s2
    ], check=True)

    # Shot 3 (5.1-8.1s = 72f): Upright golden-hour portrait slow push-in + subtle breeze sway
    s3 = render_clip(
        "s3", S_SKY, 72,
        "scale=1240:2204:force_original_aspect_ratio=increase,crop=1240:2204,"
        "zoompan=z='1.00+0.09*(on/72)':x='iw/2-(iw/zoom/2)+18*sin(on/24)':y='ih*0.42-(ih/zoom*0.42)':d=1:s=1080x1920:fps=24,"
        "colorbalance=rs=0.04:gs=0.01:bs=-0.03,eq=saturation=1.12:contrast=1.05,format=yuv420p"
    )

    # Shot 4 (8.1-10.0s = 64f padded for xfade + exact 10.0s trim): Dynamic callback rear tight crop gently tilting!
    s4 = render_clip(
        "s4", S_REAR, 64,
        "scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
        "rotate=angle='0.05-0.13*(n/64)':ow=1620:oh=2880:fillcolor=black,"
        "crop=1080:1920:x='(in_w-1080)/2':y='(in_h-1920)*0.32',eq=saturation=1.10:contrast=1.04,format=yuv420p"
    )

    # Concatenate with crisp fast crossfades (total exact 10.00s = 240f!)
    # Offsets: s1=2.5s (xfade 0.18s at 2.32s), s2=2.62s (xfade 0.18s at 4.76s), s3=3.0s (xfade 0.18s at 7.58s), s4=2.6s -> ~10.0s
    # Trim cleanly to exact 10.00s + subtle film grain + vignette + mastered audio
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner",
        "-i", s1, "-i", s2, "-i", s3, "-i", s4, "-i", MASTER_WAV,
        "-filter_complex",
        "[0:v][1:v]xfade=transition=smoothleft:duration=0.18:offset=2.32[v01];"
        "[v01][2:v]xfade=transition=fadewhite:duration=0.16:offset=4.76[v012];"
        "[v012][3:v]xfade=transition=smoothright:duration=0.18:offset=7.58[vraw];"
        "[vraw]trim=duration=10.0,setpts=PTS-STARTPTS,noise=alls=3:allf=t+u,vignette=PI/6.5,format=yuv420p[vout]",
        "-map", "[vout]", "-map", "4:a",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        OUT_MP4,
    ], check=True)

    # Verify specs & loudness
    print("=== FFPROBE ===")
    subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels",
        "-of", "default=noprint_wrappers=1", OUT_MP4
    ], check=True)
    p = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-i", OUT_MP4, "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    for line in p.stderr.splitlines():
        if "I:" in line or "LRA:" in line:
            print(" ", line.strip())

    # Extract 4 preview keyframes from final MP4
    for ts, nm in [(0.6, "fashion_01_tilt.png"), (2.8, "fashion_02_bokeh.png"), (4.0, "fashion_03_sharp.png"), (6.5, "fashion_04_golden.png")]:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-ss", str(ts), "-i", OUT_MP4, "-frames:v", "1", os.path.join(ART_DIR, nm)
        ], check=True)
    print("DONE:", OUT_MP4)


if __name__ == "__main__":
    main()
