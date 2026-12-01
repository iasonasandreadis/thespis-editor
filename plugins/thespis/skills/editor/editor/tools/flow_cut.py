#!/usr/bin/env python3
"""Keep-the-flow pause cut for UNSCRIPTED talking heads (creator rule, 2026-11-10).

Use instead of `sfe.py tighten` + the breathy-pause pass when the creator films without a script and thinks
while talking. Scripted videos keep the zero-dead-space rule (rules/TALKING-HEAD.md).

Input: the line-level timeline (each segment = one kept take/line). If the timeline was already tightened, the
segments from before the first tighten are used (history), so it can re-cut an over-tight edit.
  1) adjacent lines of one source separated only by quiet are merged: that gap is a natural pause, not an edit
  2) inside each segment, a quiet stretch longer than CAP + MIN_SAVE is shortened to CAP (CAP/2 kept each side);
     shorter pauses stay exactly as spoken, breaths included (no micro-cuts)
  3) remaining edit points (removed takes/tangents, clip changes) get at least JOIN s of quiet across the join,
     taken only from quiet room tone next to the cut
Quiet = 10 ms RMS below max(source noise floor + 14 dB, -40 dBFS). First in-point and final out-point are kept.
Defaults CAP 0.25 s, JOIN 0.20 s, MIN_SAVE 0.12 s (videos 007-009 v-flow).

--preset lite (creator, 2026-11-10, 008 v3 still had dead space): CAP 0.12 inside sentences, 0.20 after a
sentence end (. ? ! on the word before the pause, from the captions words file), MIN_SAVE 0.06 (so pauses longer
than ~0.18 / ~0.26 s are shortened; 008 v4 used 0.15 / 0.22 before the fricative guards), JOIN 0.12, and joins with more quiet than the cap are trimmed to it too.
Cuts never come closer than 40 ms to the point where a word's decay/onset passes 8 dB below the quiet threshold.
Lite also reads a 3.5 kHz high-pass envelope: hiss more than 17 dB over that band's floor is speech (a fricative), not
pause (17 dB: room tone sits 0-6 dB over the floor, fricatives 18-30 dB). Without it, 008 v4 cut the soft "s" of "studying" (-41..-50 dB broadband) and it sounded like "thudding".
--preset tight (2026-11-10): zero dead space everywhere (cap and joins 0.03 s, no 40 ms decay guard) with the same
high-band fricative/release guards and edge repair as lite. Too much for talking (Jay, 2026-11-28: it chops the flow).
--preset snappy (Jay, 2026-12-01, video 035, the default for talking heads now): natural with pauses inside a take over
0.10 s shortened to 0.06 s (v1 of 035, cut with natural, was "full of dead space… makes it boring"); then
editor/tools/trim_joins.py trims every cut to the words. That made the v3 he approved.
--preset natural (Jay, 2026-11-28, the default for talking heads until 1 Dec): "if I'm doing different takes, you have to remove all
the dead space between them; if I'm talking in a phrase and having a flow… keep it, a couple of milliseconds, don't
overdo it. It has to sound like a conversation." Joins between takes (another source, a jump, or speech removed in
between) are cut like tight (0.03 s); inside one take the flow stays: pauses up to cap + MIN_SAVE (0.18 s) exactly as
spoken, longer ones shortened to 0.12 s (never removed), breaths out whole. Those in-take pauses are marked
`pause_ok`, so the joins and dead space QA hold only real joins to zero.
A timeline cut before (by `sfe.py tighten` or this tool) is cut again from its line-level segments (history).
After it: captions, overlays remapped, render, QA.

  python3 editor/tools/flow_cut.py videos/NNN/edit/timeline.json [--preset snappy|natural|lite|tight] [--cap 0.25] [--join 0.20] [--dry]
"""
import argparse, array, hashlib, json, math, os, re, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("timeline"); ap.add_argument("--preset", choices=["flow", "lite", "tight", "natural", "snappy"], default="flow")
ap.add_argument("--cap", type=float); ap.add_argument("--sentence-cap", type=float); ap.add_argument("--join", type=float)
ap.add_argument("--min-save", type=float); ap.add_argument("--dry", action="store_true")
ap.add_argument("--hiss-db", type=float, help="absolute high-band hiss threshold instead of high floor + 17; 013 (2026-11-12): -60 "
                "keeps s/f/t sounds (-40..-58 dB) and drops lone lip blips (-67 dB)")
