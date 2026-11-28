#!/usr/bin/env python3
"""Bring a finished master to delivery loudness without touching the picture.

  python3 editor/tools/loudness.py IN.mp4 OUT.mp4 [--target -14] [--tp -1]

The video stream is copied bit-for-bit. Audio: gentle 2:1 compressor (threshold 2 dB under the input's
integrated loudness, 10 ms attack, 200 ms release), make-up gain, then a peak limiter. The gain is
iterated until the integrated loudness is within 0.3 LU of the target. Then the audio is encoded as
AAC 256 kb/s at 48 kHz, and the final file is re-measured (integrated, LRA, true peak).
Run from the project root. Never overwrites IN.
"""
import argparse, os, re, subprocess, sys, tempfile

from kitpaths import FFMPEG as FF


def measure(path):
    r = subprocess.run([FF, "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    tail = r[r.rfind("Summary:"):]
    g = lambda pat: float(re.search(pat, tail).group(1))
    return {"I": g(r"I:\s+(-?[\d.]+) LUFS"), "LRA": g(r"LRA:\s+(-?[\d.]+) LU"), "TP": g(r"Peak:\s+(-?[\d.]+) dBFS")}


ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--target", type=float, default=-14.0)
ap.add_argument("--tp", type=float, default=-1.0)
a = ap.parse_args()
if os.path.abspath(a.src) == os.path.abspath(a.out):
    sys.exit("refusing to overwrite the input")
m0 = measure(a.src)
thr = 10 ** ((m0["I"] - 2) / 20)
head = 1.0                                # dB under the true-peak target for inter-sample peaks + AAC
gain = a.target - m0["I"]
with tempfile.TemporaryDirectory() as td:
    wav = os.path.join(td, "a.wav")
    for attempt in range(4):                # widen the limiter headroom until the ENCODED file meets the TP target
        lim = 10 ** ((a.tp - head) / 20)
        for _ in range(6):
            chain = (f"acompressor=threshold={thr:.6f}:ratio=2:attack=10:release=200:knee=4,"
                     f"volume={gain:.2f}dB,alimiter=limit={lim:.4f}:attack=3:release=60:level=0:asc=1,"
                     f"aresample=48000")
            subprocess.run([FF, "-v", "error", "-y", "-i", a.src, "-map", "0:a:0", "-af", chain,
                            "-c:a", "pcm_f32le", wav], check=True)
            m = measure(wav)
            if abs(m["I"] - a.target) <= 0.3:
                break
            gain += a.target - m["I"]
        subprocess.run([FF, "-v", "error", "-y", "-i", a.src, "-i", wav, "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
                        "-map_metadata", "0", "-movflags", "+faststart", a.out], check=True)
        m1 = measure(a.out)
        if m1["TP"] <= a.tp:
            break
        head += m1["TP"] - a.tp + 0.3
print(f"in : {m0['I']:.1f} LUFS, LRA {m0['LRA']:.1f}, TP {m0['TP']:.1f} dBTP")
print(f"out: {m1['I']:.1f} LUFS, LRA {m1['LRA']:.1f}, TP {m1['TP']:.1f} dBTP  (gain {gain:+.1f} dB, compressor thr {m0['I'] - 2:.1f} dBFS 2:1, limiter {a.tp - head:.1f} dBFS)")
if m1["TP"] > a.tp + 0.05:
    print(f"WARNING: true peak {m1['TP']:.1f} above {a.tp}")
