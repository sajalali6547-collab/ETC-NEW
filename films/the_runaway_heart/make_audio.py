#!/usr/bin/env python3
"""make_audio.py - Synthesize 20.0s stereo romantic score + synced SFX for 'The Runaway Heart'.
Uses /usr/bin/python3 + numpy (48 kHz, 16-bit PCM WAV, exact duration).
"""
import math
import os
import wave
import numpy as np

SR = 48000
DUR = 20.0
N = int(SR * DUR)
OUT_WAV = "/home/antigravity/projects/runaway_heart_3d/audio/raw_mix.wav"


def moving_avg(x, win):
    if win <= 1:
        return x
    c = np.cumsum(np.concatenate(([0.0], x)))
    out = (c[win:] - c[:-win]) / win
    pad = np.zeros(len(x) - len(out))
    return np.concatenate((out, pad))


def midi_to_hz(m):
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def add_stereo(buf, sig, t_start, gain=1.0, pan=0.0):
    i0 = int(t_start * SR)
    if i0 >= N or len(sig) == 0:
        return
    if i0 < 0:
        sig = sig[-i0:]
        i0 = 0
    n = min(len(sig), N - i0)
    # Equal-power pan (-1 left .. +1 right)
    angle = (pan + 1.0) * 0.25 * math.pi
    gl = gain * math.cos(angle)
    gr = gain * math.sin(angle)
    buf[i0:i0 + n, 0] += sig[:n] * gl
    buf[i0:i0 + n, 1] += sig[:n] * gr


def piano_celesta(freq, dur=2.2, bright=0.55):
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    env = (1.0 - np.exp(-t / 0.006)) * np.exp(-t / (0.65 + 0.55 * (440.0 / max(180.0, freq))))
    y = (
        1.00 * np.sin(2 * math.pi * freq * t)
        + 0.34 * bright * np.sin(2 * math.pi * 2.0 * freq * t) * np.exp(-t / 0.42)
        + 0.14 * bright * np.sin(2 * math.pi * 3.0 * freq * t) * np.exp(-t / 0.25)
        + 0.06 * bright * np.sin(2 * math.pi * 4.02 * freq * t) * np.exp(-t / 0.14)
    )
    return y * env


def bell_chime(freq, dur=1.8):
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    env = (1.0 - np.exp(-t / 0.003)) * np.exp(-t / 0.55)
    y = (
        0.85 * np.sin(2 * math.pi * freq * t)
        + 0.28 * np.sin(2 * math.pi * 2.756 * freq * t) * np.exp(-t / 0.22)
        + 0.16 * np.sin(2 * math.pi * 5.404 * freq * t) * np.exp(-t / 0.10)
    )
    return y * env


