#!/usr/bin/env python3
"""Audit every cut edge of a timeline after flow_cut.py (run it first: it writes the envelope caches this reads).

  python3 editor/tools/edge_audit.py videos/NNN/edit/timeline.json

Per segment: quiet lead-in / tail inside the segment (ms) and any sound just outside each edge (broadband >= -46 dB or
high-band hiss >= high floor + 17 dB). "<- after" / "<- before" = sound within 60 ms outside the cut: listen there, it may
be a clipped release, fricative or breath (or a lip click, which is fine to leave out).
"""
import hashlib, json, os, sys

tl = json.load(open(sys.argv[1]))
wd = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))), "work")
E = {}
for k, src in tl["sources"].items():
    h = hashlib.md5(os.path.abspath(src).encode()).hexdigest()[:10]
    env = json.load(open(f"{wd}/env10ms_{h}.json")); hf = json.load(open(f"{wd}/envhf10ms_{h}.json"))
    E[k] = (env, hf, sorted(hf)[len(hf) // 20] + 17)
tot = 0
for s in tl["segments"]:
    env, hf, ht = E[s["src"]]
    snd = lambda i: 0 <= i < len(env) and (env[i] >= -46 or hf[i] >= ht)
    a, b = int(round(s["in"] * 100)), int(round(s["out"] * 100))
    fs = next((i for i in range(a, b) if snd(i)), a); ls = next((i for i in range(b - 1, a, -1) if snd(i)), b - 1)
    aft = [round(i / 100, 2) for i in range(b, b + 12) if snd(i)]; bef = [round(i / 100, 2) for i in range(a - 12, a) if snd(i)]
    fl = (" <- after" if aft and aft[0] - s["out"] < 0.06 else "") + (" <- before" if bef and s["in"] - bef[-1] < 0.06 else "")
    print(f"{s['src']} {s['in']:8.3f}-{s['out']:8.3f} lead {(fs - a) * 10:>3} ms tail {(b - 1 - ls) * 10:>3} ms  before {bef[-2:]} after {aft[:2]}{fl}")
    tot += s["out"] - s["in"]
print(round(tot, 2), "s,", len(tl["segments"]), "segments")
