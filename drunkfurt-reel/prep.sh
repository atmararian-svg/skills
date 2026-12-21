#!/usr/bin/env bash
# Turn a screen recording into the clip the reel cuts from: crop the recording outline, 1920 wide, 30 fps,
# a keyframe every 8 frames so the renderer can seek to any frame quickly.
#   ./prep.sh "Запись экрана.mp4"   ->  assets/rec.mp4
set -euo pipefail
mkdir -p assets
ffmpeg -v error -y -i "$1" -vf "crop=iw-28:ih-28:14:14,scale=1920:-2,fps=30" -an \
  -c:v libx264 -preset medium -crf 15 -g 8 -keyint_min 8 -pix_fmt yuv420p assets/rec.mp4
echo "wrote assets/rec.mp4"
