#!/bin/sh
# Make the share picture and share video for /articles from articles/og.html.
#
#     python3 -m http.server 8767 &      (from the repo's root)
#     sh articles/og_make.sh             -> articles/og.jpg, articles/og.mp4
#
# og.jpg  the page as it stands: letterbox, the clean still (loop-still.png), the words.
# og.mp4  the same picture with the loop playing: the letterbox under it, the words over it.
#         The loop is articles/loop.webm (1080 square, see-through, 3 s), drawn exactly where
#         og.html draws the still (.og-loop: 960 square at 150, -170). Change one, change the other.
#         Plain SDR H.264, no sound, so every link preview that plays video can play it.
set -e
cd "$(dirname "$0")"
URL=${URL:-http://localhost:8767/articles/og.html}
CHROME=${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}
T=$(mktemp -d)
shoot() { "$CHROME" --headless=new --hide-scrollbars --window-size=1200,630 --virtual-time-budget=6000 $3 --screenshot="$T/$2.png" "$URL$1" 2>/dev/null; }

shoot "" whole
ffmpeg -v error -y -i "$T/whole.png" -q:v 2 og.jpg

shoot "?layer=back" back
shoot "?layer=front" front --default-background-color=00000000
# two turns of the 3 s loop would also loop cleanly; one keeps the file small
ffmpeg -v error -y -loop 1 -framerate 30 -i "$T/back.png" -c:v libvpx-vp9 -i loop.webm -loop 1 -framerate 30 -i "$T/front.png" \
  -filter_complex "[1:v]scale=960:960:flags=lanczos[l];[0:v][l]overlay=150:-170:shortest=1[a];[a][2:v]overlay=0:0,format=yuv420p[v]" \
  -map "[v]" -t 3 -r 30 -c:v libx264 -profile:v high -crf 20 -preset slow -movflags +faststart -an "${OUT:-og.mp4}"
rm -r "$T"
