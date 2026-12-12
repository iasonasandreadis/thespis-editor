#!/usr/bin/env python3
"""Where the creator points, for the whole cut (2026-12-01, video 035: Jay pointed at two spots for "uni or a
startup", three for the three types of founders and three for the subjects, and v1 put every picture in the middle;
"I want the pictures to be on those areas").

  python3 editor/tools/pointing.py videos/NNN/edit/timeline.json [--fps 10]

Takes the kept segments of the timeline (with their punch-in crops), looks at --fps frames a second of each with
Apple Vision's hand pose (editor/bin/handpose), and finds every moment an index finger is held out at one spot.
Prints one line per spot, in output time and output pixels (1080x1920), with the words said meanwhile, and writes
edit/pointing.json: {"spots": [{"start", "end", "x", "y", "hand", "words", "picture": [x, y, w, h]}], "runs": [...]}.
"picture" is a box for a small picture right above the fingertip, inside the safe zone. A run is spots pointed at
one after another (a list: "this one… this one… and this one"): each item goes on its own spot, appears when the
finger gets there, and they stay together.
Run it once the cut is final (after the dead-space tools), and again whenever the cut changes.
"""
import argparse, json, math, os, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfe  # noqa: E402

HANDPOSE = sfe.EDITOR / "bin" / "handpose"
SW, SH = 540, 960  # frames are looked at this size, then mapped to the output size

ap = argparse.ArgumentParser()
ap.add_argument("timeline")
ap.add_argument("--fps", type=float, default=10)
ap.add_argument("--out")
a = ap.parse_args()
LOW = 0.62  # a hand held out below this share of the frame's height is a gesture (the mic hand, a shrug), not pointing

tlp = sfe.rel(a.timeline)
tl = sfe.load_json(tlp)
W, H = tl.get("output", {}).get("width", 1080), tl.get("output", {}).get("height", 1920)
fps = sfe.out_fps(tl)
segs = sfe.plan_segments(tl, fps)
fit = tl.get("output", {}).get("fit", "cover")
lay = sfe.CFG.get("layout", {})
TOP = lay.get("top", 320)
sx, sy = W / SW, H / SH