ap.add_argument("--pause-db", type=float, help="quiet threshold for pauses INSIDE a line (default: same as --quiet-db / floor + 14); "
                "013 (2026-11-12): -45 with --quiet-db -38, because -38 also cut the silent closure of the 't' in 'but'")
ap.add_argument("--quiet-db", type=float, help="absolute quiet threshold (dBFS, 10 ms RMS) instead of floor + 14; "
                "012 (2026-11-11): -45 for a very quiet room, so breaths count as pause and go out whole")
a = ap.parse_args()
P = {"flow": dict(cap=0.25, scap=0.25, join=0.20, min_save=0.12, trim=False, guard=False, hf=False),
     "lite": dict(cap=0.12, scap=0.20, join=0.12, min_save=0.06, trim=True, guard=True, hf=True),
     # tight (2026-11-10, videos 010/011): SCRIPTED zero dead space like sfe.py tighten (~15 ms kept each side of a cut,
     # pauses over ~90 ms removed) but with lite's high-band guards, so a soft s/f/th or a t/k release is never cut off
     "tight": dict(cap=0.03, scap=0.03, join=0.03, min_save=0.06, trim=True, guard=False, hf=True),
     # natural (2026-11-28): tight at the joins between takes, the creator's own rhythm inside a take
     "natural": dict(cap=0.12, scap=0.12, join=0.03, min_save=0.06, trim=True, guard=False, hf=True),
     # snappy (2026-12-01, video 035 v3, approved; the default for talking heads): natural's joins, and pauses inside a
     # take over 0.10 s shortened to 0.06 s. Then trim_joins.py trims every cut to the words.
     "snappy": dict(cap=0.06, scap=0.06, join=0.03, min_save=0.04, trim=True, guard=False, hf=True)}[a.preset]
