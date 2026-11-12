#!/bin/sh
# Photograph the tablet through OBS every INTERVAL seconds for TOTAL seconds: x910_photo_loop.sh <label> <total s> <interval s> <out dir>
# (obs_shot.py: see memory x910-camera-obs; never ffmpeg/AVFoundation).
label=$1; total=$2; interval=$3; out=$4
mkdir -p "$out"
out=$(cd "$out" && pwd)   # absolute: the loop changes directory for obs_shot.py
start=$(date +%s)
n=0
while [ $(( $(date +%s) - start )) -lt "$total" ]; do
  n=$((n + 1))
  ( cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$out/$label-$(printf %03d $n)-t$(( $(date +%s) - start )).png" >/dev/null 2>&1 )
  sleep "$interval"
done
echo "photos: $n in $out"
