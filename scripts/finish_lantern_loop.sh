#!/usr/bin/env bash
set -euo pipefail

ROOT="runs/horror_loop_9x16"
OUT="$ROOT/lantern_1rule_loop_9x16.mp4"
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Crisp 2x Lanczos upscale (540x960 -> 1080x1920) + subtle midnight grain + vignette
# + minimal 0.0-2.7s top safe-zone hook caption (leaves ending completely clean for seamless loop!)
VF="scale=1080:1920:flags=lanczos,"
VF+="noise=alls=6:allf=t+u,"
VF+="vignette=PI/4.8,"
VF+="drawtext=fontfile=$FONT:text='WAIT FOR THE 3RD SWING...':fontcolor=white@0.92:fontsize=50:"
VF+="borderw=4:bordercolor=black@0.75:x=(w-text_w)/2:y=220:"
VF+="alpha='if(lt(t,0.25),t/0.25,if(lt(t,2.2),1,if(lt(t,2.75),(2.75-t)/0.55,0)))',"
VF+="drawtext=fontfile=$FONT:text='12\\:00 AM':fontcolor=#9dffcb@0.78:fontsize=30:"
VF+="borderw=2:bordercolor=black@0.65:x=(w-text_w)/2:y=292:"
VF+="alpha='if(lt(t,0.35),t/0.35,if(lt(t,2.2),1,if(lt(t,2.75),(2.75-t)/0.55,0)))'"

ffmpeg -y -hide_banner \
  -framerate 24 -start_number 1 -i "$ROOT/frames/frame_%04d.png" \
  -i "$ROOT/sfx_16s.wav" \
  -vf "$VF" \
  -c:v libx264 -preset slow -crf 19 -pix_fmt yuv420p \
  -c:a aac -b:a 192k \
  -shortest -movflags +faststart \
  "$OUT"

echo "=== FFPROBE ==="
ffprobe -v error -show_entries format=duration,size \
  -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels \
  -of default=noprint_wrappers=1 "$OUT"

echo "=== LOUDNESS ==="
ffmpeg -y -hide_banner -i "$OUT" -af ebur128=framelog=quiet -f null - 2>&1 | grep -E "I:|LRA:"
ls -lh "$OUT"
