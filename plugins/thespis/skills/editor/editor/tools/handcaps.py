#!/usr/bin/env python3
"""Caption items from a hand-written chunk list, matched word by word to the kept words and retimed through the cuts.

  python3 editor/tools/handcaps.py videos/NNN/edit/timeline.json videos/NNN/edit/captions_spec.txt

Spec: one caption per line, exact display text (case, punctuation, masks like sh*t are matched to the spoken word).
  "text @123.45"  start this caption at source second 123.45 (from the envelope's word gap) instead of the ASR time;
                  use it where whisper squeezes a segment's first words (010/011: "Message" got 0.07 s).
  "+word"         a word that is spoken but missing from the ASR words (checked by excerpt), shown without matching.
  "shown|heard"   show one spelling, match the ASR's (e.g. "matter|model", "Hyrox|hierarchs"); confirm by excerpt first.
Start = first word - 0.04 s (never before its segment's output start); end = next caption's start (continuous, as in the
creator's references); the last caption ends at the end of the video. Prints captions shorter than 0.25 s as SHORT.
Words file: captions.words (editor/tools/piece_words.py output). Several sources: one words file per source key.
"""
import json, re, sys

tl = json.load(open(sys.argv[1])); chunks = [l.rstrip("\n") for l in open(sys.argv[2]) if l.strip()]
words = []
for k, p in tl["captions"]["words"].items():
    words += [dict(w, src=k) for w in json.load(open(p))["words"]]
segmap, off = [], 0.0
for s in tl["segments"]:
    segmap.append((s["src"], s["in"], s["out"], off)); off += s["out"] - s["in"]
total = off
def to_out(t, src=None, snap=False):
    for k, a, b, o in segmap:
        if (src is None or k == src) and a - 1e-6 <= t <= b + 1e-6: return o + (t - a)
    if snap:  # an @time inside a removed pause: start where the next kept piece of that source starts
        nxt = [(a, o) for k, a, b, o in segmap if (src is None or k == src) and a > t]
        if nxt: return min(nxt)[1]
    return None
norm = lambda x: re.sub(r"[^a-z0-9']", "", x.lower())
ow = []
for k, a, b, o in segmap:  # kept words in output order
    for w in sorted((w for w in words if w["src"] == k), key=lambda w: w["t0"]):
        mid = (w["t0"] + w["t1"]) / 2
        if a - 1e-6 <= mid <= b + 1e-6:
            ow.append({"w": w["w"], "n": norm(w["w"]), "t0": o + max(0, w["t0"] - a), "seg0": o, "src": k})
mask = {"sht": "shit", "fck": "fuck", "fcking": "fucking", "fcked": "fucked", "btch": "bitch", "as": "ass"}
items, k = [], 0
for c in chunks:
    at = None
    if " @" in c:
        c, at = c.rsplit(" @", 1); at = float(at)
    toks = [norm(x.split("|")[1] if "|" in x else x) for x in c.split() if not x.startswith("+")]
    c = " ".join(x.split("|")[0] for x in c.split()).replace("+", "")
    first = None
    for tkn in toks:
        if k >= len(ow): sys.exit(f"ran out of words at '{c}'")
        heard = ow[k]["n"]
        if heard != tkn and mask.get(tkn) != heard and not (len(tkn) > 2 and heard.startswith(tkn[:3]) and abs(len(heard) - len(tkn)) <= 2):
            sys.exit(f"mismatch at '{c}': display '{tkn}' vs heard '{ow[k]['w']}' (word {k}); fix the spec or the words file")
        if first is None: first = ow[k]
        k += 1
    st = max(first["seg0"], first["t0"] - 0.04) if at is None else to_out(at, first["src"], snap=True)
    items.append({"start": round(st, 3), "text": c, "raw_text": c, "bold": [], "uncertain": []})
if k != len(ow): sys.exit(f"{len(ow) - k} words left over: {[w['w'] for w in ow[k:]]}")
items[0]["start"] = 0.0
for i, it in enumerate(items):
    it["end"] = round(items[i + 1]["start"] if i + 1 < len(items) else total, 3)
# balance (2026-11-15, 015): whisper squeezes the last words of a piece into a few ms, so a caption can get 0.04 s.
# A caption under MIN borrows from a longer neighbour (the earlier one first: the squeeze is at the end) while that
# neighbour keeps at least MIN. Captions are continuous, so only the shared boundary moves.
MIN = 0.28
for _ in range(3):
    for i, it in enumerate(items):
        need = MIN - (it["end"] - it["start"])
        if need <= 0.005: continue
        if i > 0 and (items[i - 1]["end"] - items[i - 1]["start"]) - need >= MIN:
            it["start"] = items[i - 1]["end"] = round(it["start"] - need, 3)
        elif i + 1 < len(items) and (items[i + 1]["end"] - items[i + 1]["start"]) - need >= MIN:
            it["end"] = items[i + 1]["start"] = round(it["end"] + need, 3)
for it in items:
    if it["end"] - it["start"] < 0.25: print("SHORT", it["text"], round(it["end"] - it["start"], 2))
tl["captions"]["items"] = items
json.dump(tl, open(sys.argv[1], "w"), indent=2, ensure_ascii=False)
print(len(items), "captions; total", round(total, 3))
for it in items: print(f'{it["start"]:7.3f}-{it["end"]:7.3f} {it["end"] - it["start"]:.2f} {it["text"]}')