NAT = a.preset in ("natural", "snappy")
EDGES = a.preset in ("tight", "natural", "snappy")  # tight's word-edge handling (quiet = floor + 14, sound attached to the cut)
HF = P["hf"]
CAP = a.cap if a.cap is not None else P["cap"]
SCAP = a.sentence_cap if a.sentence_cap is not None else (CAP if a.cap is not None and a.preset == "flow" else P["scap"])
JOIN = a.join if a.join is not None else P["join"]
MIN_SAVE = a.min_save if a.min_save is not None else P["min_save"]
TRIM, GUARD = P["trim"], P["guard"]
from kitpaths import FFMPEG as FF
tl = json.load(open(a.timeline))
tight = [h for h in tl.get("history", []) if ("tighten" in h or "flow" in h) and h.get("segments_before")]
base = tight[0]["segments_before"] if tight else tl["segments"]
work = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(a.timeline))), "work")
env, thr, sthr, hiss = {}, {}, {}, {}
for k, src in tl["sources"].items():
    cp = os.path.join(work, "env10ms_" + hashlib.md5(os.path.abspath(src).encode()).hexdigest()[:10] + ".json")
    if os.path.exists(cp):
        e = json.load(open(cp))
    else:
        raw = subprocess.run([FF, "-v", "error", "-i", src, "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                             capture_output=True, check=True).stdout
        x = array.array("h", raw)
        e = [round(10 * math.log10(sum(v * v for v in x[i:i + 160]) / 160 / 32768 ** 2 + 1e-12), 2) for i in range(0, len(x) - 160, 160)]
        if os.path.isdir(work):
            json.dump(e, open(cp, "w"))
    env[k] = e; floor = sorted(e)[len(e) // 20]; thr[k] = sthr[k] = max(floor + 14, -40.0)
    if EDGES:  # like sfe.py tighten: quiet = floor + 14 dB, so a word's decay down to there is kept
        thr[k] = floor + 14  # (sthr, the level a release/click must reach to count as sound, stays as in lite)
    if a.quiet_db is not None:  # very quiet recordings (012: floor -69 dB): breaths at -46..-55 dB are not speech
        thr[k] = a.quiet_db
    print(f"{k}: floor {floor:.1f} dB, quiet below {thr[k]:.1f} dB")
    if HF:  # fricatives (s, sh, f, th) are quiet broadband but loud above 3.5 kHz: they count as speech, never as pause
        hp = os.path.join(work, "envhf10ms_" + hashlib.md5(os.path.abspath(src).encode()).hexdigest()[:10] + ".json")
        if os.path.exists(hp):
            h = json.load(open(hp))
        else:
            raw = subprocess.run([FF, "-v", "error", "-i", src, "-map", "0:a:0", "-af", "highpass=f=3500,highpass=f=3500", "-f", "s16le",
                                  "-ac", "1", "-ar", "32000", "-"], capture_output=True, check=True).stdout
            x = array.array("h", raw)
            h = [round(10 * math.log10(sum(v * v for v in x[i:i + 320]) / 320 / 32768 ** 2 + 1e-12), 2) for i in range(0, len(x) - 320, 320)]
            if os.path.isdir(work):
                json.dump(h, open(hp, "w"))
        hfl = sorted(h)[len(h) // 20]; hthr = hfl + 17
        if a.hiss_db is not None:  # very quiet rooms (013: high floor -90 dB): lip blips at -67 dB passed floor + 17
            hthr = a.hiss_db
        hiss[k] = [x >= hthr for x in h]
        print(f"{k}: high band floor {hfl:.1f} dB, hiss above {hthr:.1f} dB")

def pthr(k):  # in-line pause threshold (step 2); joins and edges use thr
    return a.pause_db if a.pause_db is not None else thr[k]
def is_hiss(k, i):
    return HF and 0 <= i < len(hiss.get(k, [])) and hiss[k][i]
def word_edges(k, i, j):
    """shrink a broadband-quiet run [i, j) by the fricatives attached to the words on either side. A fricative is a hiss
    run <= 150 ms (s/sh/f/th; a breath is longer and stays part of the pause). After a word, runs starting within 60 ms
    count (-ps/-ts/-ks); before a word, runs ending within 100 ms ('st'/'sp' clusters keep their stop closure)."""
    a, b = i, j
    for _ in range(3):  # after the word
        f = [x for x in range(a, min(b, a + 6)) if is_hiss(k, x)]
        if not f:
            break
        r = f[0]
        while r < b and is_hiss(k, r):
            r += 1
        if r - f[0] > 15:
            break
        a = r
    # a word-final stop release (k/t/p burst after its closure) is quiet broadband (-40..-46 dB) and not hiss: keep it
    f = [x for x in range(a, min(b, a + 10)) if env[k][x] >= sthr[k] - 6]
    if f and max(f) - min(f) <= 4:
        a = max(f) + 1
    for _ in range(3):  # before the next word
        f = [x for x in range(max(a, b - 10), b) if is_hiss(k, x)]
        if not f:
            break
        r = f[-1]
        while r >= a and is_hiss(k, r):
            r -= 1
        if f[-1] - r > 15:
            break
        b = r + 1
    return a, b

# sentence ends (lite): words whose text ends with . ? ! (source time of the word start)
words = {}
for k, p in (tl.get("captions", {}).get("words") or {}).items():
    if os.path.exists(p):
        words[k] = sorted(json.load(open(p))["words"], key=lambda w: w["t0"])
def cap_at(k, t):
    """cap for a pause starting at source time t: SCAP if the last word starting before t ends a sentence."""
    if SCAP == CAP or k not in words:
        return CAP
    prev = [w for w in words[k] if w["t0"] < t - 0.02]
    return SCAP if prev and re.search(r"[.?!][\"')\]]*$", prev[-1]["w"].strip()) else CAP

def quiet(k, t0, t1):
    e = env[k]; return all(e[i] < thr[k] for i in range(int(t0 * 100), min(len(e), int(math.ceil(t1 * 100)))))
def deep(k, i):
    return env[k][i] < thr[k] - 8

# 1) merge lines separated only by quiet
segs, merged = [], 0
for s in base:
    s = dict(s)
    if segs and segs[-1]["src"] == s["src"] and 0 <= s["in"] - segs[-1]["out"] <= 3.0 and quiet(s["src"], segs[-1]["out"], s["in"]):
        prev = segs[-1]; prev["out"] = s["out"]; merged += 1
        prev["note"] = (prev.get("note", "") + " + " + s.get("note", "")).strip(" +")
        continue
    segs.append(s)
# 2) shorten long pauses inside segments
out, cut, cut_s = [], 0, 0.0
for s in segs:
    k = s["src"]; e = env[k]; i0, i1 = int(s["in"] * 100), int(s["out"] * 100); cur = s["in"]; i = i0 + 1
    ok = s.get("pause_ok", False)  # natural: the piece after a shortened in-take pause keeps that pause
    while i < i1:
        if e[i] < pthr(k):
            j = i
            while j < i1 and e[j] < pthr(k):
                j += 1
            c = cap_at(k, i / 100)
            pi, pj = word_edges(k, i, j) if HF else (i, j)
            # a pause lies between words: quiet that runs from the segment's in-point (lead-in) or to its out-point
            # (tail) is not one; joins (step 3) trim those
            if (pj - pi) / 100 - c >= MIN_SAVE and j < i1 - 1 and any(e[x] >= thr[k] for x in range(i0, i)):
                t_end, t_next = pi / 100 + c / 2, pj / 100 - c / 2
                if GUARD:  # keep >= 40 ms beyond the point where the decay / onset reaches thr - 8 dB
                    d = pi
                    while d < pj and not deep(k, d):
                        d += 1
                    o = pj
                    while o > d and not deep(k, o - 1):
                        o -= 1
                    t_end = max(t_end, d / 100 + 0.04); t_next = min(t_next, o / 100 - 0.04)
                if HF:  # never cut through a breath/hiss inside the pause: take it out whole (or keep it whole if it can't go)
                    def h_at(t):
                        return any(is_hiss(k, x) for x in range(int(t * 100) - 2, int(t * 100) + 3))
                    lo, hi = pi / 100 + 0.04, pj / 100 - 0.04
                    te, tn = t_end, t_next
                    while te > lo and h_at(te):
                        te -= 0.01
                    while tn < hi and h_at(tn):
                        tn += 0.01
                    if h_at(te) or h_at(tn):  # no clean quiet outside the hiss: keep the breath instead
                        te, tn = t_end, t_next
                        while te < tn and h_at(te):
                            te += 0.01
                        while tn > te and h_at(tn):
                            tn -= 0.01
                    else:  # took the breath out: give back quiet on the other side so the pause still lasts ~c
                        short = c - ((te - pi / 100) + (pj / 100 - tn))
                        if short > 0.005 and te < t_end:
                            tn2 = tn
                            while short > 0.005 and tn2 - 0.01 > te and not h_at(tn2 - 0.01):
                                tn2 -= 0.01; short -= 0.01
                            tn = tn2
                        elif short > 0.005 and tn > t_next:
                            te2 = te
                            while short > 0.005 and te2 + 0.01 < tn and not h_at(te2 + 0.01):
                                te2 += 0.01; short -= 0.01
                            te = te2
                    t_end, t_next = te, tn
                if t_next - t_end >= MIN_SAVE:
                    out.append({**s, "in": round(cur, 3), "out": round(t_end, 3), **({"pause_ok": ok} if NAT else {})})
                    cur = t_next; cut += 1; cut_s += t_next - t_end; ok = ok or NAT
            i = j
        else:
            i += 1
    out.append({**s, "in": round(cur, 3), "out": s["out"], **({"pause_ok": ok} if NAT else {})})
# 3) pad (and in lite, trim) edit-point joins with neighbouring room tone
def last_loud(k, t0, t1):  # end of the last speech frame (lite: plus the hiss attached to that word)
    e = env[k]; i = int(t1 * 100) - 1
    while i >= int(t0 * 100) and e[i] < thr[k]:
        i -= 1
    return (word_edges(k, i + 1, int(t1 * 100))[0] if HF else i + 1) / 100
def first_loud(k, t0, t1):  # start of the first speech frame (lite: minus the hiss attached to that word)
    e = env[k]; i = int(t0 * 100)
    while i < int(t1 * 100) and e[i] < thr[k]:
        i += 1
    return (word_edges(k, int(t0 * 100), i)[1] if HF else i) / 100
def room(k, t, step):
    e = env[k]; i = int(math.ceil(t * 100)) if step > 0 else int(t * 100) - 1; c = 0
    while c < 25 and 0 <= i + step * c < len(e) and e[i + step * c] < thr[k]:
        c += 1
    return c / 100
padded, pad_s, trimmed, trim_s = 0, 0.0, 0, 0.0
for n in range(len(out) - 1):
    A, B = out[n], out[n + 1]
    la, fb = last_loud(A["src"], A["in"], A["out"]), first_loud(B["src"], B["in"], B["out"])
    ta, tb = A["out"] - la, fb - B["in"]; q = ta + tb
    # natural: a join is in the flow when it's the same take with only quiet removed (a pause step 2 shortened, or
    # lines said in one go): it keeps the cap and its pause_ok; any other join is between takes and goes to JOIN
    flow = NAT and A["src"] == B["src"] and 0 <= B["in"] - A["out"] <= 3.0 and quiet(A["src"], A["out"], B["in"])
    if flow:
        B["pause_ok"] = True
    elif NAT:
        B["pause_ok"] = False
    if TRIM:
        c = cap_at(A["src"], la) if (flow or not NAT) else JOIN
        save = 0.02 if NAT and not flow else MIN_SAVE  # natural: every join between takes goes to JOIN
        if q - c >= save:
            # guard: decay of A / onset of B must reach thr - 8 dB, plus 40 ms
            ka, kb = A["src"], B["src"]; d = int(la * 100)
            while d < int(A["out"] * 100) and not deep(ka, d):
                d += 1
            o = int(fb * 100)
            while o > int(B["in"] * 100) and not deep(kb, o - 1):
                o -= 1
            min_a = min(ta, max(0.0, d / 100 + 0.04 - la)) if GUARD else 0.0
            min_b = min(tb, max(0.0, fb - (o / 100 - 0.04))) if GUARD else 0.0
            keep_a = min(ta, max(c / 2, c - tb, min_a)); keep_b = min(tb, max(c - keep_a, min_b))
            keep_a = min(ta, max(keep_a, c - keep_b))
            if (ta - keep_a) + (tb - keep_b) >= save:
                A["out"] = round(la + keep_a, 3); B["in"] = round(fb - keep_b, 3); trimmed += 1; trim_s += (ta - keep_a) + (tb - keep_b)
            continue
    need = JOIN - q
    if need <= 0.01:
        continue
    ra, rb = room(A["src"], A["out"], 1), room(B["src"], B["in"], -1)
    xa = min(need / 2, ra); xb = min(need - xa, rb); xa = min(need - xb, ra)
    if xa + xb > 0.005:
        A["out"] = round(A["out"] + xa, 3); B["in"] = round(B["in"] - xb, 3); padded += 1; pad_s += xa + xb
# 4) lite: edge repair. A short sound (hiss or a -46 dB+ burst) right after a kept word's out-point / right
#    before an in-point (<= 150 ms, all of it under the speech threshold, i.e. a t/k release or an s, never a vowel),
#    followed / preceded by >= 30 ms of quiet, is the end / start of that word: pull it back in.
#    Longer material (a removed false start, a whole breath) is left out.
repaired = 0
def snd(k, x):
    return 0 <= x < len(env[k]) and (env[k][x] >= sthr[k] - 6 or is_hiss(k, x))
def attached(hits, edge, step, first):
    """tight preset: keep only the chain of hits that starts within `first` frames of the cut edge and has no gap over
    20 ms. After a word 100 ms (a t/k closure before its release, as in word_edges); before a word 30 ms, because in 010
    (high-band floor -86 dB) lone lip clicks 60-120 ms before a line passed the hiss test."""
    chain, last = [], edge - step
    for x in sorted(hits, reverse=step < 0):
        if abs(x - last) > (first if not chain else 3):
            break
        chain.append(x); last = x
    return chain
if HF:
    for n in range(len(out) - 1):
        A, B = out[n], out[n + 1]
        same = A["src"] == B["src"] and B["in"] > A["out"]
        ka, kb = A["src"], B["src"]
        ia = int(round(A["out"] * 100)); lim = int(round(B["in"] * 100)) if same else ia + 8
        hits = [x for x in range(ia, min(ia + 15, lim)) if snd(ka, x)]
        if EDGES:  # quiet recordings: only sound attached to the cut (starts <= 30 ms after it, no gap > 20 ms)
            hits = attached(hits, ia, +1, 10)
        if hits and all(not snd(ka, y) for y in range(max(hits) + 1, max(hits) + 4)) \
                and all(env[ka][y] < sthr[ka] for y in range(ia, max(hits) + 1)):  # a release/hiss, never a removed word
            A["out"] = round(min((max(hits) + 1) / 100 + 0.02, (lim / 100) if same else 9e9), 3); repaired += 1
        ib = int(round(B["in"] * 100)); lo = int(round(A["out"] * 100)) if same else ib - 8
        hits = [x for x in range(max(ib - 15, lo), ib) if snd(kb, x)]
        if EDGES:
            hits = attached(hits, ib - 1, -1, 3)
        if hits and all(not snd(kb, y) for y in range(min(hits) - 3, min(hits))) \
                and all(env[kb][y] < sthr[kb] for y in range(min(hits), ib)):
            B["in"] = round(max(min(hits) / 100 - 0.02, (lo / 100) if same else 0), 3); repaired += 1
    merged_out = []
    for sg in out:  # repaired edges that meet (or overlap) leave nothing worth cutting: one segment again
        if merged_out and merged_out[-1]["src"] == sg["src"] and sg["in"] - merged_out[-1]["out"] < 0.03 and sg["in"] > merged_out[-1]["in"]:
            merged_out[-1]["out"] = sg["out"]
        else:
            merged_out.append(sg)
    out = merged_out
caps = f"{CAP:.2f} s" + (f" ({SCAP:.2f} s after a sentence end)" if SCAP != CAP else "")
msg = (f"keep-the-flow cut (editor/tools/flow_cut.py, preset {a.preset}): {merged} quiet line gaps merged, pauses longer than "
       f"cap + {MIN_SAVE:.2f} s shortened to {caps} ({cut}, -{cut_s:.2f} s), shorter pauses kept; {padded} edit joins padded to "
       f">= {JOIN:.2f} s quiet (+{pad_s:.2f} s)" + (f", {trimmed} joins trimmed to the cap (-{trim_s:.2f} s)" if TRIM else "")
       + (f", {repaired} cut edges repaired to keep a word's final/initial hiss or click" if HF else "") + "; no breathy-pause pass")
tot0 = sum(s["out"] - s["in"] for s in base); tot = sum(s["out"] - s["in"] for s in out)
print(f"{'DRY ' if a.dry else ''}lines {tot0:.2f} s -> {tot:.2f} s; {msg}; {len(out)} segments")
if not a.dry:
    tl.setdefault("history", []).append({"flow": msg, "segments_before": tl["segments"]})
    tl["segments"] = out
    json.dump(tl, open(a.timeline, "w"), indent=2, ensure_ascii=False)
