#!/usr/bin/env python3
"""Word timings for the KEPT spans only (more reliable than a whole-clip transcript full of retakes).

  python3 editor/tools/piece_words.py videos/NNN/edit/timeline.json SRC_KEY OUT.json [--prompt "names"]

Each segment of timeline.json with src == SRC_KEY is cut from the source audio, padded with 0.3 s of silence
on both sides, transcribed alone by whisper.cpp (one token per word), and its word times are mapped back to
source time and clamped inside the segment. Writes the words-file format sfe.py captions reads
({"words": [{"t0","t1","w","p"}]}). Times inside a word are approximate; segment edges come from the cuts.
Run from the project root.
"""
import argparse, json, os, subprocess, tempfile
from kitpaths import FFMPEG, WHISPER, MODEL, whisper_many

ap = argparse.ArgumentParser()
ap.add_argument("timeline"); ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--prompt", default="")
ap.add_argument("--model", default=MODEL)
a = ap.parse_args()
tl = json.load(open(a.timeline))
source = tl["sources"][a.src]
words = []
with tempfile.TemporaryDirectory() as td:
    segs = [x for x in tl["segments"] if x["src"] == a.src]
    wavs = []
    for k, s in enumerate(segs):
        wav = os.path.join(td, f"p{k:04d}.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{s['in']:.3f}", "-t", f"{s['out'] - s['in']:.3f}",
                        "-i", source, "-ac", "1", "-ar", "16000",
                        "-af", "adelay=300|300,apad=pad_dur=0.3", wav], check=True)
        wavs.append(wav)
    # each piece alone, all in one run (editor/tools/kitpaths.py)
    results = whisper_many(wavs, extra=["-ml", "1", "-sow"], prompt=a.prompt or None) if a.model == MODEL else None
    for k, s in enumerate(segs):
        if results is not None:
            js = results[k]
        else:
            cmd = [WHISPER, "-m", a.model, "-f", wavs[k], "-l", "en", "-ml", "1", "-sow",
                   "-ojf", "-of", os.path.join(td, f"p{k}"), "-np"]
            if a.prompt:
                cmd += ["--prompt", a.prompt]
            subprocess.run(cmd, check=True, capture_output=True)
            js = json.load(open(os.path.join(td, f"p{k}.json")))
        for seg in js.get("transcription", []):
            txt = seg["text"].strip()
            if not txt or txt.startswith("["):
                continue
            t0 = seg["offsets"]["from"] / 1000 - 0.3 + s["in"]
            t1 = seg["offsets"]["to"] / 1000 - 0.3 + s["in"]
            t0 = min(max(t0, s["in"]), s["out"]); t1 = min(max(t1, t0 + 0.02), s["out"])
            ps = [t.get("p", 1.0) for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
            words.append({"t0": round(t0, 3), "t1": round(t1, 3), "w": txt, "p": round(min(ps) if ps else 1.0, 3),
                          "seg": k})
json.dump({"source": source, "engine": "whisper.cpp per kept segment (editor/tools/piece_words.py)",
           "words": words}, open(a.out, "w"), indent=1)
print(len(words), "words ->", a.out)
for w in words:
    print(f"{w['t0']:8.2f}-{w['t1']:7.2f} {w['p']:.2f} {w['w']}")
