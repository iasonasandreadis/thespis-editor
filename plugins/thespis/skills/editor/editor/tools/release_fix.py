#!/usr/bin/env python3
"""Pull late word releases back into the cut (run after flow_cut.py, before captions).

  python3 editor/tools/release_fix.py videos/NNN/edit/timeline.json [--window 0.12] [--dry]

A word-final t/k/p/d is a closure (near silence, 40-110 ms) and then a short burst. With strict settings
(013, 2026-11-12: --quiet-db -38) the cut can land in the closure and drop the burst ("smart," lost its t at 11.58 s).
For every out-point (and, mirrored, every in-point): if within WINDOW after it there is a burst >= -46 dB broadband
or >= -52 dB in the 3.5 kHz band, every frame up to it is below -35 dB (a release, never the next word's vowel),
and 30 ms of quiet follow it, the out-point moves to the burst's end + 20 ms. It never crosses the next segment of the
same source. Reads the envelope caches written by flow_cut.py.
"""
import argparse, hashlib, json, os

ap = argparse.ArgumentParser()
ap.add_argument("timeline"); ap.add_argument("--window", type=float, default=0.12); ap.add_argument("--dry", action="store_true")
a = ap.parse_args()
tl = json.load(open(a.timeline))
wd = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(a.timeline))), "work")
E = {}
for k, src in tl["sources"].items():
    h = hashlib.md5(os.path.abspath(src).encode()).hexdigest()[:10]
    E[k] = (json.load(open(f"{wd}/env10ms_{h}.json")), json.load(open(f"{wd}/envhf10ms_{h}.json")))
W = int(round(a.window * 100))
segs = tl["segments"]; fixed = []
for n, s in enumerate(segs):
    e, hf = E[s["src"]]
    burst = lambda i: 0 <= i < len(e) and (e[i] >= -46 or hf[i] >= -52)
    # after the out-point
    if not s.get("final"):
        o = int(round(s["out"] * 100))
        nxt = [t["in"] for t in segs if t["src"] == s["src"] and t["in"] >= s["out"]]
        lim = min([int(round(x * 100)) for x in nxt] + [o + W + 10])   # never into the next kept piece
        hits = [i for i in range(o, min(o + W, lim)) if burst(i)]
        if hits:
            last = hits[-1]
            while last + 1 < lim and burst(last + 1):   # the burst may run past the search window
                last += 1
            ok = all(e[i] < -35 for i in range(o, last + 1)) and all(not burst(i) for i in range(last + 1, last + 4))
            if ok and last + 2 <= lim:
                new = round((last + 1) / 100 + 0.02, 3)
                if new > s["out"]:
                    fixed.append(f"out {s['out']:.3f} -> {new:.3f} (burst {o / 100:.2f}-{(last + 1) / 100:.2f})"); s["out"] = new
    # before the in-point (a word-initial burst separated from its vowel, e.g. the 'k' in 'crazy')
    if n > 0:
        i0 = int(round(s["in"] * 100))
        prv = [t["out"] for t in segs if t["src"] == s["src"] and t["out"] <= s["in"]]
        lo = max([int(round(x * 100)) for x in prv] + [i0 - 6])
        hits = [i for i in range(lo, i0) if burst(i)]
        if hits:
            first = hits[0]
            ok = all(e[i] < -35 for i in range(first, i0)) and all(not burst(i) for i in range(max(0, first - 3), first))
            if ok:
                new = round(first / 100 - 0.02, 3)
                if new < s["in"]:
                    fixed.append(f"in {s['in']:.3f} -> {new:.3f}"); s["in"] = new
for f in fixed: print(f)
print(len(fixed), "edges moved")
if not a.dry and fixed:
    tl.setdefault("history", []).append({"release_fix": "; ".join(fixed)})
    json.dump(tl, open(a.timeline, "w"), indent=2, ensure_ascii=False)
