#!/usr/bin/env python3
"""The last pass of the dead-space recipe: every cut between takes trimmed to the words, and the pauses inside a take
kept short (2026-12-01, video 035: v1 passed the dead-space check and Jay still found it "full of dead space… it
messes up the whole flow of the video and makes it boring"; this pass made v2 and v3, which he approved).

  python3 editor/tools/trim_joins.py videos/NNN/edit/timeline.json [OUT.json]

Run after flow_cut.py --preset snappy and release_fix.py. Works on 10 ms loudness of each source (broadband, and a
3.5 kHz band that hears the hiss of s, sh, f, th and the burst of t, k, p):
- At every cut (between takes, and where flow_cut shortened a pause inside one): the start skips quiet and lone clicks (a burst of one or two
  windows with quiet after it) and keeps at most 0.07 s of the low sound before the word's voiced part (an f, h, th);
  the end skips quiet and keeps at most 0.12 s of the word's low ending, and the whole t/k/p release burst after it.
  What's left of the quiet tail, the breath and the click goes.
- Inside a segment: a quiet run of 0.09 s or more (no hiss) is shortened to 0.05 s; the piece after it is marked
  pause_ok (it continues the take).
Quiet: 14 dB under the voice for pauses and 12 dB under it for the low sound at the cuts (the voice = the 75th
percentile of the source's 10 ms levels), and never under the room's floor plus 6 dB. On 035 (voice -28.5 dB, floor
-57 dB) that's the -42 / -40 dB lines that made v3. Hiss: the 3.5 kHz band 20 dB over its floor.
Every word must stay whole: re-transcribe each cut afterwards (sfe.py qa does), and listen to the joins.
"""
import argparse, array, hashlib, json, math, os, subprocess
from kitpaths import FFMPEG

ap = argparse.ArgumentParser()
ap.add_argument("timeline"); ap.add_argument("out", nargs="?")
ap.add_argument("--pause-under", type=float, default=14, help="quiet inside a take: dB under the voice")
ap.add_argument("--join-under", type=float, default=12, help="low sound at a cut: dB under the voice")
ap.add_argument("--hiss-over", type=float, default=20, help="hiss: dB over the 3.5 kHz band's floor")
ap.add_argument("--min-pause", type=float, default=0.09); ap.add_argument("--keep", type=float, default=0.05)
ap.add_argument("--lead", type=float, default=0.07); ap.add_argument("--tail", type=float, default=0.12)
ap.add_argument("--pad", type=float, default=0.01)
a = ap.parse_args()


def envelope(src, work, hp):
    """10 ms levels in dB (cached in the video's work folder under the same names flow_cut.py uses)."""
    tag = ("envhf10ms_" if hp else "env10ms_") + hashlib.md5(os.path.abspath(src).encode()).hexdigest()[:10] + ".json"
    cp = os.path.join(work, tag)
    if os.path.exists(cp):
        return json.load(open(cp))
    sr = 32000 if hp else 16000
    af = ["-af", "highpass=f=3500,highpass=f=3500"] if hp else []
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", src, "-map", "0:a:0", *af, "-f", "s16le", "-ac", "1", "-ar",
                          str(sr), "-"], capture_output=True, check=True).stdout
    x = array.array("h", raw)
    n = sr // 100
    e = [round(10 * math.log10(sum(v * v for v in x[i:i + n]) / n / 32768 ** 2 + 1e-12), 2)
         for i in range(0, len(x) - n, n)]
    if os.path.isdir(work):
        json.dump(e, open(cp, "w"))
    return e


tl = json.load(open(a.timeline))
work = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(a.timeline))), "work")
os.makedirs(work, exist_ok=True)
lv = {}
for k, src in tl["sources"].items():
    if not any(s["src"] == k for s in tl["segments"]):
        continue
    e, h = envelope(src, work, False), envelope(src, work, True)
    s_e, s_h = sorted(e), sorted(h)
    floor, voice, hfl = s_e[len(s_e) // 20], s_e[int(len(s_e) * 0.75)], s_h[len(s_h) // 20]
    T = max(voice - a.pause_under, floor + 6)
    TJ = max(voice - a.join_under, floor + 6)
    HF = hfl + a.hiss_over
    lv[k] = (e, h, T, TJ, HF)
    print(f"{k}: voice {voice:.1f} dB, floor {floor:.1f} dB: pauses under {T:.1f} dB, cuts under {TJ:.1f} dB, "
          f"hiss over {HF:.1f} dB")

PAD, LEADF, TAILF = int(round(a.pad * 100)), int(round(a.lead * 100)), int(round(a.tail * 100))
MINP, KEEP = a.min_pause, a.keep
segs = tl["segments"]
out = []
for n, s in enumerate(segs):
    e, h, T, TJ, HF = lv[s["src"]]
    last = min(len(e), len(h)) - 1
    quiet = lambda i: e[i] < T and h[i] < HF
    low = lambda i: e[i] < TJ
    jq = lambda i: e[i] < TJ and h[i] < HF
    a_, b_ = int(round(s["in"] * 100)), min(int(round(s["out"] * 100)), last)
    # every cut, also where flow_cut only shortened a pause inside a take (the approved 035 cut did both)
    join_in = n > 0
    join_out = n + 1 < len(segs) and not s.get("final")
    if join_in:
        i = a_
        while i < b_ - 5 and i - a_ < 30:
            if jq(i):
                i += 1
            elif not low(i) or h[i] >= HF:
                burst = 1 if all(jq(x) for x in range(i + 1, i + 4)) else \
                    2 if all(jq(x) for x in range(i + 2, i + 5)) else 0
                if burst and i + burst + 3 < b_:
                    i += burst  # a lone click before the line
                    continue
                break
            else:
                break
        v = i
        while v < b_ - 1 and low(v):
            v += 1
        a_ = max(a_, max(i, v - LEADF) - PAD)
    if join_out:
        j = b_ - 1
        while j > a_ + 5 and jq(j) and b_ - j < 30:
            j -= 1
        v = j
        while v > a_ + 5 and low(v):
            v -= 1
        nb = min(j + 1, v + 1 + TAILF)
        rel = [x for x in range(nb, j + 1) if h[x] >= HF + 8]  # a t/k/p release after the closure: keep it whole
        if rel:
            nb = min(j + 1, rel[-1] + 2)
        b_ = min(b_, nb + PAD)
    pieces, cur, i = [], a_, a_
    while i < b_:
        if quiet(i):
            k = i
            while k < b_ and quiet(k):
                k += 1
            if (k - i) / 100 >= MINP and i > a_ and k < b_:
                half = int(KEEP * 100 / 2)
                pieces.append((cur, i + half))
                cur = k - (int(KEEP * 100) - half)
            i = k
        else:
            i += 1
    pieces.append((cur, b_))
    for m, (x, y) in enumerate(pieces):
        if y - x < 3:
            continue
        seg = {**s, "in": round(x / 100, 3), "out": round(y / 100, 3)}
        if m > 0:
            seg["pause_ok"] = True
        if m < len(pieces) - 1:
            seg.pop("final", None)
        out.append(seg)
tl.setdefault("history", []).append({"trim_joins": vars(a), "segments_before": segs})
tl["segments"] = out
dst = a.out or a.timeline
json.dump(tl, open(dst, "w"), indent=1)
tot0 = sum(s["out"] - s["in"] for s in segs)
tot1 = sum(s["out"] - s["in"] for s in out)
print(f"{len(segs)} -> {len(out)} segments, {tot0:.2f} s -> {tot1:.2f} s -> {dst}")
