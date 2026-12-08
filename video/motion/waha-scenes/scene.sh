#!/usr/bin/env bash
# usage: bash scene.sh <name> check|snap "<times>"|render
# Copies scenes/<name>.html to index.html (the file the HyperFrames CLI reads), then runs the step.
set -e
cd "$(dirname "$0")"
export PATH="/c/Users/Main/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin:$PATH"
cp "scenes/$1.html" index.html
case "$2" in
  check)  npx hyperframes check . 2>&1 | grep -E "✗|⚠|error\(s\)|Check (passed|failed)|Invalid" ;;
  snap)   npx hyperframes snapshot --at "$3" 2>&1 | grep -o "[A-Z]:.*contact-sheet.jpg" ;;
  render) mkdir -p renders; npx hyperframes render . --skill=motion-graphics -q high -o "./renders/$1.mp4" 2>&1 | tail -1
          ffprobe -v error -show_entries format=duration -of csv=p=0 "renders/$1.mp4" ;;
esac
