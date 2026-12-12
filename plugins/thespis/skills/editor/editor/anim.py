#!/usr/bin/env python3
"""Deterministic motion-graphics renderer (headless Chrome -> transparent PNG sequence).

A scene file defines `SCENES = {name: {dur: seconds, draw(t, root)}}`. draw() builds the DOM for time t
into a 1080 x H box; no CSS animations or timers, so every frame is reproducible. Many frames are laid out
on one tall page, screenshotted once, and split with FFmpeg `untile`.

Usage: python3 editor/anim.py SCENES.js NAME --out DIR [--height 440] [--fps 30] [--only N]
Output: DIR/NAME/%05d.png (one per output frame) for timeline overlays {"file": ".../NAME/%05d.png"}.
"""
import argparse
import base64
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import sfconfig

ROOT = sfconfig.KIT
CFG = sfconfig.load()
FF = CFG["ffmpeg"]
PER_SHEET = 24


def capcut_faces():
    """The caption/bold fonts from config.json, embedded under the family name "Captions"."""
    css = []
    for key, weight in (("caption", 500), ("bold", 700)):
        fn = CFG["fonts"][key]["file"]
        path = next((sfconfig.kit_path(d) / fn for d in CFG["font_dirs"] if (sfconfig.kit_path(d) / fn).exists()), None)
        if path is None:
            sys.exit(f"{fn} not found in {CFG['font_dirs']}; no substitute font is used")
        b = base64.b64encode(path.read_bytes()).decode()
        fmt = "truetype" if fn.lower().endswith(".ttf") else "opentype"
        css.append(f'@font-face{{font-family:"Captions";font-weight:{weight};src:url(data:font/{fn[-3:]};base64,{b}) format("{fmt}")}}')
    return "\n".join(css)


def page(lib, scene_js, name, times, h):
    f = {"family": "Captions"}
    face = capcut_faces()
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{face}
html,body{{margin:0;padding:0;background:transparent;width:1080px;height:{len(times) * h}px;overflow:hidden}}
.box{{position:absolute;left:0;width:1080px;height:{h}px;overflow:hidden;font-family:"{f['family']}",sans-serif;
-webkit-font-smoothing:antialiased}} #report{{display:none}}
</style></head><body><pre id="report"></pre><script>{lib}</script><script>{scene_js}</script><script>
document.fonts.load('600 40px "{f['family']}"').then(() => {{
  const S = SCENES[{json.dumps(name)}], times = {json.dumps(times)};
  times.forEach((t, i) => {{
    const b = document.createElement('div'); b.className = 'box'; b.style.top = (i * {h}) + 'px';
    document.body.appendChild(b); S.draw(t, b, {h});
  }});
  document.getElementById('report').textContent = JSON.stringify({{ok: document.fonts.check('600 40px "{f['family']}"')}});
}});
</script></body></html>"""


def chrome(args, prof):
    return subprocess.run([CFG["chrome"], "--headless=new", *sfconfig.chrome_flags(), f"--user-data-dir={prof}", *CFG["chrome_flags"],
                           "--virtual-time-budget=8000", *args], capture_output=True, text=True)


def duration(scene_js, lib, name, prof, tmp):
    p = Path(tmp) / "dur.html"
    p.write_text(f"<script>{lib}</script><script>{scene_js}</script><script>document.write("
                 f"'<pre id=d>'+SCENES[{json.dumps(name)}].dur+'</pre>')</script>")
    m = re.search(r"<pre id=\"?d\"?>([\d.]+)</pre>", chrome(["--dump-dom", p.as_uri()], prof).stdout)
    if not m:
        raise SystemExit(f"scene {name!r} not found or has no dur")
    return float(m.group(1))


def render(scene_file, name, out, h=440, fps=30, only=None):
    lib = (ROOT / "editor" / "anim_lib.js").read_text()
    scene_js = Path(scene_file).read_text()
    od = Path(out) / name
    if od.exists():
        shutil.rmtree(od)
    od.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as prof, tempfile.TemporaryDirectory() as tmp:
        dur = duration(scene_js, lib, name, prof, tmp)
        n = math.ceil(dur * fps - 1e-6)
        idx = list(range(n)) if only is None else [only]
        for s0 in range(0, len(idx), PER_SHEET):
            chunk = idx[s0:s0 + PER_SHEET]
            times = [i / fps for i in chunk]
            pg = Path(tmp) / f"p{s0}.html"
            pg.write_text(page(lib, scene_js, name, times, h))
            dom = chrome(["--dump-dom", pg.as_uri()], prof).stdout if s0 == 0 else ""
            if s0 == 0 and '"ok":true' not in dom:
                raise SystemExit("TikTok Sans did not load in the animation page")
            sheet = Path(tmp) / f"s{s0}.png"
            chrome(["--default-background-color=00000000", f"--window-size=1080,{len(chunk) * h}",
                    f"--screenshot={sheet}", pg.as_uri()], prof)
            subprocess.run([FF, "-v", "error", "-y", "-i", sheet, "-vf", f"untile=1x{len(chunk)}",
                            "-start_number", str(chunk[0] + 1), str(od / "%05d.png")], check=True)
            print(f"  {name}: frames {chunk[0] + 1}-{chunk[-1] + 1}/{n}", file=sys.stderr)
    return od, n, dur


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenes"); ap.add_argument("name", nargs="+"); ap.add_argument("--out", required=True)
    ap.add_argument("--height", type=int, default=440); ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--only", type=int, help="render one frame index (preview)")
    a = ap.parse_args()
    for nm in a.name:
        od, n, dur = render(a.scenes, nm, a.out, a.height, a.fps, a.only)
        print(f"{nm}: {n} frames ({dur:.3f}s) -> {od}")
