#!/usr/bin/env python3
"""Original, code-synthesised UI sound effects (no samples, no licences) placed on a timeline -> one stereo WAV bed.

Usage: python3 editor/sfx.py events.json out.wav --dur 26.1
events.json: [{"t": 4.89, "kind": "whoosh", "gain_db": 0}, ...]
Kinds: whoosh (card entrance), pop (highlight start), tick (small UI step), blip (token / block drop),
       type (one keystroke), alert (low warning swell), shimmer (positive confirm).
Levels are conservative (peaks ~ -24..-34 dBFS) so effects sit under the voice; mix with gain 0 dB, no ducking.
"""
import argparse, json, math, random, struct, wave

SR = 48000


def env_ar(n, a, r):  # attack/release (samples) linear-exp
    out = []
    for i in range(n):
        out.append(min(1.0, i / max(1, a)) * math.exp(-max(0, i - a) / max(1, r)))
    return out


def whoosh(seed=1, dur=.34):
    rnd = random.Random(seed); n = int(SR * dur); y = []; lp = lp2 = 0.0
    for i in range(n):
        p = i / n
        fc = 300 + 5200 * math.sin(math.pi * min(1, p * 1.15)) ** 2          # cutoff sweeps up then down
        k = 1 - math.exp(-2 * math.pi * fc / SR)
        x = rnd.uniform(-1, 1)
        lp += k * (x - lp); lp2 += k * (lp - lp2)
        hp = lp - lp2 * .6
        y.append(hp * math.sin(math.pi * p) ** 1.6)
    return y, .10


def pop(seed=1, dur=.09):
    n = int(SR * dur); y = []; ph = 0
    for i in range(n):
        p = i / n; f = 1500 * (1 - p) + 650 * p; ph += 2 * math.pi * f / SR
        y.append(math.sin(ph) * math.exp(-i / (SR * .018)) * min(1, i / 48))
    return y, .045


def tick(seed=1, dur=.035):
    n = int(SR * dur); y = []
    for i in range(n):
        y.append(math.sin(2 * math.pi * 2600 * i / SR) * math.exp(-i / (SR * .006)) * min(1, i / 24))
    return y, .030


def blip(seed=1, dur=.06):
    n = int(SR * dur); y = []; f = 880 * (1 + (seed % 5) * .06)
    for i in range(n):
        s = math.sin(2 * math.pi * f * i / SR) + .35 * math.sin(2 * math.pi * 2 * f * i / SR)
        y.append(s * math.exp(-i / (SR * .014)) * min(1, i / 48))
    return y, .028


def type_(seed=1, dur=.022):
    rnd = random.Random(seed); n = int(SR * dur); y = []; lp = 0.0
    for i in range(n):
        lp += .55 * (rnd.uniform(-1, 1) - lp)
        y.append(lp * math.exp(-i / (SR * .003)))
    return y, .035


def alert(seed=1, dur=.5):
    n = int(SR * dur); y = []
    for i in range(n):
        p = i / n
        s = math.sin(2 * math.pi * 196 * i / SR) * .7 + math.sin(2 * math.pi * 147 * i / SR) * .5
        y.append(s * math.sin(math.pi * p) ** 1.2 * (1 + .25 * math.sin(2 * math.pi * 9 * i / SR)))
    return y, .05


def shimmer(seed=1, dur=.45):
    n = int(SR * dur); y = []
    for i in range(n):
        s = sum(math.sin(2 * math.pi * f * i / SR) for f in (1318.5, 1975.5, 2637))
        y.append(s / 3 * math.exp(-i / (SR * .12)) * min(1, i / 240))
    return y, .03


KINDS = {"whoosh": whoosh, "pop": pop, "tick": tick, "blip": blip, "type": type_, "alert": alert, "shimmer": shimmer}


def render(events, dur, out):
    n = int(SR * dur); L = [0.0] * n; R = [0.0] * n
    for k, e in enumerate(events):
        y, base = KINDS[e["kind"]](seed=k + 1)
        g = base * 10 ** (e.get("gain_db", 0) / 20); pan = e.get("pan", 0.0)
        gl, gr = g * math.sqrt((1 - pan) / 2) * 1.414, g * math.sqrt((1 + pan) / 2) * 1.414
        s0 = int(e["t"] * SR)
        for i, v in enumerate(y):
            j = s0 + i
            if 0 <= j < n:
                L[j] += v * gl; R[j] += v * gr
    peak = max(max(abs(x) for x in L), max(abs(x) for x in R), 1e-9)
    with wave.open(out, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<hh", int(max(-1, min(1, a)) * 32767), int(max(-1, min(1, b)) * 32767))
                               for a, b in zip(L, R)))
    return 20 * math.log10(peak)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("events"); ap.add_argument("out"); ap.add_argument("--dur", type=float, required=True)
    a = ap.parse_args()
    print(f"sfx bed -> {a.out}  peak {render(json.load(open(a.events)), a.dur, a.out):.1f} dBFS")
