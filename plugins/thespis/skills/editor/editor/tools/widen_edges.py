#!/usr/bin/env python3
"""Give each line of a line-level timeline generous edges before `flow_cut.py --preset tight|lite`.

  python3 editor/tools/widen_edges.py videos/NNN/edit/timeline_lines.json videos/NNN/edit/timeline.json [--pre 0.12] [--post 0.18]

Each segment's in-point moves up to PRE earlier and its out-point up to POST later, but never closer than 40 ms to
neighbouring speech (10 ms RMS > -44 dB pieces, split at >= 70 ms of quiet), so the previous/next take is never pulled in.
The first in-point and any segment marked "final" keep their out-point. flow_cut's word-edge logic then sees each
word's whole decay, fricative and t/k release and trims the joins precisely (2026-11-10, video 010: tight edges from
take_pieces cut the release of "lot." / "start."). Works with several sources; audio is read from each source file.
"""
import argparse, array, json, math, subprocess

ap = argparse.ArgumentParser()
ap.add_argument("lines"); ap.add_argument("out")
ap.add_argument("--pre", type=float, default=0.12); ap.add_argument("--post", type=float, default=0.18)
a = ap.parse_args()
from kitpaths import FFMPEG as FF
tl = json.load(open(a.lines))
envs = {}
def env(k):
    if k not in envs:
        raw = subprocess.run([FF, "-v", "error", "-i", tl["sources"][k], "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                             capture_output=True, check=True).stdout
        x = array.array("h", raw)
        envs[k] = [10 * math.log10(sum(v * v for v in x[i:i + 160]) / 160 / 32768 ** 2 + 1e-12) for i in range(0, len(x) - 160, 160)]
    return envs[k]
def pieces(k, t0, t1, thr=-44, minp=7):
    e = env(k); sp, cur, q = [], None, 0
    for i in range(max(0, int(t0 * 100)), min(len(e), int(t1 * 100))):
        if e[i] > thr:
            if cur is None: cur = [i, i]
            cur[1] = i + 1; q = 0
        elif cur:
            q += 1
            if q >= minp: sp.append(cur); cur = None; q = 0
    if cur: sp.append(cur)
    return [(p[0] / 100, p[1] / 100) for p in sp if p[1] - p[0] > 6]
for n, s in enumerate(tl["segments"]):
    ps = pieces(s["src"], s["in"] - 1.5, s["out"] + 1.5)
    prev = [p[1] for p in ps if p[1] <= s["in"] + 0.005]
    nxt = [p[0] for p in ps if p[0] >= s["out"] - 0.005]
    i0, o0 = s["in"], s["out"]
    if n > 0:
        s["in"] = round(max(s["in"] - a.pre, (max(prev) + 0.04) if prev else -1, 0.0), 3)
    if not s.get("final"):
        s["out"] = round(min(s["out"] + a.post, (min(nxt) - 0.04) if nxt else 9e9), 3)
    print(f"{s['src']} {i0:8.2f}-{o0:8.2f} -> {s['in']:8.3f}-{s['out']:8.3f}")
json.dump(tl, open(a.out, "w"), indent=2, ensure_ascii=False)
