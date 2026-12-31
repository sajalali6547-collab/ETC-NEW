# The Runaway Heart (9:16 Love Story Short)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/sajalali6547-collab/ETC-NEW/blob/main/films/the_runaway_heart/runaway_heart_colab_ltx.ipynb)

Zero-dialogue 9:16 romantic short inspired by *In a Heartbeat*.

## 1-Click Real Character Animation (Free Google Colab T4)
1. Click the **Open In Colab** badge above.
2. Go to **Runtime → Change runtime type → T4 GPU**.
3. Click **Runtime → Run all**.
4. Cell 2 automatically downloads `colab_assets.zip` (6 watermark-free `576×1024` Pixar-style scenes + `master.wav` `-14 LUFS` soundtrack).
5. Cell 3–4 animate all 6 scenes with **`Lightricks/LTX-Video`**, and Cell 5 stitches them with `0.25s` crossfades, `lanczos` upscale to `1080×1920`, and auto-downloads `the_runaway_heart_animated_1080x1920.mp4`.

## Files
- `runaway_heart_colab_ltx.ipynb` — Google Colab notebook (`Lightricks/LTX-Video`, free T4 friendly)
- `colab_assets.zip` — 6 clean `576×1024` scene PNGs + mastered `20.0s` `-14 LUFS` `master.wav`
- `park_scene.sculta` — Watertight 12-part Sculta 0.6.0 park bench, Victorian streetlamp & balustrade
- `build_scene.py` — Blender 4.0.2 EEVEE animation script
- `compose_reel.py` — 1080×1920 Ken Burns + glowing particles reel compositor
- `make_audio.py` — Procedural 48 kHz stereo romantic music-box/piano + heartbeat + chimes synthesizer