def warm_pad(freqs, t0, t1, amp=0.06):
    n = int((t1 - t0) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    atk = np.minimum(1.0, t / 0.85)
    rel = np.minimum(1.0, np.maximum(0.0, (t1 - t0 - t) / 0.95))
    env = (atk ** 1.4) * (rel ** 1.3)
    sig_l = np.zeros(n)
    sig_r = np.zeros(n)
    for idx, f in enumerate(freqs):
        det = 1.0 + 0.0022 * ((idx % 2) * 2 - 1)
        lfo = 1.0 + 0.08 * np.sin(2 * math.pi * (0.28 + 0.05 * idx) * t)
        sig_l += np.sin(2 * math.pi * f * t) * lfo + 0.18 * np.sin(2 * math.pi * 2 * f * t)
        sig_r += np.sin(2 * math.pi * f * det * t) * lfo + 0.18 * np.sin(2 * math.pi * 2 * f * det * t)
    s = np.stack([sig_l, sig_r], axis=1) * (env[:, None] * amp / len(freqs))
    return s


def heartbeat(amp=0.55, pitch=56.0):
    n = int(0.45 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    # Lub-dub double thump
    lub_f = pitch + 32.0 * np.exp(-t / 0.045)
    lub = np.sin(2 * math.pi * np.cumsum(lub_f) / SR) * np.exp(-((t - 0.045) / 0.036) ** 2)
    dub_f = (pitch * 0.92) + 26.0 * np.exp(-np.maximum(0.0, t - 0.16) / 0.04)
    dub = 0.68 * np.sin(2 * math.pi * np.cumsum(dub_f) / SR) * np.exp(-((t - 0.21) / 0.038) ** 2)
    return (lub + dub) * amp


def sparkle_whoosh(dur=0.95, f_lo=500.0, f_hi=2800.0, amp=0.14):
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(123)
    noise = rng.standard_normal(n)
    # Smooth soft shimmer envelope
    env = np.sin(math.pi * t / dur) ** 1.6
    # Modulated air sweep
    mod = np.sin(2 * math.pi * (f_lo + (f_hi - f_lo) * (t / dur) ** 1.2) * t * 0.5)
    band = moving_avg(noise, 10) - moving_avg(noise, 90)
    return (band * 2.2 + 0.08 * mod) * env * amp


def apply_reverb(stereo, wet=0.28):
    out = stereo.copy()
    taps = [(0.097, 0.36), (0.173, 0.28), (0.289, 0.21), (0.431, 0.15), (0.617, 0.10)]
    rev = np.zeros_like(stereo)
    for dt, g in taps:
        d = int(dt * SR)
        if d < N:
            rev[d:, 0] += stereo[:-d, 1] * g
            rev[d:, 1] += stereo[:-d, 0] * g
    # Soften tail highs
    rev[:, 0] = moving_avg(rev[:, 0], 14)
    rev[:, 1] = moving_avg(rev[:, 1], 14)
    return out * (1.0 - wet * 0.3) + rev * wet


def main():
    rng = np.random.default_rng(7)
    buf = np.zeros((N, 2), dtype=np.float64)

    # 1. Soft twilight rain drizzle & warm night air bed
    raw_l = rng.standard_normal(N)
    raw_r = rng.standard_normal(N)
    rain_l = (raw_l - moving_avg(raw_l, 22)) * 0.011
    rain_r = (raw_r - moving_avg(raw_r, 22)) * 0.011
    # Gentle low wind warmth
    wind_l = moving_avg(raw_l, 180) * 0.06
    wind_r = moving_avg(raw_r, 180) * 0.06
    bed_env = np.minimum(1.0, np.arange(N) / (0.8 * SR)) * np.minimum(1.0, (N - np.arange(N)) / (1.0 * SR))
    buf[:, 0] += (rain_l + wind_l) * bed_env
    buf[:, 1] += (rain_r + wind_r) * bed_env

    # 2. Dreamy Warm Pad Progression (Fmaj7 -> Dm7 -> Bbmaj7 -> Csus4/C -> Fmaj9)
    chords = [
        (0.0, 4.4, [53, 60, 64, 69], 0.11),   # Fmaj7
        (3.8, 8.2, [50, 57, 60, 65], 0.11),   # Dm7
        (7.6, 12.2, [46, 53, 57, 62], 0.12),  # Bbmaj7
        (11.6, 15.2, [48, 55, 60, 65], 0.14), # Csus4/C swell
        (14.4, 20.0, [53, 60, 64, 67, 72], 0.18), # Fmaj9 climax glow
    ]
    for t0, t1, notes, amp in chords:
        i0, i1 = int(t0 * SR), min(N, int(t1 * SR))
        p = warm_pad([midi_to_hz(m) for m in notes], t0, t1, amp=amp)
        n_add = min(i1 - i0, len(p))
        buf[i0:i0 + n_add] += p[:n_add]

    # 3. Tender Music-Box / Felt-Piano Melody (original romantic motif!)
    melody = [
        # Hook: curious wonder
        (0.20, 65, 0.22, -0.20), (0.65, 69, 0.20, -0.10), (1.15, 72, 0.25, 0.00),
        (1.65, 76, 0.24, 0.10), (2.25, 74, 0.20, 0.20),
        # Chase: light playful steps
        (2.85, 72, 0.21, -0.15), (3.35, 69, 0.20, -0.05), (3.95, 74, 0.23, 0.10),
        (4.45, 77, 0.22, 0.15), (4.95, 76, 0.20, 0.05), (5.50, 72, 0.22, -0.10),
        (6.05, 69, 0.20, 0.12),
        # Shy pause (girl turns!)
        (6.85, 70, 0.19, 0.22), (7.60, 69, 0.18, 0.12), (8.45, 65, 0.19, -0.08),
        (9.35, 67, 0.20, 0.15),
        # Girl's heart rises!
        (10.20, 69, 0.23, 0.22), (10.75, 72, 0.24, 0.14), (11.30, 76, 0.25, 0.04),
        (11.90, 77, 0.26, -0.08), (12.50, 79, 0.28, 0.00), (13.15, 81, 0.28, 0.10),
        # Climax twin-heart waltz!
        (14.00, 84, 0.30, 0.00), (14.55, 81, 0.26, -0.18), (15.05, 79, 0.25, 0.18),
        (15.60, 77, 0.26, -0.12), (16.15, 81, 0.28, 0.12), (16.75, 84, 0.32, 0.00),
        # Gentle loop settle back to F
        (17.55, 79, 0.22, 0.10), (18.25, 76, 0.19, -0.10), (18.95, 72, 0.17, 0.00),
    ]
    for t_s, m, g, pan in melody:
        add_stereo(buf, piano_celesta(midi_to_hz(m), dur=2.6, bright=0.62), t_s, gain=g, pan=pan)

    # Low soft piano bass notes supporting each phrase
    bass = [(0.15, 41, 0.20), (3.85, 38, 0.20), (7.65, 34, 0.20), (11.65, 36, 0.22), (14.05, 41, 0.26), (17.5, 41, 0.18)]
    for t_s, m, g in bass:
        add_stereo(buf, piano_celesta(midi_to_hz(m), dur=3.8, bright=0.18), t_s, gain=g, pan=0.0)

    # 4. Synced Heartbeats (1.15 Hz matching build_scene.py beat_phase!)
    beat_period = 1.0 / 1.15
    k = 0
    while k * beat_period < DUR - 0.5:
        bt = k * beat_period
        if bt < 2.2:
            amp = 0.42
        elif bt < 10.5:
            amp = 0.26
        elif bt < 17.5:
            amp = 0.36
        else:
            amp = 0.22
        add_stereo(buf, heartbeat(amp=amp, pitch=56.0), bt, gain=1.0, pan=-0.08 if bt < 10 else 0.0)
        k += 1

    # 5. Magical Synced Foley & Chime SFX
    # Ruby Heart POPS out at t = 1.2s
    add_stereo(buf, sparkle_whoosh(dur=0.85, f_lo=600, f_hi=3200, amp=0.18), 1.15, gain=1.0, pan=-0.35)
    for j, m in enumerate([77, 81, 84, 88]):
        add_stereo(buf, bell_chime(midi_to_hz(m), dur=1.4), 1.22 + j * 0.06, gain=0.13, pan=-0.3 + j * 0.12)

    # Playful bouncy chime pips as Ruby Heart hops across bench (2.2 .. 6.2s)
    for j, bt in enumerate([2.3, 3.3, 4.3, 5.3, 6.2]):
        add_stereo(buf, bell_chime(midi_to_hz(84 + (j % 3) * 2), dur=0.9), bt, gain=0.075, pan=-0.2 + j * 0.12)

    # Girl turns & Shy dip soft chime
    add_stereo(buf, bell_chime(midi_to_hz(79), dur=1.6), 6.95, gain=0.11, pan=0.35)

    # Girl's Rose-Gold Heart rises (10.0 .. 13.8s) -> Harp/Celesta ascending glissando!
    add_stereo(buf, sparkle_whoosh(dur=1.2, f_lo=450, f_hi=3600, amp=0.16), 9.95, gain=1.0, pan=0.35)
    for j, m in enumerate([69, 72, 74, 77, 79, 81, 84, 88]):
        add_stereo(buf, bell_chime(midi_to_hz(m), dur=1.5), 10.1 + j * 0.38, gain=0.11, pan=0.35 - j * 0.05)

    # Climax Twin-Heart Spiral Burst (14.0s)!
    add_stereo(buf, sparkle_whoosh(dur=1.6, f_lo=320, f_hi=4200, amp=0.22), 13.85, gain=1.0, pan=0.0)
    for j, m in enumerate([77, 81, 84, 88, 91, 93, 96]):
        add_stereo(buf, bell_chime(midi_to_hz(m), dur=2.2), 14.05 + j * 0.09, gain=0.14, pan=-0.45 + j * 0.15)
    # Soft emotional warm sub-bloom at 14.05s
    t_sub = np.arange(int(2.2 * SR), dtype=np.float64) / SR
    sub = np.sin(2 * math.pi * 65.4 * t_sub) * (1.0 - np.exp(-t_sub / 0.08)) * np.exp(-t_sub / 0.85) * 0.28
    add_stereo(buf, sub, 14.02, gain=1.0, pan=0.0)

    # Stereo reverb & gentle soft-clip limiter
    mix = apply_reverb(buf, wet=0.32)
    # Ensure exact clean loop tail fade (last 0.18s)
    fade_n = int(0.18 * SR)
    mix[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]
    mix[:int(0.06 * SR)] *= np.linspace(0.0, 1.0, int(0.06 * SR))[:, None]

    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.88
    mix = np.tanh(mix * 1.15) / math.tanh(1.15)

    os.makedirs(os.path.dirname(OUT_WAV), exist_ok=True)
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(OUT_WAV, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print(f"WROTE {OUT_WAV}: {N} frames ({DUR:.2f}s), peak={np.max(np.abs(mix)):.3f}")


if __name__ == "__main__":
    main()
