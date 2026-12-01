#!/usr/bin/env python3
"""Ready-made animations for a video, from a small settings file (2026-12-01: on 035 the editor wrote these by hand
for the video: stick figures for the three types of founders, nine book covers popping in, a calendar).

  python3 editor/tools/scenes.py videos/NNN/edit/scenes.json --out videos/NNN/assets/anim [--only NAME]

scenes.json, one entry per animation (times in seconds from the animation's own start):
  {"founders": {"type": "figures", "dur": 4.7, "height": 330,
                "items": [{"kind": 1, "x": 920, "at": 0.0}, {"kind": 2, "x": 560, "at": 0.9},
                          {"kind": 3, "x": 260, "at": 1.8, "pulse": 3.9}]},
   "books": {"type": "covers", "dur": 2.5, "height": 320, "files": ["videos/NNN/assets/web/books/a.jpg", "..."]},
   "weeks": {"type": "calendar", "dur": 2.0, "month": "November", "year": 2026, "days": 30, "first": 0,
             "from": 1, "to": 30, "step": 0.05}}
- figures: drawn stick figures, kind 1 (small, a phone), 2 (taller, a shipped box), 3 (tallest, crown, money bag),
  0 (plain); x = the spot the creator points to (editor/tools/pointing.py), feet on the bottom of the box.
- covers: images popping in one after another in a row (books, apps), 5 to 10 of them.
- calendar: a month with days crossed off one after another.
Each renders to OUT/NAME/%05d.png (editor/anim.py): a timeline overlay {"file": "OUT/NAME/%05d.png", "start", "end",
"x": 0, "y": TOP, "w": 1080}, where TOP + height sits above the head or where the creator points.
"""
import argparse, base64, json, os, subprocess, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import anim  # noqa: E402
import sfconfig  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("spec"); ap.add_argument("--out", required=True); ap.add_argument("--only", nargs="*")
a = ap.parse_args()
spec = json.load(open(a.spec))
FF = sfconfig.load()["ffmpeg"]


def data_uri(path, h):
    jpg = subprocess.run([FF, "-v", "error", "-i", str(path), "-vf", f"scale=-2:{h}", "-f", "image2pipe", "-vcodec",
                          "mjpeg", "-q:v", "3", "-"], capture_output=True, check=True).stdout
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode()


for name, c in spec.items():
    if c.get("type") not in ("figures", "covers", "calendar"):
        raise SystemExit(f"{name}: type must be figures, covers or calendar")
    if c["type"] == "covers":
        c["images"] = [data_uri(f, 2 * c.get("cover_h", 196)) for f in c.get("files", [])]
        if not c["images"]:
            raise SystemExit(f"{name}: no files")
js = "const SPEC = " + json.dumps(spec) + ";\n" + (sfconfig.KIT / "editor" / "scenes_lib.js").read_text()
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
sf = out / "scenes.js"
sf.write_text(js)
for name, c in spec.items():
    if a.only and name not in a.only:
        continue
    od, n, dur = anim.render(sf, name, out, c.get("height", 440), c.get("fps", 30))
    print(f"{name}: {n} frames ({dur:.2f} s) -> {od}/%05d.png")
