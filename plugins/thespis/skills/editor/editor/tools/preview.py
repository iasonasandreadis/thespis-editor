#!/usr/bin/env python3
"""Show a version to the creator: opens it (QuickTime Player on a Mac) and saves a strip of six stills next to it.

    python3 editor/tools/preview.py output/v1/video.mp4 [--no-open]

Prints the strip's path. Skip it when the video came from the Thespis app: the app shows every version itself.
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kitpaths import FFMPEG, FFPROBE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--no-open", action="store_true", help="only make the strip")
a = ap.parse_args()
if not os.path.isfile(a.video):
    sys.exit(f"No video at {a.video}")
dur = float(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.video],
                           capture_output=True, text=True).stdout.strip() or 0)
if dur <= 0:
    sys.exit("Couldn't read the video's length.")
out = os.path.splitext(a.video)[0] + "-preview.png"
# Six stills spread over the video, side by side, 320 px tall.
vf = f"fps={6 / dur:.6f},scale=-2:320,tile=6x1:padding=8:color=black"
subprocess.run([FFMPEG, "-v", "error", "-y", "-i", a.video, "-vf", vf, "-frames:v", "1", out], check=True)
if not a.no_open and sys.platform == "darwin":
    subprocess.run(["open", a.video], check=False)
print(out)