def clock(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def frames():
    """[(output time, png path)] for every kept segment, sampled at --fps."""
    info = {}
    out = []
    td = Path(tempfile.mkdtemp(prefix="pointing-"))
    for k, s in enumerate(segs):
        src = sfe.rel(tl["sources"][s["src"]])
        if s["src"] not in info:
            info[s["src"]] = sfe.inspect_media(src)["video"]
        dur = s["v_out"] - s["v_in"]
        if dur < 0.05:
            continue
        # crop and scale first, then the colour conversion on the small frame (much faster on 4K HDR)
        conv = sfe.source_conversion(info[s["src"]], "sdr", f"take {s['src']}")
        vf = f"{sfe.seg_crop(s)}{sfe.geom(SW, SH, fit)}{conv},fps={a.fps}"
        d = td / f"s{k:03d}"
        d.mkdir()
        sfe.run([sfe.FFMPEG, "-v", "error", "-y", "-ss", f"{s['v_in']:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
                 "-vf", vf, "-start_number", "0", str(d / "%04d.png")])
        for f in sorted(d.glob("*.png")):
            out.append((s["out_start"] + int(f.stem) / a.fps, f))
    return out, td


def hands(files):
    res = {}
    for i in range(0, len(files), 400):
        part = files[i:i + 400]
        p = subprocess.run([str(HANDPOSE)] + [str(f) for _, f in part], capture_output=True, text=True)
        for line in p.stdout.splitlines():
            try:
                j = json.loads(line)
            except ValueError:
                continue
            res[j["file"]] = j.get("hands", [])
    return [(t, res.get(str(f), [])) for t, f in files]


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def pointing_tip(hd):
    """The index fingertip of a hand held out pointing, in output pixels, or None. Pointing: the index finger is
    straight (its tip well past its middle joint, seen from the wrist or knuckle) and reaches further than the middle
    finger (a fist with one finger out, not an open hand or the hand holding the mic)."""
    tip, pip = hd.get("tip"), hd.get("pip")
    if not tip or not pip:
        return None
    base = hd.get("wrist") or hd.get("mcp")
    if not base:
        return None
    straight = dist(base, tip) > 1.25 * dist(base, pip) and dist(pip, tip) > 6
    mt = hd.get("mtip")
    beyond = mt is None or dist(base, mt) < 0.85 * dist(base, tip)
    if not (straight and beyond):
        return None
    return (tip[0] * sx, tip[1] * sy)


def spots(samples):
    """Holds: the fingertip staying at one place for at least 0.2 s."""
    step = 1 / a.fps
    tracks = []  # each: list of (t, x, y)
    for t, hs in samples:
        for hd in hs:
            p = pointing_tip(hd)
            if not p:
                continue
            best = None
            for tr in tracks:
                lt, lx, ly = tr[-1]
                if 0 < t - lt <= 2.5 * step and dist((lx, ly), p) < 160 and (best is None or dist(best[-1][1:], p) > dist((lx, ly), p)):
                    best = tr
            if best is not None and best[-1][0] < t:
                best.append((t, p[0], p[1]))
            else:
                tracks.append([(t, p[0], p[1])])
    out = []
    for tr in tracks:
        # split each track where the finger moves fast (sweeping to the next spot)
        run = [tr[0]]
        for prev, cur in zip(tr, tr[1:]):
            if dist(prev[1:], cur[1:]) / max(step, cur[0] - prev[0]) > 700:  # px/s in output pixels
                out.append(run)
                run = []
            run.append(cur)
        out.append(run)
    held = []
    for r in out:
        if r[-1][0] - r[0][0] < 0.19:
            continue
        xs, ys = sorted(p[1] for p in r), sorted(p[2] for p in r)
        held.append({"start": round(r[0][0], 2), "end": round(r[-1][0] + step, 2),
                     "x": round(xs[len(xs) // 2]), "y": round(ys[len(ys) // 2])})
    held.sort(key=lambda s: s["start"])
    # one spot held while the finger wobbles: merge spots close in time and place
    merged = []
    for h in held:
        m = merged[-1] if merged else None
        if m and h["start"] - m["end"] <= 0.3 and dist((m["x"], m["y"]), (h["x"], h["y"])) < 110:
            m["end"] = h["end"]
            continue
        merged.append(dict(h))
    return merged


def words_between(t0, t1):
    items = tl.get("captions", {}).get("items") or []
    return " ".join(c["text"] for c in items if c["end"] > t0 and c["start"] < t1).strip()


def picture_box(x, y, w=300, h=300):
    """A small picture right above the fingertip, kept inside the safe zone and left of the buttons."""
    right = W - lay.get("right_clear", 130)
    bx = min(max(16, x - w // 2), right - w)
    by = max(TOP, y - 24 - h)
    return [int(bx), int(by), w, h]


def not_checked(why):
    """Off a Mac there's no hand tracking: say so, and leave an empty list so nothing downstream breaks."""
    out = Path(a.out) if a.out else tlp.parent / "pointing.json"
    sfe.save_json(out, {"timeline": str(a.timeline), "fps": a.fps, "size": [W, H], "spots": [], "runs": [], "low_gestures": [],
                        "not_checked": why})
    print(f"NOT CHECKED: {why}. Watch the cut for where they point, and place those pictures by eye.")
    print("->", out)


def main():
    if not sfe.ON_MAC:
        return not_checked("finding where they point needs a Mac")
    if not HANDPOSE.exists():
        raise SystemExit(f"Missing {HANDPOSE}: build it with swiftc -O editor/handpose.swift -o editor/bin/handpose")
    files, td = frames()
    try:
        try:
            samples = hands(files)
        except OSError:  # an Apple silicon program on another Mac
            return not_checked("the hand helper doesn't run on this computer")
    finally:
        subprocess.run(["rm", "-rf", str(td)])
    allsp = spots(samples)
    sp = [s for s in allsp if s["y"] < LOW * H]
    low = [s for s in allsp if s["y"] >= LOW * H]
    for s in sp:
        s["words"] = words_between(s["start"], s["end"])
        s["picture"] = picture_box(s["x"], s["y"])
        s["where"] = ("left" if s["x"] < W / 3 else "right" if s["x"] > 2 * W / 3 else "centre") + \
                     (" above the head" if s["y"] < H * 0.4 else "")
    # runs: spots one after another with at most 1.2 s between them
    runs, cur = [], []
    for s in sp:
        if cur and s["start"] - cur[-1]["end"] > 1.2:
            runs.append(cur)
            cur = []
        cur.append(s)
    if cur:
        runs.append(cur)
    runs = [{"start": r[0]["start"], "end": r[-1]["end"], "spots": len(r)} for r in runs if len(r) > 1]
    out = Path(a.out) if a.out else tlp.parent / "pointing.json"
    sfe.save_json(out, {"timeline": str(a.timeline), "fps": a.fps, "size": [W, H], "spots": sp, "runs": runs,
                        "low_gestures": low})
    if not sp:
        print("No pointing found.")
    for s in sp:
        print(f"{clock(s['start'])}-{clock(s['end'])}  points {s['where']} at ({s['x']}, {s['y']})"
              f"{'  on: ' + repr(s['words']) if s['words'] else ''}")
    for r in runs:
        print(f"run {clock(r['start'])}-{clock(r['end'])}: {r['spots']} spots one after another (a list: one item per spot)")
    print("->", out)


main()
