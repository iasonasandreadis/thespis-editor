#!/usr/bin/env python3
"""sfe: personal short-form editor pipeline.

Standard-library Python driving ffmpeg-full (libass/zscale), whisper.cpp and an
Apple Vision face helper. One timeline JSON per video is the source of truth;
renders are versioned and reproducible from it. See editor/README.md.
"""
import argparse, array, datetime, difflib, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, time
from fractions import Fraction
from pathlib import Path

import sfconfig

KIT = sfconfig.KIT          # the editor's own folder: tools, fonts, defaults (an editor folder or the skill)
EDITOR = KIT / "editor"
ROOT = Path.cwd()           # the project: run from the folder that holds the videos
CFG = sfconfig.load()
FFMPEG, FFPROBE = CFG["ffmpeg"], CFG["ffprobe"]
ON_MAC = sfconfig.on_mac()  # Apple's video encoder and the Apple Vision helpers in editor/bin only run on a Mac


# ---------- helpers ----------

def run(cmd, cwd=None, capture=True, check=True):
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, text=True,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.PIPE if capture else None)
    if check and p.returncode != 0:
        sys.stderr.write((p.stderr or "")[-4000:])
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(map(str, cmd))[:400]}")
    return p


_FFV = []


def ffmpeg_major():
    """FFmpeg's major version (99 when it doesn't say, like a build from git)."""
    if not _FFV:
        try:
            out = subprocess.run([str(FFMPEG), "-hide_banner", "-version"], capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        m = re.search(r"version n?(\d+)\.", out)
        _FFV.append(int(m.group(1)) if m else 99)
    return _FFV[0]


def graph_file(name):
    """The filter graph read from a file: -/filter_complex since FFmpeg 7; the cloud's FFmpeg 6 (Ubuntu 24.04) only has
    -filter_complex_script."""
    return ["-filter_complex_script", name] if ffmpeg_major() < 7 else ["-/filter_complex", name]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def shown(p):
    """A path as it's recorded: inside the project when it can be."""
    try:
        return str(Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def load_json(p):
    return json.loads(Path(p).read_text())


def save_json(p, data):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------- inspect ----------

def probe(path):
    return json.loads(run([FFPROBE, "-v", "error", "-print_format", "json",
                           "-show_format", "-show_streams", path]).stdout)


def inspect_media(path):
    d = probe(path)
    v = next((s for s in d["streams"] if s["codec_type"] == "video" and
              not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    info = {"path": str(path), "duration": float(d["format"].get("duration", 0)),
            "container": d["format"].get("format_name"), "size_bytes": int(d["format"].get("size", 0))}
    if v:
        rot = 0
        for sd in v.get("side_data_list", []):
            if "rotation" in sd:
                rot = int(sd["rotation"])
        rot = int(v.get("tags", {}).get("rotate", rot))
        w, h = v["width"], v["height"]
        if abs(rot) % 180 == 90:
            w, h = h, w
        trc = v.get("color_transfer")
        side = [sd.get("side_data_type", "") for sd in v.get("side_data_list", [])]
        dovi = any("DOVI" in s or "Dolby" in s for s in side)
        dyn = "HLG" if trc == "arib-std-b67" else "PQ" if trc == "smpte2084" else "SDR"
        pix = v.get("pix_fmt", "")
        info["video"] = {
            "codec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": pix,
            "bit_depth": int(v.get("bits_per_raw_sample") or (10 if "10" in pix else 8)),
            "coded_size": [v["width"], v["height"]], "display_size": [w, h], "rotation": rot,
            "avg_frame_rate": v.get("avg_frame_rate"), "r_frame_rate": v.get("r_frame_rate"),
            "variable_frame_rate_hint": v.get("avg_frame_rate") != v.get("r_frame_rate"),
            "nb_frames": v.get("nb_frames"),
            "color_primaries": v.get("color_primaries"), "color_transfer": trc,
            "color_space": v.get("color_space"), "color_range": v.get("color_range"),
            "dynamic_range": dyn, "dolby_vision_side_data": dovi, "side_data": side,
        }
    if a:
        info["audio"] = {"codec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate", 0)),
                         "channels": a.get("channels"), "layout": a.get("channel_layout")}
    return info


def cmd_inspect(args):
    out = []
    for p in args.media:
        i = inspect_media(rel(p))
        out.append(i)
        v = i.get("video", {})
        print(f"{p}: {i['duration']:.2f}s {v.get('codec')} {v.get('display_size')} "
              f"{v.get('avg_frame_rate')} {v.get('pix_fmt')} {v.get('dynamic_range')} "
              f"trc={v.get('color_transfer')} DoVi={v.get('dolby_vision_side_data')} "
              f"audio={i.get('audio')}")
        if v.get("dynamic_range") == "PQ":
            print("  WARNING: PQ/HDR10 source. This pipeline has no verified PQ path; ask before converting.")
        if v.get("variable_frame_rate_hint"):
            print("  note: avg and r frame rates differ (possible VFR); output is conformed to a constant rate.")
    if args.save:
        save_json(rel(args.save), out)
        print("saved", args.save)


# ---------- transcription ----------

def speech_model():
    """This computer's speech model file, or None when it isn't there."""
    m = CFG.get("whisper_model")
    return sfconfig.kit_path(m) if m and sfconfig.kit_path(m).exists() else None


def transcribe(media, out_json, model=None, lang="auto", prompt=None):
    model = model or CFG.get("whisper_model")
    if not model or not sfconfig.kit_path(model).exists():
        raise SystemExit("No speech model found (whisper_model in ~/.thespis/editor/config.json or editor/config.json). "
                         "Run the editor's setup first; downloading the model needs the creator's approval.")
    model = sfconfig.kit_path(model)
    out_json = rel(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        run([FFMPEG, "-v", "error", "-i", media, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
        base = Path(td) / "w"
        # -nfa: DTW token timestamps need flash attention off (verified with whisper.cpp 1.9.1)
        cmd = [CFG["whisper_cli"], "-m", rel(model), "-f", wav, "-l", lang, "-ojf", "-ml", "1", "-sow",
               "-nfa", "-dtw", CFG.get("whisper_dtw", "large.v3.turbo"), "-of", base, "-np"]
        if prompt:
            cmd += ["--prompt", prompt]
        run(cmd)
        raw = json.loads((base.with_suffix(".json")).read_text())
        env = pcm_env(wav, sr=16000)
    words = []
    for seg in raw.get("transcription", []):
        text = seg["text"].strip()
        toks = [t for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
        if not text or not toks:
            continue
        # trailing punctuation tokens absorb the following pause, so the word ends at its last spoken token
        spoken = [t for t in toks if re.search(r"\w", t["text"])] or toks
        words.append({"t0": spoken[0]["offsets"]["from"] / 1000, "t1": spoken[-1]["offsets"]["to"] / 1000,
                      "w": text, "p": round(min(t.get("p", 1.0) for t in toks), 3),
                      "asr": [seg["offsets"]["from"] / 1000, seg["offsets"]["to"] / 1000],
                      "dtw": spoken[0].get("t_dtw", -1) / 100 if spoken[0].get("t_dtw", -1) >= 0 else None})
    refine_words(words, env)
    data = {"source": str(media), "engine": "whisper.cpp", "model": str(model),
            "language": raw.get("result", {}).get("language", lang), "created": now(),
            "note": "t0/t1 = ASR token times tightened to the audio envelope; asr = raw word span. "
                    "Accuracy is tens of ms at best. Verify cut points by waveform and ear.",
            "words": words}
    save_json(out_json, data)
    return data


def speech_islands(env, win_ms=5, min_gap_ms=120, min_len_ms=40):
    """Voiced intervals from the envelope: hysteresis (speech threshold to start, near-floor to extend)
    so soft onsets and natural decay stay inside the island."""
    floor, speech = pct(env, 0.05), pct(env, 0.90)
    hi_thr = floor + 0.25 * (speech - floor)
    lo_thr = floor + 6
    smooth = [max(env[max(0, i - 1):i + 2]) for i in range(len(env))]
    islands, i, n = [], 0, len(env)
    while i < n:
        if smooth[i] < hi_thr:
            i += 1
            continue
        a = i
        while a > 0 and smooth[a - 1] >= lo_thr and i - a < 60 / win_ms * 2:
            a -= 1
        b, quiet = i, 0
        while b < n and quiet < min_gap_ms / win_ms:
            quiet = quiet + 1 if smooth[b] < hi_thr else 0
            b += 1
        b -= quiet
        while b < n and smooth[b] >= lo_thr and b - (b - quiet) < 100 / win_ms:
            b += 1
        if (b - a) * win_ms >= min_len_ms:
            if islands and a * win_ms / 1000 <= islands[-1][1]:
                islands[-1][1] = b * win_ms / 1000
            else:
                islands.append([a * win_ms / 1000, b * win_ms / 1000])
        i = b + 1
    return islands


def refine_words(words, env, win_ms=5):
    """Measured on the synthetic test: whisper's word spans drift toward sentence starts (errors up to
    ~0.9 s) and DTW anchors can lag a word on real speech. So: speech islands give accurate phrase
    edges; words are assigned to islands in order (nearest to their DTW/ASR anchor); inside an island
    words share time by letter count, snapped to the quietest frame within ±60 ms."""
    if not env or not words:
        return
    isl = speech_islands(env, win_ms)
    if not isl:
        return
    fr = lambda t: max(0, min(len(env) - 1, int(round(t * 1000 / win_ms))))
    dist = lambda t, s: 0 if s[0] <= t <= s[1] else min(abs(t - s[0]), abs(t - s[1]))
    cur, groups = 0, {}
    for k, w in enumerate(words):
        a = w["dtw"] if w.get("dtw") is not None else (w["asr"][0] + w["asr"][1]) / 2
        best = min(range(cur, len(isl)), key=lambda j: (dist(a, isl[j]), j))
        cur = best
        groups.setdefault(best, []).append(k)
    for j, ks in groups.items():
        s0, s1 = isl[j]
        lens = [max(1, len(re.sub(r"\W", "", words[k]["w"]))) for k in ks]
        total, acc = sum(lens), 0
        cuts = [s0]
        floor, speech = pct(env, 0.05), pct(env, 0.90)
        hi_thr = floor + 0.25 * (speech - floor)
        pauses, run_ = [], []
        for i in range(fr(s0), fr(s1)):
            if env[i] < hi_thr:
                run_.append(i)
            else:
                if len(run_) * win_ms >= 40:
                    pauses.append((run_[0] + run_[-1]) / 2 * win_ms / 1000)
                run_ = []
        if len(pauses) == len(ks) - 1:  # one clear pause per word boundary: use them directly
            lens = []
            cuts += pauses
        for L in lens[:-1]:
            acc += L
            guess = s0 + (s1 - s0) * acc / total
            lo, hi = fr(max(cuts[-1] + 0.03, guess - 0.15)), fr(min(s1 - 0.03, guess + 0.15))
            # deepest dip near the guess: 15 ms mean level plus 0.2 dB per ms of distance
            cost = lambda i: sum(env[max(0, i - 1):i + 2]) / len(env[max(0, i - 1):i + 2]) + \
                0.2 * abs(i * win_ms / 1000 - guess) * 1000
            cuts.append(min(range(lo, hi + 1), key=cost) * win_ms / 1000 if hi > lo else guess)
        cuts.append(s1)
        floor, speech = pct(env, 0.05), pct(env, 0.90)
        hi_thr, lo_thr = floor + 0.25 * (speech - floor), floor + 6
        for n_, k in enumerate(ks):
            a, b = fr(cuts[n_]), fr(cuts[n_ + 1])
            loud = [i for i in range(a, b) if env[i] >= hi_thr]
            if loud:  # trim to this word's own sound, keeping soft onset (≤30 ms) and decay (≤60 ms)
                x, y = loud[0], loud[-1] + 1
                while x > a and env[x - 1] >= lo_thr and loud[0] - x < 6:
                    x -= 1
                while y < b and env[y] >= lo_thr and y - loud[-1] < 12:
                    y += 1
                a, b = x, y
            words[k]["t0"], words[k]["t1"] = round(a * win_ms / 1000, 3), round(b * win_ms / 1000, 3)
            words[k]["refined"] = "island edge" if len(ks) == 1 else "inside island (approximate)"
            words[k]["island"] = j


def cmd_transcribe(args):
    d = transcribe(rel(args.media), args.out, args.model, args.lang, args.prompt)
    low = [w for w in d["words"] if w["p"] < 0.5]
    print(f"{len(d['words'])} words -> {args.out}; {len(low)} low-confidence words flagged")
    write_transcript_md(d, Path(rel(args.out)).with_suffix(".md"))


def write_transcript_md(d, path, gap=0.35):
    lines, cur, start = [], [], None
    prev_end = None
    for i, w in enumerate(d["words"]):
        if cur and (w["t0"] - prev_end > gap):
            lines.append((start, prev_end, cur))
            cur = []
        if not cur:
            start = w["t0"]
        cur.append(f"{w['w']}{'(?)' if w.get('p', 1) < 0.5 else ''}[{i}]")
        prev_end = w["t1"]
    if cur:
        lines.append((start, prev_end, cur))
    body = [f"# Transcript: {d['source']}", "",
            "Machine transcript for the paper edit. `(?)` = low confidence; `[n]` = word index. "
            "Verify by listening before captioning.", ""]
    body += [f"- {a:7.2f}-{b:7.2f}  {' '.join(ws)}" for a, b, ws in lines]
    Path(path).write_text("\n".join(body) + "\n")


# ---------- timeline geometry ----------

def out_fps(tl):
    f = tl.get("output", {}).get("fps", CFG["output_defaults"]["fps"])
    if f == "source":
        first = next(iter(tl["sources"].values()))
        f = inspect_media(rel(first))["video"]["avg_frame_rate"]
    fr = Fraction(str(f)).limit_denominator(1001)
    # iPhone 59.94/60 time bases: snap near-integer rates
    if abs(fr - round(fr)) < Fraction(1, 50):
        fr = Fraction(round(fr))
    return fr


def plan_segments(tl, fps):
    """Audio cuts are sample-accurate at the requested in/out. Picture boundaries fall on the nearest output
    frame of the audio timeline (plus any J-cut), so A/V sync stays within half a frame without padding audio."""
    segs = []
    t = 0.0
    raw = tl["segments"]
    for k, s in enumerate(raw):
        a_in, a_out = float(s["in"]), float(s["out"])
        if a_out <= a_in:
            raise SystemExit(f"segment {k + 1}: out <= in")
        j = s.get("jcut_ms", 0) / 1000 if k else 0.0
        j_next = raw[k + 1].get("jcut_ms", 0) / 1000 if k + 1 < len(raw) else 0.0
        end = t + (a_out - a_in)
        f0, f1 = round((t + j) * fps), round((end + j_next) * fps)
        v_in = a_in + (float(Fraction(f0) / fps) - t)
        segs.append({"src": s["src"], "a_in": a_in, "a_out": a_out, "v_in": v_in,
                     "v_out": v_in + float(Fraction(f1 - f0) / fps), "out_start": t, "out_end": end,
                     "note": s.get("note", ""), "pause_ok": s.get("pause_ok", False),
                     "group": s.get("group", k), "crop": s.get("crop")})
        t = end
    return segs


def src_to_out(segs, src, t):
    for s in segs:
        if s["src"] == src and s["a_in"] - 1e-6 <= t <= s["a_out"] + 1e-6:
            return s["out_start"] + (t - s["a_in"])
    return None


# ---------- captions ----------

PUNCT_END = re.compile(r"[.,!?;:]$")


def style_name(tl):
    """One caption style: CapCut Classic letters drawn by libass (config.json "style")."""
    return CFG["style"]


def kept_words(tl, segs):
    """Source words whose midpoint lies inside a kept segment, retimed onto the output timeline."""
    words_src = tl.get("captions", {}).get("words", {})  # {src_key: words.json}
    kept, cache = [], {}
    groups = {}
    for si, s in enumerate(segs):
        g = groups.setdefault((s["src"], s.get("group", si)), [])
        g.append(si)
    for (src, _), idx in groups.items():
        wf = words_src.get(src)
        if not wf:
            continue
        ws = cache.setdefault(wf, load_json(rel(wf))["words"])
        g0, g1 = segs[idx[0]]["a_in"], segs[idx[-1]]["a_out"]
        for w in ws:
            mid = (w["t0"] + w["t1"]) / 2
            if not (g0 <= mid <= g1):
                continue
            # a line split by tightening keeps all its words: a word whose (approximate) midpoint fell in a
            # removed pause is attached to the nearest kept piece of the same line
            si = min(idx, key=lambda i: 0 if segs[i]["a_in"] <= mid <= segs[i]["a_out"] else
                     min(abs(mid - segs[i]["a_in"]), abs(mid - segs[i]["a_out"])))
            s = segs[si]
            t0, t1 = min(max(w["t0"], s["a_in"]), s["a_out"]), max(min(w["t1"], s["a_out"]), s["a_in"])
            kept.append({"t0": s["out_start"] + t0 - s["a_in"], "t1": s["out_start"] + max(t1, t0) - s["a_in"],
                         "w": w["w"], "p": w.get("p", 1), "seg": si, "src": src,
                         "src_t0": w["t0"], "src_t1": w["t1"]})
    kept.sort(key=lambda x: (x["t0"], x["seg"]))
    return kept


def norm_word(s):
    return re.sub(r"[^a-z0-9']", "", s.lower())


def auto_captions(tl, segs):
    cs = tl.setdefault("captions", {})
    st = {**CFG["caption_style"], **cs.get("style", {})}
    strip = cs.get("strip_trailing", ".,")
    kept = kept_words(tl, segs)
    groups, cur = [], []
    for i, w in enumerate(kept):
        if cur:
            text_len = len(" ".join(x["w"] for x in cur + [w]))
            if (len(cur) >= st["max_words"] or text_len > st["max_chars"] or PUNCT_END.search(cur[-1]["w"])
                    or w["t0"] - cur[-1]["t1"] > 0.4 or w["seg"] != cur[-1]["seg"]):
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    items = []
    for k, g in enumerate(groups):
        start = g[0]["t0"]
        nxt = groups[k + 1][0]["t0"] if k + 1 < len(groups) else None
        end = g[-1]["t1"] + 0.15
        if nxt is not None and (nxt - g[-1]["t1"] < 0.5 or end > nxt):
            end = nxt
        end = min(end, segs[-1]["out_end"])
        words = [x["w"] for x in g]
        words[-1] = words[-1].rstrip(strip) or words[-1]
        items.append({"start": round(start, 3), "end": round(end, 3), "text": " ".join(words),
                      "bold": [], "uncertain": [x["w"] for x in g if x["p"] < 0.5]})
    cs["items"] = items
    return items


def ass_time(t):
    t = max(0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_escape(s):
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def ass_colour(level):
    v = max(0, min(255, round(255 * level)))
    return f"&H00{v:02X}{v:02X}{v:02X}"


HIGHLIGHT = "&H0000E1FF"  # CapCut-style yellow (#FFE100), BGR; per-word "highlight" lists in hook / caption items (brief 018)


def _hl(word, hi, white):
    core = re.sub(r"[^\w'$%-]", "", word).lower()
    return f"{{\\c{HIGHLIGHT}}}{ass_escape(word)}{{\\c{white}}}" if core and core in hi else ass_escape(word)


# Cards (29 Nov, from Mino Lee's 3.8M video): a block of text that stays on screen for a while, above all a list
# video's contents with times ("100 views – 0:08"), in the title's font and outline. One line per item.
CARD = {"size": 56, "outline": 3.0, "y_top": 420, "x": 140, "line_h": 1.25}


def card_geom(k, W):
    size = k.get("size", CARD["size"])
    lines = k["lines"]
    w = min(W, max(len(x) for x in lines) * size * 0.6)
    h = size * CARD["line_h"] * len(lines)
    left = k.get("align") == "left"
    x = k.get("x", CARD["x"]) if left else (W - w) / 2
    return size, lines, left, [x, k.get("y_top", CARD["y_top"]), w, h]


def card_text(k, W, white):
    size, lines, left, (x, y, w, h) = card_geom(k, W)
    hi = set(t.lower() for t in k.get("highlight", []))
    txt = "\\N".join(" ".join(_hl(t, hi, white) for t in ln.split(" ")) for ln in lines)
    pos = f"\\an7\\pos({int(x)},{int(y)})" if left else f"\\an8\\pos({W // 2},{int(y)})"
    fade = "\\fad(%d,0)" % int(k["fade_in_ms"]) if k.get("fade_in_ms") else ""
    return "{" + pos + "\\fs" + str(size) + fade + "}" + txt


def build_ass(tl, W, H, hlg):
    cap = {**CFG["caption_style"], **tl.get("captions", {}).get("style", {})}
    hook = {**CFG["hook_style"], **(tl.get("hook") or {}).get("style", {})}
    white = ass_colour(CFG["hlg"]["text_level"] if hlg else 1.0)
    fm, fb = CFG["fonts"]["caption"]["family"], CFG["fonts"]["bold"]["family"]
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
           "ScaledBorderAndShadow: yes", "YCbCr Matrix: None", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
           "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
           "MarginL, MarginR, MarginV, Encoding",
           f"Style: Caption,{fm},{cap['size']},{white},{white},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,"
           f"{cap['outline']},0,5,{cap['margin_x']},{cap['margin_x']},0,1",
           f"Style: Hook,{fb},{hook['size']},{white},{white},&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,"
           f"{hook['outline']},0,8,60,60,0,1",
           f"Style: Card,{fb},{CARD['size']},{white},{white},&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,"
           f"{CARD['outline']},0,8,60,60,0,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    h = tl.get("hook")
    if h and h.get("lines"):
        if len(h["lines"]) > hook["max_lines"]:
            raise SystemExit(f"hook has {len(h['lines'])} lines; preset allows {hook['max_lines']}")
        hi = set(w.lower() for w in h.get("highlight", []))
        txt = "\\N".join(" ".join(_hl(w, hi, white) for w in x.split(" ")) for x in h["lines"])
        # optional "hide": [[s, e], ...] windows where the title steps aside (e.g. a full-screen flash, brief 018)
        spans, t0 = [], h.get("start", 0)
        for a, b in sorted(h.get("hide", [])):
            if a > t0: spans.append((t0, a))
            t0 = max(t0, b)
        if t0 < h["end"]: spans.append((t0, h["end"]))
        for a, b in spans:
            out.append(f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Hook,,0,0,0,,"
                       f"{{\\an8\\pos({W // 2},{hook['y_top']})}}{txt}")
    for k in tl.get("cards") or []:
        out.append(f"Dialogue: 1,{ass_time(k['start'])},{ass_time(k['end'])},Card,,0,0,0,,{card_text(k, W, white)}")
    for c in tl.get("captions", {}).get("items", []):
        bold = set(b.lower() for b in c.get("bold", []))
        parts = []
        for word in c["text"].split(" "):
            core = re.sub(r"[^\w'$%-]", "", word).lower()
            if core and core in bold:
                parts.append(f"{{\\fn{fb}\\b1}}{ass_escape(word)}{{\\fn{fm}\\b0}}")
            else:
                w_out = _hl(word, set(x.lower() for x in c.get("highlight", [])), white)
                if core and core in set(x.lower() for x in c.get("italic", [])):  # emphasis word in italics (027)
                    w_out = f"{{\\i1}}{w_out}{{\\i0}}"
                parts.append(w_out)
        y = c.get("y", cap["y_center"])
        # optional per-video look (029): "pop_ms" scales each caption in from 88 %, "soft_shadow" [dx, dy, blur, alpha]
        # draws a blurred dark copy underneath (for captions without an outline)
        pop = cap.get("pop_ms")
        anim = f"\\fscx88\\fscy88\\t(0,{int(pop)},\\fscx100\\fscy100)" if pop else ""
        ss = cap.get("soft_shadow")
        if ss:
            dx, dy, bl, al = ss
            out.append(f"Dialogue: 0,{ass_time(c['start'])},{ass_time(c['end'])},Caption,,0,0,0,,"
                       f"{{\\an5\\pos({W // 2 + dx},{y + dy})\\1c&H000000&\\1a&H{int(al):02X}&\\bord0\\blur{bl}{anim}}}"
                       f"{re.sub(r'{[^}]*}', '', ' '.join(parts))}")
        out.append(f"Dialogue: 1,{ass_time(c['start'])},{ass_time(c['end'])},Caption,,0,0,0,,"
                   f"{{\\an5\\pos({W // 2},{y}){anim}}}{' '.join(parts)}")
    return "\n".join(out) + "\n"


def srt_time(t):
    ms = int(round(max(0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_srt(tl):
    rows = []
    for i, c in enumerate(tl.get("captions", {}).get("items", []), 1):
        rows.append(f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n")
    return "\n".join(rows)


def tighten_segments(tl, min_pause_ms=100, keep_ms=12, win_ms=5, above_floor_db=14, trim_edges=True):
    """Remove every silent stretch inside each kept line (user rule: all dead space, even the creator's own
    mid-phrase pauses). Silence = envelope below the source noise floor + 14 dB (room noise and soft breath)
    for at least min_pause_ms, after 15 ms max-smoothing. 100 ms default: shorter dips are often stop-consonant
    closures (e.g. before the final k of "trick" in video 001), which must not be cut. keep_ms of audio is left at each
    side, so a join carries about 2 x keep_ms of silence plus the words' own decay and soft onsets."""
    envs, out, removed = {}, [], []
    for gi, s in enumerate(tl["segments"]):
        src = s["src"]
        if src not in envs:
            env = pcm_env(rel(tl["sources"][src]), win_ms=win_ms)
            envs[src] = (env, pct(env, 0.05) + above_floor_db)
        env, thr = envs[src]
        a0, a1 = int(s["in"] * 1000 / win_ms), int(s["out"] * 1000 / win_ms)
        sm = [max(env[max(0, i - 1):i + 2]) for i in range(a0, a1)]
        pieces, start, i = [], s["in"], 0
        while i < len(sm):
            if sm[i] < thr:
                j = i
                while j < len(sm) and sm[j] < thr:
                    j += 1
                if (j - i) * win_ms >= min_pause_ms and i > 0 and j < len(sm):
                    t_end = (a0 + i) * win_ms / 1000 + keep_ms / 1000
                    t_next = (a0 + j) * win_ms / 1000 - keep_ms / 1000
                    pieces.append((start, t_end))
                    removed.append({"group": gi, "from": round(t_end, 3), "to": round(t_next, 3),
                                    "ms": round((t_next - t_end) * 1000)})
                    start = t_next
                i = j
            else:
                i += 1
        pieces.append((start, s["out"]))
        if trim_edges:  # outer edges too: drop near-floor lead-in/tail, keep keep_ms beyond the sound
            loud = [i for i in range(len(sm)) if sm[i] >= thr]
            if loud:
                e0 = max(s["in"], (a0 + loud[0]) * win_ms / 1000 - keep_ms / 1000)
                e1 = min(s["out"], (a0 + loud[-1] + 1) * win_ms / 1000 + keep_ms / 1000)
                pieces[0] = (max(pieces[0][0], e0), pieces[0][1])
                pieces[-1] = (pieces[-1][0], min(pieces[-1][1], e1))
        for k, (a, b) in enumerate(pieces):
            seg = {**s, "in": round(a, 3), "out": round(b, 3), "group": s.get("group", gi)}
            if k:
                seg.pop("jcut_ms", None)
                seg["note"] = s.get("note", "") + f" (tightened part {k + 1})"
            out.append(seg)
    return out, removed


def cmd_tighten(args):
    tl = load_json(rel(args.timeline))
    if any("(tightened" in s.get("note", "") for s in tl["segments"]) and not args.force:
        raise SystemExit("timeline already tightened; use --force to re-run on it")
    tl.setdefault("history", []).append({"tighten": now(), "segments_before": tl["segments"]})
    tl["segments"], removed = tighten_segments(tl, args.min_pause_ms, args.keep_ms)
    save_json(rel(args.timeline), tl)
    print(f"{len(removed)} pauses removed ({sum(r['ms'] for r in removed) / 1000:.2f} s); "
          f"{len(tl['segments'])} segments now")
    for r in removed:
        print(f"  line {r['group'] + 1}: {r['from']:.3f}-{r['to']:.3f} ({r['ms']} ms)")


def cmd_captions(args):
    tl = load_json(rel(args.timeline))
    if tl.get("captions", {}).get("items") and not args.force:
        raise SystemExit("captions.items already exist (possibly hand-edited). Use --force to regenerate.")
    fps = out_fps(tl)
    items = auto_captions(tl, plan_segments(tl, fps))
    save_json(rel(args.timeline), tl)
    unc = sum(1 for c in items if c["uncertain"])
    print(f"{len(items)} caption phrases written to {args.timeline}; {unc} contain low-confidence words")


# ---------- fonts ----------

def resolve_fonts():
    found = {}
    for role, f in CFG["fonts"].items():
        for d in CFG["font_dirs"]:
            p = sfconfig.kit_path(d) / f["file"]
            if p.exists():
                found[role] = {"path": str(p), "sha256": sha256(p), "expected_sha256": f.get("sha256"),
                               "family": f["family"]}
                break
        else:
            raise SystemExit(f"Font {f['file']} not found in {CFG['font_dirs']}. No substitute will be used.")
    return found


def stage_fonts(work):
    fonts = resolve_fonts()
    fd = work / "fonts"
    if fd.exists():
        shutil.rmtree(fd)
    fd.mkdir(parents=True)
    for f in fonts.values():
        dst = fd / Path(f["path"]).name
        if not dst.exists():  # caption and bold may be the same font file
            os.symlink(f["path"], dst)
    return fonts


def font_report(log_text, fonts):
    """libass logs memory-loaded fontsdir fonts by PostScript name and system fonts by file path.
    Pass only when every selection is one of the staged CapCut files and no glyph fell back."""
    sel = re.findall(r"fontselect: \((.*?), (\d+), (\d+)\) -> (.*?), (\d+), (\S+)", log_text)
    allowed = {Path(f["path"]).stem for f in fonts.values()}
    res = []
    ok = bool(sel)
    for fam, wt, it, path, idx, ps in sel:
        good = Path(path).stem in allowed and ps in allowed and "/" not in path
        ok &= good
        res.append({"request": f"{fam} w{wt}", "selected": path, "postscript": ps, "ok": good})
    missing = re.findall(r"Glyph 0x[0-9A-Fa-f]+ not found.*", log_text)
    if missing:
        ok = False
        res.append({"missing_glyphs": sorted(set(missing))[:20], "ok": False})
    return ok, res


# ---------- color chains ----------

def to_hlg_chain(kind, alpha=False, npl=None):
    """Convert an SDR (sRGB image or BT.709 video) input into the BT.2020 HLG working space.
    npl sets where SDR white lands: 203 = BT.2408 graphics white (75 % HLG); higher = brighter."""
    npl = npl or CFG["hlg"]["image_npl"]
    if kind == "image":
        fmt_in, tin = ("gbrapf32le" if alpha else "gbrpf32le"), "tin=iec61966-2-1:pin=709:min=gbr"
    else:
        fmt_in, tin = "gbrpf32le", "tin=709:pin=709:min=709:rin=tv"
    fmt_out = "yuva444p10le" if alpha else "yuv420p10le"
    return (f"format={fmt_in},zscale={tin}:t=arib-std-b67:p=2020:m=2020_ncl:r=tv:npl={npl},"
            f"format={fmt_out}")


ZS_PRIM = {"bt2020": "2020", "bt709": "709"}
ZS_MAT = {"bt2020nc": "2020_ncl", "bt709": "709"}


def to_sdr_chain(v):
    """Approved HDR->SDR route: the standard ffmpeg chain (zscale to linear light at npl=100, Hable tone mapping,
    BT.709). Input colour is named explicitly from ffprobe so untagged or mis-tagged frames are not guessed."""
    tin = {"HLG": "arib-std-b67", "PQ": "smpte2084"}[v["dynamic_range"]]
    pin, mat = ZS_PRIM.get(v.get("color_primaries")), ZS_MAT.get(v.get("color_space"))
    if not pin or not mat:
        raise SystemExit(f"HDR source with unsupported primaries/matrix ({v.get('color_primaries')}, "
                         f"{v.get('color_space')}); not converting it rather than guessing.")
    return CFG["tonemap"]["chain"].format(tin=tin, pin=pin, min=mat)


def source_conversion(v, color, label):
    """Filter text converting one video source into the output colour space, or refuse."""
    dr = v["dynamic_range"]
    if v.get("dolby_vision_side_data") and dr == "SDR":
        raise SystemExit(f"{label}: Dolby Vision without an HLG/PQ base layer is unsupported here.")
    if color == "sdr":
        if dr in ("HLG", "PQ"):
            return "," + to_sdr_chain(v)
        if v.get("color_primaries") == "bt2020":
            raise SystemExit(f"{label}: BT.2020 SDR source is not a verified input; refusing to relabel it.")
        return ""
    if dr == "PQ":
        raise SystemExit(f"{label}: PQ into an HLG output is not supported.")
    return "," + to_hlg_chain("video") if dr == "SDR" else ""


def seg_crop(s):
    """Optional per-segment punch-in (027): "crop": [x, y, w, h] in display pixels of the source, applied before
    the cover scale, so a jump cut can change the framing like the copied original."""
    c = s.get("crop")
    if not c:
        return ""
    x, y, w, h = (int(round(v)) for v in c)
    return f"crop={w}:{h}:{x}:{y},"


def broll_fit(b, info, W, H):
    """A B-roll clip's fit: its own "fit" when set; otherwise a horizontal clip in a vertical video is shown whole
    ("contain", bars above and below), never zoomed in to fill the frame (Jay, 035 v2: "you're too zoomed in in my
    b-roll"), and a vertical one fills it ("cover"). An optional "crop": [x, y, w, h] frames part of the clip first."""
    if b.get("fit"):
        return b["fit"]
    dw, dh = (info.get("display_size") or [0, 0])[:2]
    return "contain" if dw > dh and H > W and not b.get("crop") else "cover"


def geom(W, H, fit):
    if fit == "contain":
        return (f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black")
    return f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}"


# ---------- render ----------

def video_dir_of(timeline_path):
    return Path(rel(timeline_path)).resolve().parent.parent if Path(timeline_path).parent.name == "edit" \
        else Path(rel(timeline_path)).resolve().parent


def next_version(outroot):
    n = 1
    while (outroot / f"v{n}").exists():
        n += 1
    return f"v{n}"


def build_render(tl, segs, fps, W, H, mode, work, clean=False, proxy=False):
    """Returns (input args, filter script text, color_mode). proxy=True also makes [vproxy]/[aproxy]: the clean proxy
    (talking head and voice only, 540x960) from the same decoded takes, so one pass writes both files (035: the takes
    were decoded twice, once per file)."""
    srcinfo = {k: inspect_media(rel(p)) for k, p in tl["sources"].items()}
    main_dr = {i["video"]["dynamic_range"] for k, i in srcinfo.items() if any(s["src"] == k for s in segs)}
    want = tl.get("output", {}).get("color", CFG["output_defaults"]["color"])
    if want == "auto":  # earlier behaviour: keep HLG for HLG takes
        if len(main_dr) > 1 or "PQ" in main_dr:
            raise SystemExit("output.color auto needs all-HLG or all-SDR takes; choose sdr or hlg.")
        color = "hlg" if "HLG" in main_dr else "sdr"
    else:
        color = want
    if color not in ("sdr", "hlg"):
        raise SystemExit(f"output.color {color!r} unsupported")
    pix = "yuv420p10le" if color == "hlg" else "yuv420p"
    fit = tl.get("output", {}).get("fit", "cover")
    inputs, f = [], []
    n = 0
    vlab, alab = [], []
    for k, s in enumerate(segs):
        base = max(0.0, min(s["a_in"], s["v_in"]))
        end = max(s["a_out"], s["v_out"])
        inputs += ["-ss", f"{base:.6f}", "-t", f"{end - base + 0.1:.6f}", "-i", str(rel(tl["sources"][s["src"]]))]
        conv = source_conversion(srcinfo[s["src"]]["video"], color, f"take {s['src']}")
        if tl.get("_test_skip_conversion"):  # negative tests only: QA must catch the mislabelled output
            conv = ""
        sf = max(0, round((s["v_in"] - base) * fps))
        nf = round((s["v_out"] - s["v_in"]) * fps)
        f.append(f"[{n}:v]setpts=PTS-STARTPTS,fps={fps},trim=start_frame={sf}:end_frame={sf + nf},"
                 f"setpts=PTS-STARTPTS{conv},{seg_crop(s)}{geom(W, H, fit)},format={pix},setsar=1[v{k}]")
        fade = tl.get("join", {}).get("fade_ms", 4) / 1000
        ad = s["a_out"] - s["a_in"]
        # mono takes are duplicated to both channels at unity gain (the default upmix lowers each by 3 dB)
        layout = "pan=stereo|c0=c0|c1=c0" if (srcinfo[s["src"]].get("audio") or {}).get("channels") == 1 \
            else "aformat=channel_layouts=stereo"
        f.append(f"[{n}:a]atrim=start={s['a_in'] - base:.6f}:duration={ad:.6f},asetpts=PTS-STARTPTS,"
                 f"aresample=48000,{layout},"
                 f"afade=t=in:d={fade:.4f},afade=t=out:st={ad - fade:.6f}:d={fade:.4f}[a{k}]")
        vlab.append(f"[v{k}]")
        alab.append(f"[a{k}]")
        n += 1
    # Back onto exact frame times: concat counts in microseconds, so after a few joins its frames sit a few us before
    # the frame grid. A B-roll clip that starts exactly on the grid then isn't there yet for that frame, and the
    # talking head shows through for one frame between two back-to-back clips (found 23 Nov at 37.17 s).
    proxy = proxy and not clean
    mute = bool(tl.get("audio", {}).get("mute_source")) and not clean  # skits whose only sound is the music (022)
    f.append(f"{''.join(vlab)}concat=n={len(segs)}:v=1:a=0,fps={fps}[{'vcat_all' if proxy else 'vcat'}]")
    f.append(f"{''.join(alab)}concat=n={len(segs)}:v=0:a=1[{'acat_all' if proxy or mute else 'acat'}]")
    if proxy:
        f.append("[vcat_all]split=2[vcat][vpx]")
        f.append(f"[vpx]format={pix},{setparams(color)},scale=540:960[vproxy]")
        f.append("[acat_all]asplit=2[" + ("acat_src" if mute else "acat") + "][aproxy]")
        if mute:
            f.append("[acat_src]volume=0[acat]")
    elif mute:
        f.append("[acat_all]volume=0[acat]")
    cur = "vcat"
    total = segs[-1]["out_end"]
    if not clean:
        for i, b in enumerate(tl.get("broll", [])):
            # Snap to the output frame grid like stills. The clip starts one frame early and runs a few frames past
            # its window, so a frame is always ready on both sides of the switch; the enable window decides what
            # shows. Back-to-back clips share one switch point (half a frame before the grid line): no frame of the
            # talking head between them, and never two clips on one frame.
            fr = float(fps)
            g_s, g_e = round(b["start"] * fr) / fr, round(b["end"] * fr) / fr
            dur = g_e - g_s
            pad = 4 / fr
            pre = 1 / fr if b["in"] >= 1 / fr else 0.0
            inputs += ["-ss", f"{b['in'] - pre:.6f}", "-t", f"{dur + pad + pre + 0.1:.6f}", "-i",
                       str(rel(tl["sources"][b["src"]]))]
            binfo = inspect_media(rel(tl["sources"][b["src"]]))["video"]
            conv = source_conversion(binfo, color, f"B-roll {b['src']}")
            f.append(f"[{n}:v]trim=duration={dur + pad + pre:.6f},setpts=PTS-STARTPTS,fps={fps}{conv},"
                     f"{seg_crop(b)}{geom(W, H, broll_fit(b, binfo, W, H))},format={pix},setpts=PTS+{g_s - pre:.6f}/TB[b{i}]")
            f.append(f"[{cur}][b{i}]overlay=eof_action=pass:enable='gte(t,{g_s - 0.5 / fr:.6f})*lt(t,{g_e - 0.5 / fr:.6f})'"
                     f"{':format=yuv420p10' if color == 'hlg' else ''}[vb{i}]")
            cur = f"vb{i}"
            n += 1
        for i, o in enumerate(tl.get("overlays", [])):
            dur = o["end"] - o["start"]
            if "%" in o["file"]:  # numbered PNG sequence (generated animation), one frame per output frame
                inputs += ["-framerate", str(fps), "-i", str(rel(o["file"]))]
            else:
                # stills: snap start/end to the output frame grid; the image stream starts one frame early so its
                # first frame is ready, and the enable window covers frames s <= k/fps < e. Back-to-back stills then
                # switch on one exact frame: no empty frame, no frame showing both (2026-11-04 fix).
                fr = float(fps)
                g_s = round(o["start"] * fr) / fr
                g_e = round(o["end"] * fr) / fr
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{g_e - g_s + 3 / fr:.6f}", "-i", str(rel(o["file"]))]
            chain = "format=rgba"
            if o.get("crop"):
                cx, cy, cw, ch = o["crop"]
                chain += f",crop={cw}:{ch}:{cx}:{cy}"
            chain += f",scale={o['w']}:-2:flags=lanczos"
            if color == "hlg":
                chain += "," + to_hlg_chain("image", alpha=True)
            if o.get("fade_in_ms"):
                chain += f",fade=t=in:d={o['fade_in_ms'] / 1000:.3f}:alpha=1"
            if o.get("fade_out_ms"):
                chain += f",fade=t=out:st={dur - o['fade_out_ms'] / 1000:.3f}:d={o['fade_out_ms'] / 1000:.3f}:alpha=1"
            x = f"(W-w)/2" if o.get("x", "center") == "center" else str(o["x"])
            if "%" in o["file"]:
                pts0, en = o["start"], f"between(t,{o['start']:.4f},{o['end']:.4f})"
            else:
                pts0 = max(0.0, g_s - 1 / fr)
                en = f"gte(t,{g_s - 0.5 / fr:.6f})*lt(t,{g_e - 0.5 / fr:.6f})"
            f.append(f"[{n}:v]{chain},setpts=PTS-STARTPTS+{pts0:.6f}/TB[o{i}]")
            f.append(f"[{cur}][o{i}]overlay=x={x}:y={o['y']}:eof_action=pass:"
                     f"enable='{en}'"
                     f"{':format=yuv420p10' if color == 'hlg' else ''}[vo{i}]")
            cur = f"vo{i}"
            n += 1
        (work / "captions.ass").write_text(build_ass(tl, W, H, color == "hlg"))
        f.append(f"[{cur}]ass=filename=captions.ass:fontsdir=fonts,format={pix},{setparams(color)}[vout]")
    else:
        f.append(f"[{cur}]format={pix},{setparams(color)}[vout]")
    acur = "acat"
    m = tl.get("music")
    if m and not clean:
        inputs += ["-stream_loop", "-1" if m.get("loop") else "0", "-i", str(rel(m["file"]))]
        fo = m.get("fade_out", 1.0)
        f.append(f"[{n}:a]atrim=start={m.get('in', 0):.3f},asetpts=PTS-STARTPTS,aresample=48000,"
                 f"aformat=channel_layouts=stereo,atrim=duration={total:.6f},volume={m.get('gain_db', -20)}dB,"
                 f"afade=t=out:st={max(0, total - fo):.3f}:d={fo:.3f}[mus]")
        if m.get("duck", True):
            f.append("[acat]asplit[vox][sc]")
            f.append(f"[mus][sc]sidechaincompress=threshold={m.get('duck_threshold', 0.02)}:"
                     f"ratio={m.get('duck_ratio', 6)}:attack=20:release=350[musd]")
            f.append("[vox][musd]amix=inputs=2:normalize=0:duration=first[amix]")
        else:
            f.append("[acat][mus]amix=inputs=2:normalize=0:duration=first[amix]")
        acur = "amix"
        n += 1
    # Sound effects (29 Nov): subtle one-shots ("sfx": [{"file", "at", "gain_db"}]), only when the creator asks. Never in
    # the clean proxy, so the voice, its joins and the dead space are still checked on the voice alone.
    fx = [] if clean else (tl.get("sfx") or [])
    if fx:
        tags = []
        for j, e in enumerate(fx):
            inputs += ["-i", str(rel(e["file"]))]
            ms = max(0, int(round(float(e["at"]) * 1000)))
            f.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={e.get('gain_db', -24)}dB,"
                     f"adelay={ms}|{ms}[fx{j}]")
            tags.append(f"[fx{j}]")
            n += 1
        f.append(f"[{acur}]{''.join(tags)}amix=inputs={len(fx) + 1}:normalize=0:duration=first[afx]")
        acur = "afx"
    ln = tl.get("audio", {}).get("normalize_lufs")
    if ln is not None and not clean:
        f.append(f"[{acur}]loudnorm=I={ln}:TP={tl['audio'].get('true_peak', -1)}:LRA=11[aout]")
    else:
        f.append(f"[{acur}]anull[aout]")
    return inputs, ";\n".join(f), color


def setparams(color):
    # FFmpeg 8 takes stream colour tags from frame properties, so tag frames in the graph.
    if color == "hlg":
        return "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv"
    return "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"


def color_tags(color):
    if color == "hlg":
        return ["-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc",
                "-color_range", "tv"]
    return ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]


def cmd_render(args):
    tlp = rel(args.timeline)
    tl = load_json(tlp)
    vdir = video_dir_of(args.timeline)
    W, H = tl.get("output", {}).get("width", 1080), tl.get("output", {}).get("height", 1920)
    fps = out_fps(tl)
    segs = plan_segments(tl, fps)
    ver = args.version or next_version(vdir / "output")
    od = vdir / "output" / ver
    od.mkdir(parents=True, exist_ok=True)
    work = od / "work"
    work.mkdir(exist_ok=True)
    fonts = stage_fonts(work)
    name = tl.get("name", vdir.name)
    outs = {}
    level = None
    # The clean proxy first, then the render, brought to delivery loudness right away: the render is the last file
    # written, so Thespis (which takes a render left alone for 20 s as done) never measures it half made.
    # One pass decodes the takes once and writes both files: the clean proxy (talking head and voice only, 540x960,
    # for the face, dead-space and voice checks) and the render. The render is brought to delivery loudness right
    # after, in place.
    proxy = not args.no_proxy
    inputs, graph, color = build_render(tl, segs, fps, W, H, args, work, proxy=proxy)
    gfile = work / "filter.txt"
    gfile.write_text(graph + "\n")
    outp = od / f"{name}_{ver}.mp4"
    key = ("draft_" if args.draft else "") + color
    enc = CFG["encode"][key]
    if args.draft and not ON_MAC:  # drafts use Apple's hardware encoder on a Mac; elsewhere a fast software one
        enc = CFG["encode"].get(key + "_cpu") or CFG["encode"][color]
    # The clean proxy is only looked at by the checks: Apple's hardware encoder on a Mac, the fastest x264 elsewhere.
    proxy_enc = ["-c:v", "h264_videotoolbox", "-b:v", "4M"] if ON_MAC else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23"]
    cmd = [FFMPEG, "-hide_banner", "-y", *inputs, *graph_file(gfile.name)]
    if proxy:
        outs["proxy"] = od / f"{name}_{ver}_clean_proxy.mp4"
        cmd += ["-map", "[vproxy]", "-map", "[aproxy]", *proxy_enc, "-pix_fmt", "yuv420p",
                *CFG["encode"]["audio"], *color_tags(color), "-r", str(fps), "-movflags", "+faststart", str(outs["proxy"])]
    cmd += ["-map", "[vout]", "-map", "[aout]", *enc, *CFG["encode"]["audio"], *color_tags(color),
            "-r", str(fps), "-movflags", "+faststart", str(outp)]
    (work / "render.sh").write_text("#!/bin/sh\ncd \"$(dirname \"$0\")\"\n" + " ".join(_sh(c) for c in cmd) + "\n")
    print("render ->", outp)
    started = time.time()
    p = run(cmd, cwd=work, check=False)
    (work / "render.log").write_text(p.stderr or "")
    if p.returncode != 0:
        sys.stderr.write((p.stderr or "")[-3000:])
        raise SystemExit("render failed; see " + str(work / "render.log"))
    outs["main"] = outp
    level = level_loudness(outp, work)
    ok, sel = font_report(p.stderr, fonts)
    print("fonts:", "OK" if ok else "CHECK FAILED", [s.get("postscript") for s in sel])
    if not ok and (tl.get("captions", {}).get("items") or tl.get("hook")):
        print("WARNING: font selection not verified; do not deliver until fixed.")
    print(f"rendered in {time.time() - started:.0f} s")
    (od / "captions.srt").write_text(build_srt(tl))
    shutil.copy(work / "captions.ass", od / "captions.ass")
    save_json(od / "timeline.snapshot.json", tl)
    save_json(od / "render_meta.json", {"version": ver, "created": now(), "fps": str(fps), "W": W, "H": H,
                                         "color": color, "draft": bool(args.draft), "segments": segs,
                                         "style": style_name(tl),
                                         # file names inside the version folder, so the folder can be moved whole
                                         "fonts": fonts, "output": outs["main"].name,
                                         "clean_proxy": outs["proxy"].name if "proxy" in outs else None,
                                         "loudness": level})
    write_cutlist(tl, segs, od / "cutlist.md")
    print("done:", od)


def _sh(c):
    c = str(c)
    return c if re.fullmatch(r"[\w./:=+-]+", c) else "'" + c.replace("'", "'\\''") + "'"


def write_cutlist(tl, segs, path):
    rows = ["# Cut list", "", "Source-timestamped segments. Audio cuts are sample-accurate; picture cuts fall on the nearest output frame.", ""]
    for i, s in enumerate(segs, 1):
        rows.append(f"{i}. {s['src']} {s['a_in']:.3f}-{s['a_out']:.3f}s -> out {s['out_start']:.3f}-"
                    f"{s['out_end']:.3f}s {('(picture ' + format(s['v_in'], '.3f') + ')') if s['v_in'] != s['a_in'] else ''}"
                    f" {s['note']}")
    rows += ["", "## Overlays / B-roll", ""]
    for o in tl.get("overlays", []):
        rows.append(f"- {o['start']:.2f}-{o['end']:.2f}s {o['file']} w={o['w']} y={o['y']} "
                    f"source={o.get('source_url', 'NOT RECORDED')}")
    for b in tl.get("broll", []):
        rows.append(f"- B-roll {b['src']} from {b['in']:.2f}s at {b['start']:.2f}-{b['end']:.2f}s")
    if tl.get("music"):
        rows += ["", f"Music: {tl['music']['file']} gain {tl['music'].get('gain_db', -20)} dB, "
                     f"license: {tl['music'].get('license', 'NOT RECORDED')}"]
    for e in tl.get("sfx") or []:
        rows.append(f"- Sound effect {e['file']} at {float(e['at']):.2f}s, {e.get('gain_db', -24)} dB")
    for k in tl.get("cards") or []:
        rows.append(f"- Card {k['start']:.2f}-{k['end']:.2f}s: {' / '.join(k['lines'])}")
    Path(path).write_text("\n".join(rows) + "\n")


# ---------- QA ----------

def pcm_env(path, start=None, dur=None, sr=48000, win_ms=5, highpass=None):
    cmd = [FFMPEG, "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.4f}", "-t", f"{dur:.4f}"]
    cmd += ["-i", str(path), "-vn"]
    if highpass:  # the hiss band: s, sh, f, th and the t/k/p bursts are loud here while quiet overall
        cmd += ["-af", f"highpass=f={highpass},highpass=f={highpass}"]
    cmd += ["-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    n = int(sr * win_ms / 1000)
    env = []
    for i in range(0, len(a) - n + 1, n):
        s = sum(x * x for x in a[i:i + n]) / n
        env.append(10 * math.log10(s / (32768 ** 2) + 1e-12))
    return env


def pct(xs, q):
    s = sorted(xs)
    return s[min(len(s) - 1, max(0, int(q * len(s))))]


def check_joins(out_path, segs, words_by_src, win_ms=5, source_floor_db=None):
    """Silence threshold comes from the SOURCE noise floor when given: in a tightly cut output the quietest
    5 % of frames are soft speech, so an output-derived floor over-counts word decay as dead air."""
    env = pcm_env(out_path, win_ms=win_ms)
    floor, speech = pct(env, 0.05), pct(env, 0.90)
    if source_floor_db is not None:
        floor = source_floor_db
    thr = max(floor + 8, speech - 40)
    res = []
    for k in range(1, len(segs)):
        t = segs[k]["out_start"]
        i = int(t * 1000 / win_ms)
        lo = i
        while lo > 0 and env[lo - 1] < thr:
            lo -= 1
        hi = i
        while hi < len(env) and env[hi] < thr:
            hi += 1
        gap = (hi - lo) * win_ms if (i < len(env) and env[i] < thr) or (i > 0 and env[i - 1] < thr) else 0
        before = max(env[max(0, i - 2):i] or [-120])
        after = max(env[i:i + 2] or [-120])
        hot = before > speech - 12 and after > speech - 12
        r = {"join": k, "out_t": round(t, 3), "gap_ms": gap, "pause_ok": segs[k]["pause_ok"],
             "edge_db": [round(before, 1), round(after, 1)], "continuous_sound_at_cut": hot, "issues": []}
        if gap > 80 and not segs[k]["pause_ok"]:
            r["issues"].append(f"FAIL gap {gap} ms > 80 ms")
        elif gap > 20 and not segs[k]["pause_ok"]:
            r["issues"].append(f"WARN gap {gap} ms > 20 ms target (check if it is word decay/breath)")
        if hot:
            r["issues"].append("WARN loud on both sides of cut: listen for clipped onset/tail")
        res.append(r)
    for k, s in enumerate(segs):
        for w in words_by_src.get(s["src"], []):
            for edge, t in (("in", s["a_in"]), ("out", s["a_out"])):
                if w["t0"] + 0.015 < t < w["t1"] - 0.015:
                    res.append({"join": k, "segment_edge": edge, "issues": [
                        f"WARN {edge}-point {t:.3f}s is inside transcribed word '{w['w']}' "
                        f"({w['t0']:.2f}-{w['t1']:.2f}); whisper times are approximate, verify by ear"]})
    return {"noise_floor_db": round(floor, 1), "speech_p90_db": round(speech, 1), "threshold_db": round(thr, 1),
            "joins": res}


def loudness(path):
    p = run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
            check=True)
    txt = p.stderr[p.stderr.rfind("Summary:"):]
    g = lambda pat: (lambda m: float(m.group(1)) if m else None)(re.search(pat, txt))
    return {"integrated_lufs": g(r"I:\s+(-?[\d.]+) LUFS"), "lra_lu": g(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak_dbtp": g(r"Peak:\s+(-?[\d.]+) dBFS")}


LOUD_TARGET, LOUD_TP = -14.0, -1.0


def level_loudness(path, work):
    """Every render leaves at delivery loudness (-14 LUFS, true peak at most -1 dBTP), so a quiet take (the mic far
    from the mouth) never goes out quiet: the apps play it low, and TikTok dropped the music under one (creator, video
    028, 26 Nov). editor/tools/loudness.py does it; the picture is copied untouched. The clean proxy keeps the voice as
    cut, for the QA checks that compare it with the source. A render already within 1 LU of the target is left alone
    (music supplied "as it is", say)."""
    before = loudness(path)
    i, tp = before.get("integrated_lufs"), before.get("true_peak_dbtp")
    if i is None or i < -70:
        return {"applied": False, "reason": "no sound to level", "before": before}
    if abs(i - LOUD_TARGET) <= 1.0 and tp is not None and tp <= LOUD_TP:
        return {"applied": False, "reason": "already at delivery loudness", "before": before, "after": before}
    tmp = Path(work) / ("leveled" + Path(path).suffix)
    p = run([sys.executable, Path(__file__).resolve().parent / "tools" / "loudness.py", path, tmp,
             "--target", LOUD_TARGET, "--tp", LOUD_TP], check=False)
    if p.returncode != 0 or not tmp.exists():
        print("WARNING: loudness not applied; run editor/tools/loudness.py on this render before it goes out:",
              (p.stderr or "")[-600:])
        return {"applied": False, "reason": "loudness.py failed", "before": before}
    os.replace(tmp, path)
    after = loudness(path)
    print(f"loudness: {i:.1f} -> {after['integrated_lufs']:.1f} LUFS, true peak {after['true_peak_dbtp']:.1f} dBTP")
    return {"applied": True, "before": before, "after": after}


def measure_ass_boxes(tl, W, H, od):
    """Exact caption boxes for libass (capcut style): draw the version's captions.ass over black at each caption's
    midpoint and take the bounding box of every lit pixel (fill, outline and shadow edges included via a low threshold).
    Returns None when the .ass or its fonts are missing, so the caller falls back to the estimate."""
    ass, fonts = Path(od) / "work" / "captions.ass", Path(od) / "work" / "fonts"
    items = tl.get("captions", {}).get("items", [])
    if not items or not ass.exists() or not fonts.exists():
        return None
    fps = 30
    total = max(c["end"] for c in items) + 0.2
    frames = [max(0, int((c["start"] + c["end"]) / 2 * fps)) for c in items]
    # captions only: a title pinned for the whole video (026) would otherwise be measured as part of every caption box
    only = Path(od) / "work" / "captions_measure.ass"
    only.write_text("".join(l for l in ass.read_text().splitlines(True)
                            if not (l.startswith("Dialogue:") and l.split(",")[3].strip() in ("Hook", "Card"))))
    with tempfile.TemporaryDirectory() as td:
        # -fps_mode passthrough: FFmpeg 9 removed -vsync, which made this measurement fall back to the estimate (026)
        # In batches of 60 frames (035): a select expression with ~240 terms fails to parse and the check fell back to
        # the centred estimate.
        uniq, files = sorted(set(frames)), []
        for b0 in range(0, len(uniq), 60):
            part = uniq[b0:b0 + 60]
            sel = "+".join(f"eq(n\\,{n})" for n in part)
            bd = Path(td) / f"b{b0:05d}"
            bd.mkdir()
            r = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={fps}:d={total:.3f}",
                                "-vf", f"ass=filename={only.name}:fontsdir=fonts,select='{sel}',format=gray", "-fps_mode", "passthrough",
                                "-f", "image2", str(bd / "%05d.png")], cwd=str(Path(od) / "work"), capture_output=True)
            got = sorted(bd.glob("*.png"))
            if r.returncode or len(got) != len(part):
                return None
            files += got
        by_frame = dict(zip(uniq, files))
        boxes = []
        for c, n in zip(items, frames):
            raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(by_frame[n]), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                                 capture_output=True).stdout
            rows = [y for y in range(0, H, 2) if max(raw[y * W:(y + 1) * W:2]) > 24]
            if not rows:
                continue
            y0, y1 = rows[0], rows[-1] + 2
            cols = [x for x in range(0, W, 2) if any(raw[y * W + x] > 24 for y in range(y0, min(H, y1), 2))]
            x0, x1 = cols[0], cols[-1] + 2
            boxes.append(("caption", c["start"], c["end"], [x0, y0, x1 - x0, y1 - y0], c["text"]))
        return boxes


def caption_boxes(tl, W, H, meta=None, od=None):
    cap = {**CFG["caption_style"], **tl.get("captions", {}).get("style", {})}
    hook = {**CFG["hook_style"], **(tl.get("hook") or {}).get("style", {})}
    measured = measure_ass_boxes(tl, W, H, od) if od else None
    if measured:  # capcut/libass captions: exact pixel boxes (2026-11-12; the 0.56 x size estimate was ~25 % too wide)
        boxes = measured
        hk = tl.get("hook")
        if hk and hk.get("lines"):
            w = min(W, max(len(x) for x in hk["lines"]) * hook["size"] * 0.6)
            h = hook["size"] * 1.2 * len(hk["lines"])
            boxes.append(("hook", hk.get("start", 0), hk["end"], [(W - w) / 2, hook["y_top"], w, h], " / ".join(hk["lines"])))
        return boxes + card_boxes(tl, W)
    boxes = []
    for c in tl.get("captions", {}).get("items", []):
        w = min(W, len(c["text"]) * cap["size"] * 0.56 + 2 * cap["outline"])
        h = cap["size"] * 1.25
        y = c.get("y", cap["y_center"])
        boxes.append(("caption", c["start"], c["end"], [(W - w) / 2, y - h / 2, w, h], c["text"]))
    hk = tl.get("hook")
    if hk and hk.get("lines"):
        w = min(W, max(len(x) for x in hk["lines"]) * hook["size"] * 0.6)
        h = hook["size"] * 1.2 * len(hk["lines"])
        boxes.append(("hook", hk.get("start", 0), hk["end"], [(W - w) / 2, hook["y_top"], w, h], " / ".join(hk["lines"])))
    return boxes + card_boxes(tl, W)


def card_boxes(tl, W):
    return [("card", k["start"], k["end"], card_geom(k, W)[3], " / ".join(k["lines"])) for k in tl.get("cards") or []]


def alpha_bbox(pattern, n_samples=12, thr=40):
    """Union bounding box of visible pixels (alpha >= thr) over sampled frames of a PNG sequence."""
    import glob
    files = sorted(glob.glob(str(rel(pattern)).replace("%05d", "*")))
    if not files:
        return None
    pick = files[::max(1, len(files) // n_samples)]
    x0 = y0 = 10 ** 9; x1 = y1 = -1
    for f in pick:
        w, h = (lambda v: (v["coded_size"][0], v["coded_size"][1]))(inspect_media(f)["video"])
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                             stdout=subprocess.PIPE, check=True).stdout
        a = raw[3::4].translate(bytes(1 if v >= thr else 0 for v in range(256)))
        for y in range(0, h, 2):
            row = a[y * w:(y + 1) * w]
            i = row.find(b"\x01")
            if i != -1:
                y0, y1 = min(y0, y), max(y1, y)
                x0, x1 = min(x0, i), max(x1, row.rfind(b"\x01"))
    return None if y1 < 0 else (x0, y0, x1 - x0 + 1, y1 - y0 + 1, w, h)


def overlay_boxes(tl, W):
    boxes = []
    for o in tl.get("overlays", []):
        if o.get("full_frame"):  # full-screen cutaway replaces the picture: no bounds/caption-gap/eye checks apply
            continue
        iw, ih = (o["crop"][2], o["crop"][3]) if o.get("crop") else \
            (lambda v: (v["coded_size"][0], v["coded_size"][1]))(inspect_media(rel(o["file"].replace("%05d", "00001")) if "%" in o["file"] else rel(o["file"]))["video"])
        sc = o["w"] / iw
        h = round(ih * sc / 2) * 2
        x = (W - o["w"]) / 2 if o.get("x", "center") == "center" else o["x"]
        box = [x, o["y"], o["w"], h]
        if not o.get("crop") and str(o["file"]).lower().endswith(".png"):  # transparent canvas/still: use the visible pixels
            bb = alpha_bbox(o["file"])
            if bb:
                box = [x + bb[0] * sc, o["y"] + bb[1] * sc, bb[2] * sc, bb[3] * sc]
        boxes.append(("overlay", o["start"], o["end"], box, o["file"]))
    return boxes


def check_layout(boxes, W, H):
    """Captions, hook titles and images all stay inside the personal safe zone (config.json "layout")."""
    res = []
    for kind, s, e, (x, y, w, h), label in boxes:
        L = CFG["layout"]
        issues = []
        if y < L["top"]:
            issues.append(f"top edge y={y:.0f} above {L['top']}")
        if y + h > L["bottom"]:
            issues.append(f"bottom edge y={y + h:.0f} below {L['bottom']}")
        if y + h > L["right_clear_from_y"] and x + w > W - L["right_clear"]:
            issues.append(f"right edge x={x + w:.0f} enters right-side UI zone (lower half)")
        if x < 0 or x + w > W:
            issues.append("outside frame horizontally")
        res.append({"kind": kind, "t": [s, e], "box": [round(v) for v in (x, y, w, h)], "label": label,
                    "issues": issues, "bounds": L})
    return res


# Kit Python packages in Claude's cloud (pip --target by setup.py --cloud): OpenCV for the face check.
PY_DIR = sfconfig.user_config_path().parent / "py"
# A face check this computer can't do: said in the chat and listed for a look, but it doesn't stop a version (qa).
FACE_NEEDS_MAC = "the face check needs a Mac: check by eye that nothing covers the face"
FACE_NOT_BUILT = "editor/bin/facedetect not built"
FACE_WONT_RUN = "the face helper doesn't run on this computer: check by eye that nothing covers the face"
FACE_CV_BROKEN = "OpenCV is here but its face finder didn't load: check by eye that nothing covers the face"
FACE_NOT_HERE = (FACE_NEEDS_MAC, FACE_NOT_BUILT, FACE_WONT_RUN, FACE_CV_BROKEN)
FACE_NO_FACE = "NOT CHECKED (no face detected)"


def opencv_here():
    """Whether OpenCV is installed for this Python: in ~/.thespis/editor/py (setup.py --cloud) or where Python looks.
    Only looks for it: the face helper loads it in its own process."""
    import importlib.machinery
    return importlib.machinery.PathFinder.find_spec("cv2", [str(PY_DIR), *sys.path]) is not None


def check_faces(proxy, boxes, W, H, sample_fps, tmp):
    """Nothing on screen covers the eyes, on the clean proxy's frames. The faces come from Apple Vision on a Mac
    (editor/bin/facedetect) and from OpenCV's face finder elsewhere (editor/tools/facedetect_cv.py, Claude's cloud),
    which print the same lines."""
    env = None
    if ON_MAC:
        det = EDITOR / "bin" / "facedetect"
        if not det.exists():
            return {"status": "NOT CHECKED", "reason": FACE_NOT_BUILT}
        cmd, method = [det], "Apple Vision"
    else:
        if not opencv_here():
            return {"status": "NOT CHECKED", "reason": FACE_NEEDS_MAC}
        cmd, method = [sys.executable, EDITOR / "tools" / "facedetect_cv.py"], "OpenCV's face finder"
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (str(PY_DIR), os.environ.get("PYTHONPATH")) if x)}
    if not proxy or not Path(proxy).exists():
        return {"status": "NOT CHECKED", "reason": "no clean proxy"}
    fr = Path(tmp) / "faces"
    fr.mkdir()
    run([FFMPEG, "-v", "error", "-i", proxy, "-vf", f"fps={sample_fps}", str(fr / "%05d.png")])
    files = sorted(fr.glob("*.png"))
    if not files:
        return {"status": "NOT CHECKED", "reason": "no frames"}
    try:
        p = subprocess.run([str(c) for c in [*cmd, *files]], env=env, capture_output=True, text=True)
    except OSError:  # an Apple silicon program on another Mac
        return {"status": "NOT CHECKED", "reason": FACE_WONT_RUN}
    if p.returncode == 3 and not ON_MAC:  # OpenCV that won't load, or one without its face finder (OpenCV 5)
        return {"status": "NOT CHECKED", "reason": FACE_CV_BROKEN}
    if p.returncode != 0:
        last = (p.stderr or "").strip().splitlines()[-1:] or ["no reason given"]
        return {"status": "NOT CHECKED", "reason": f"the face finder stopped ({last[0][:200]})"}
    # a frame it couldn't read has no size: left out
    out = [d for d in (json.loads(x) for x in p.stdout.strip().splitlines() if x.strip()) if d.get("w") and d.get("h")]
    if not out:
        return {"status": "NOT CHECKED", "reason": "the face finder couldn't read the frames"}
    samples, issues, noface = [], [], 0
    min_clear = None
    for d in out:
        t = (int(Path(d["file"]).stem) - 1) / sample_fps
        sx, sy = W / d["w"], H / d["h"]
        faces = d.get("faces", [])
        if not faces:
            noface += 1
            continue
        f0 = max(faces, key=lambda f: f["box"][2] * f["box"][3])
        fx, fy, fw, fh = f0["box"][0] * sx, f0["box"][1] * sy, f0["box"][2] * sx, f0["box"][3] * sy
        eye_top = f0.get("eye_top", f0["box"][1] + f0["box"][3] * 0.35) * sy
        eye_bot = f0.get("eye_bottom", eye_top / sy + 10) * sy
        for kind, s, e, (x, y, w, h), label in boxes:
            if not (s <= t <= e):
                continue
            covers_eyes = x < fx + fw and x + w > fx and y < eye_bot and y + h > eye_top
            if kind == "overlay":
                clear = eye_top - (y + h)
                min_clear = clear if min_clear is None else min(min_clear, clear)
            if covers_eyes:
                issues.append(f"FAIL t={t:.2f}s {kind} '{label}' overlaps eyes (eye band y={eye_top:.0f}-{eye_bot:.0f})")
        samples.append(t)
    status = "FAIL" if issues else FACE_NO_FACE if noface == len(out) else \
        "PASS (sampled)" if noface == 0 else "WARN (face missing in some samples)"
    return {"status": status, "method": f"{method} on clean proxy sampled at {sample_fps} fps",
            "samples": len(out), "frames_without_face": noface, "min_overlay_clearance_above_eyes_px":
                None if min_clear is None else round(min_clear), "issues": issues[:50]}


def check_color(tl, segs, out_path, meta, tmp, W, H):
    """Compare source and output at sample times in the bottom band (y>=1560), where no graphics are placed."""
    res = []
    color = meta["color"]
    times = [s["out_start"] + (s["out_end"] - s["out_start"]) / 2 for s in segs[:4]]
    for t in times:
        s = next(x for x in segs if x["out_start"] <= t <= x["out_end"])
        st = s["v_in"] + (t - s["out_start"])
        src_key, fit = s["src"], tl.get("output", {}).get("fit", "cover")
        # a B-roll clip covering this moment is what the output shows: compare with that clip (026: the hook's B-roll
        # sat on the first sample and failed the check although both conversions were right)
        br = next((b for b in tl.get("broll", []) if b["start"] <= t < b["end"]), None)
        if br:
            src_key, st, fit = br["src"], br["in"] + (t - br["start"]), br.get("fit", "cover")
        src = rel(tl["sources"][src_key])
        pix = "yuv420p10le" if color == "hlg" else "yuv420p"
        a, b = Path(tmp) / f"src_{t:.2f}.png", Path(tmp) / f"out_{t:.2f}.png"
        g = ("" if br else seg_crop(s)) + geom(W, H, fit)  # 028: a punch-in segment is compared with the same crop
        conv = source_conversion(inspect_media(src)["video"], color, src_key)
        stats = []
        for inp, ss, vf in ((src, st, f"{conv.lstrip(',')}{',' if conv else ''}{g},format={pix}"), (out_path, t, f"format={pix}")):
            p = run([FFMPEG, "-hide_banner", "-ss", f"{ss:.4f}", "-i", inp, "-frames:v", "1", "-vf",
                     f"{vf},crop={W}:{H - 1560}:0:1560,signalstats,metadata=print", "-f", "null", "-"])
            m = dict(re.findall(r"lavfi\.signalstats\.(YAVG|UAVG|VAVG)=([\d.]+)", p.stderr))
            stats.append({k: float(v) for k, v in m.items()})
        d = {k: round(stats[1][k] - stats[0][k], 2) for k in ("YAVG", "UAVG", "VAVG") if k in stats[0]}
        res.append({"out_t": round(t, 2), "source_t": round(st, 2), "source": stats[0], "output": stats[1], "delta": d})
    scale = 1023 if meta["color"] == "hlg" else 255
    worst = max((abs(v) for r in res for v in r["delta"].values()), default=0)
    return {"status": "PASS" if worst <= 0.01 * scale else "WARN" if worst <= 0.03 * scale else "FAIL", "method":
            "mean Y/U/V in bottom band: output vs source passed through the same approved conversion/scaling "
            "(detects an extra grade, skipped or doubled conversion), sampled at segment midpoints",
            "max_abs_delta_code_values": worst, "samples": res}


def comparison_sheet(tl, segs, out_path, meta, dest, W, H):
    """Side-by-side source|output stills at segment midpoints for visual review (signal values, not tone-mapped)."""
    dest.mkdir(parents=True, exist_ok=True)
    made = []
    for s in segs[:4]:
        t = s["out_start"] + (s["out_end"] - s["out_start"]) / 2
        st = s["v_in"] + (t - s["out_start"])
        g = geom(W, H, tl.get("output", {}).get("fit", "cover"))
        conv = source_conversion(inspect_media(rel(tl["sources"][s["src"]]))["video"], meta["color"], s["src"])
        o = dest / f"compare_{t:06.2f}s.png"
        run([FFMPEG, "-v", "error", "-y", "-ss", f"{st:.4f}", "-i", rel(tl["sources"][s["src"]]), "-ss", f"{t:.4f}",
             "-i", out_path, "-filter_complex",
             f"[0:v]{conv.lstrip(',')}{',' if conv else ''}{g},scale=540:960,setsar=1[a];[1:v]scale=540:960,setsar=1[b];[a][b]hstack", "-frames:v", "1", o])
        made.append(str(o))
    return made


def join_assets(out_path, segs, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for k in range(1, len(segs)):
        t = segs[k]["out_start"]
        a = max(0, t - 0.6)
        run([FFMPEG, "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", "1.2", "-i", out_path, "-vn",
             dest / f"join{k:02d}_{t:06.2f}s.wav"])
        run([FFMPEG, "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", "1.2", "-i", out_path, "-filter_complex",
             "aformat=channel_layouts=mono,showwavespic=s=1200x240:colors=white,"
             "drawbox=x=600:y=0:w=2:h=240:color=red:t=fill", "-frames:v", "1",
             dest / f"join{k:02d}_{t:06.2f}s.png"])


def check_words(tl, segs, heard, words_by_src):
    """What the version says, against what it should say (2026-12-01, video 035: a quiet word from an older take was
    left in front of "But if you trust your gut", and Jay found it "really weird"). `heard`: the words transcribed from
    the voice of the render (the dead-space check's). What it should say: the line each segment's note names
    ("L12: But if you trust your gut…"), or else the source words inside the kept segments, whichever matches better.
    Extra words heard right at a cut (a word from another take, a false start) fail; other differences are listed to
    listen to (speech recognition mishears too)."""
    if not heard:
        return {"status": "NOT CHECKED", "reason": "no words heard (no speech model, or no clean proxy)"}
    norm = lambda w: re.sub(r"[^\w']", "", str(w).lower().replace("’", "'"))
    # "all-in" and "all in", "full-time" and "full time" are the same words
    got = [{**w, "w": part} for w in heard for part in re.split(r"[-–—]", str(w["w"])) if norm(part)]
    from_src = [w["w"] for s in segs for w in words_by_src.get(s["src"], [])
                if s["a_in"] <= (w["t0"] + w["t1"]) / 2 <= s["a_out"]]
    lines, prev = [], None
    for s in segs:
        n = (s.get("note") or "").strip()
        if n and n != prev:
            lines.append(re.sub(r"^\(?[A-Za-z]{0,4}\d+[a-z]?\)?[:.)]\s*", "", n))
        prev = n
    from_notes = re.sub(r"[-–—]", " ", " ".join(lines)).split()
    from_src = re.sub(r"[-–—]", " ", " ".join(from_src)).split()
    best, how, sm = None, "", None
    for name, exp in (("the line in each segment's note", from_notes), ("the source words in the kept segments", from_src)):
        if not exp:
            continue
        m = difflib.SequenceMatcher(a=[norm(x) for x in exp], b=[norm(w["w"]) for w in got], autojunk=False)
        if best is None or m.ratio() > sm.ratio():
            best, how, sm = exp, name, m
    if best is None:
        return {"status": "NOT CHECKED", "reason": "nothing to compare with (no segment notes or source words)"}
    cuts = [float(x["out_start"]) for x in segs[1:]]
    clock = lambda x: f"{int(x // 60)}:{x % 60:04.1f}"
    fails, diffs = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        at = got[j1]["t0"] if j1 < len(got) else (got[-1]["t1"] if got else 0)
        said = " ".join(w["w"] for w in got[j1:j2])
        want = " ".join(best[i1:i2])
        near_cut = any(abs(c - at) <= 0.35 or (j2 > j1 and abs(c - got[j2 - 1]["t1"]) <= 0.35) for c in cuts)
        if op == "insert" and near_cut and j2 - j1 <= 3:
            fails.append(f'extra "{said}" at {clock(at)}, right at a cut: a word from another take or a false start? '
                         f'Start the line after it (listen first)')
        elif op == "insert":
            diffs.append(f'heard "{said}" at {clock(at)}, not in the line')
        elif op == "delete":
            diffs.append(f'"{want}" not heard near {clock(at)}: cut off, or misheard?')
        else:
            diffs.append(f'heard "{said}" for "{want}" at {clock(at)}')
    return {"status": "FAIL" if fails else "WARN" if diffs else "PASS",
            "method": f"the render's voice transcribed vs {how}", "ratio": round(sm.ratio(), 3),
            "issues": fails + diffs[:30],
            "note": "Listen to each before changing anything: speech recognition mishears names and quiet words."}


def check_pace(tl, segs):
    """Stretches with only the talking head on screen: no B-roll, picture, animation or card, and no punch-in starting
    or ending (2026-11-30 and 12-01, videos 034 and 035: Jay swipes off on long stretches of just his face; "the second
    biggest problem is the lack of engagement"). The longest allowed is the creator's "face_alone_max" (seconds) in
    ~/.thespis/editor/config.json, else 6 s (rules/TALKING-HEAD.md, B-roll and visual pace). The hook line, an
    emotional line and the call to action may stay on the face: say so when one is listed."""
    total = segs[-1]["out_end"] if segs else 0
    cover = sorted([(float(b["start"]), float(b["end"])) for b in tl.get("broll", [])]
                   + [(float(o["start"]), float(o["end"])) for o in tl.get("overlays", [])]
                   + [(float(k["start"]), float(k["end"])) for k in tl.get("cards") or []])
    marks = sorted({round(x["out_start"], 2) for x in segs if x.get("crop")} | {round(x["out_end"], 2) for x in segs if x.get("crop")})
    free, t = [], 0.0
    for a, b in cover:
        if a > t:
            free.append((t, a))
        t = max(t, b)
    if t < total:
        free.append((t, total))
    stretches = []
    for a, b in free:
        cuts = [a] + [m for m in marks if a < m < b] + [b]
        stretches += [(x, y) for x, y in zip(cuts, cuts[1:])]
    try:
        mine = json.loads(sfconfig.user_config_path().read_text()).get("face_alone_max")
    except (OSError, ValueError):
        mine = None
    limit = float(mine) if isinstance(mine, (int, float)) and mine > 0 else 6.0
    clock = lambda x: f"{int(x // 60)}:{x % 60:04.1f}"
    long = [(a, b) for a, b in stretches if b - a > limit + 0.05]
    return {"status": ("FAIL" if mine else "WARN") if long else "PASS",
            "method": f"time with only the face on screen, at most {limit:g} s"
                      f" ({'the creator' + chr(39) + 's face_alone_max' if mine else 'the default'})",
            "longest_s": round(max((b - a for a, b in stretches), default=0), 2),
            "issues": [f"{b - a:.1f} s of only the face, {clock(a)} to {clock(b)}: give it a picture, B-roll or a "
                       "punch-in on what's said (or say why it stays on the face)" for a, b in long]}


def check_variety(tl, vdir):
    """B-roll the creator's other videos already used (2026-12-01, video 035: "you use the B-roll that I have used
    countless times"; his desk clips were in 6 of his last 10 videos, though each single clip only in one or two). Lists
    a moment used before, a clip in 3 or more videos, and a place (the clip's folder) in 3 or more of the last 10."""
    vids = sorted(p for p in Path(vdir).parent.iterdir() if p.is_dir() and p.resolve() != Path(vdir).resolve()
                  and re.match(r"\d+", p.name))[-10:] if Path(vdir).parent.is_dir() else []
    used = []  # (video, clip path, place, in, out)
    for d in vids:
        snaps = sorted((d / "output").glob("v*/timeline.snapshot.json"), key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0))
        if not snaps:
            continue
        try:
            t = load_json(snaps[-1])
        except (OSError, ValueError):
            continue
        for b in t.get("broll", []):
            src = t.get("sources", {}).get(b.get("src"))
            if not src or "/videos/" in str(rel(src)):  # a video's own clip, not the library
                continue
            path = Path(rel(src)).resolve()
            used.append((d.name, path, path.parent.name, float(b.get("in", 0)), float(b.get("in", 0)) + float(b["end"]) - float(b["start"])))
    issues = []
    for b in tl.get("broll", []):
        src = tl.get("sources", {}).get(b["src"])
        if not src:
            continue
        path = Path(rel(src)).resolve()
        if "/videos/" in str(path):
            continue
        a0, a1 = float(b.get("in", 0)), float(b.get("in", 0)) + float(b["end"]) - float(b["start"])
        same = sorted({v for v, p, _, x0, x1 in used if p == path and x0 < a1 and a0 < x1})
        clip = sorted({v for v, p, *_ in used if p == path})
        place = sorted({v for v, _, pl, *_ in used if pl == path.parent.name})
        name = f"{path.parent.name}/{path.name}"
        if same:
            issues.append(f"{name} from {a0:.1f} s: the same moment was in video {', '.join(same)}")
        elif len(clip) >= 3:
            issues.append(f"{name}: in {len(clip)} of the last videos ({', '.join(clip)})")
        if len(place) >= 3:
            issues.append(f"{path.parent.name}: B-roll from this place was in {len(place)} of the last {len(vids)} videos "
                          f"({', '.join(place)}); viewers notice it coming back")
    return {"status": "WARN" if issues else "PASS", "issues": sorted(set(issues)),
            "method": f"B-roll in this version vs the last {len(vids)} videos' latest versions"}


def check_censor(tl, segs):
    """Swear words in captions are masked by hand (sh*t); this counts the masked caption words."""
    masked = sum(1 for c in tl.get("captions", {}).get("items", []) for tok in c["text"].split() if "*" in tok)
    return {"status": "NOT CHECKED", "issues": [], "masked_caption_words": masked, "listed_words_in_kept_raw_transcript": 0,
            "method": "caption text vs approved mask; raw transcript files are not modified"}


def check_audio_untouched(tl, segs, out_path, proxy=None, leveled=False):
    """Speech audio should equal the source apart from join fades and AAC: compare 10 ms envelopes per segment.
    With music/SFX mixed in, or the render brought to delivery loudness, the voice is checked on the clean proxy
    (rendered without music/SFX, before the loudness step)."""
    note = ""
    if (tl.get("audio") or {}).get("normalize_lufs") is not None:
        return {"status": "NOT CHECKED", "reason": "loudness normalisation is applied"}
    if leveled:
        if not proxy or not Path(proxy).exists():
            return {"status": "NOT CHECKED", "reason": "brought to delivery loudness and no clean proxy"}
        out_path, note = proxy, " (voice checked on the clean proxy, before the delivery loudness step)"
    elif tl.get("music") or tl.get("sfx"):
        if not proxy:
            return {"status": "NOT CHECKED", "reason": "music/SFX mixed in and no clean proxy"}
        out_path, note = proxy, " (voice checked on clean proxy; music/SFX bed excluded there)"
    diffs, worst = [], []
    for s in segs:
        a, d = s["a_in"] + 0.02, (s["a_out"] - s["a_in"]) - 0.04
        if d <= 0.05:
            continue
        src = pcm_env(rel(tl["sources"][s["src"]]), start=a, dur=d, win_ms=10)
        oen = pcm_env(out_path, start=s["out_start"] + 0.02, dur=d, win_ms=10)
        floor = pct(src, 0.1)
        seg = [abs(x - y) for x, y in zip(src, oen) if x > floor + 10]
        if seg:
            diffs += seg
            worst.append(round(pct(seg, 0.95), 2))
    if not diffs:
        return {"status": "NOT CHECKED", "reason": "no speech frames"}
    p95 = pct(diffs, 0.95)
    return {"status": "PASS" if p95 < 1.5 else "FAIL", "p95_envelope_diff_db": round(p95, 2),
            "per_segment_p95_db": worst,
            "method": "10 ms RMS envelope, source vs output inside each kept segment (beep/mute/gain change would fail)" + note}


# Dead space (2026-12-01, video 035): v1 passed the old measure (silence 25 dB under the voice; at a cut from 0.06 s,
# inside a take only from 0.25 s) and Jay found it "full of dead space… it makes it boring". He hears the quiet word
# tails, breaths and clicks and the little pauses inside a take. Silence is now 20 dB under the voice with no hiss in
# the 3.5 kHz band (an s, f, th or a t/k release there is the word, not a gap), and any silent run of 0.12 s or more
# between two words is dead space, at a cut or inside a take. Measured on 035: v1 had 11 such gaps, the v3 he approved
# none. The same measure as Thespis (the app's main/deadspace.js).
DEAD_MIN, DEAD_UNDER, DEAD_HISS, DEAD_STEP = 0.12, 20, 20, 0.01


def join_times(segs):
    """Output times of the cuts between takes: every cut except one inside a take, where only a pause was shortened
    (the piece after it is pause_ok). They only say where a gap is; every gap counts."""
    return [float(b.get("out_start", 0)) for b in segs[1:] if not b.get("pause_ok")]


def classify_gaps(gaps, joins):
    """Labels each gap: at a cut between takes, or inside one take."""
    return [{**g, "where": "join" if joins is not None and any(g["at"] - 0.04 <= j <= g["at"] + g["len"] + 0.04
                                                                for j in joins) else "take"} for g in gaps or []]


DEAD_ADVICE = ("Cut each one to the words (editor/tools/trim_joins.py does the cuts between takes and the pauses inside "
               "a take), keeping every word whole: a soft start, a final s/t/k, the end of a vowel. Then check each cut "
               "you changed by re-transcribing it, and render the next version.\n")


def find_gaps(env, words, step=DEAD_STEP, min_len=DEAD_MIN, under=DEAD_UNDER, hiss=None, hiss_over=DEAD_HISS):
    """Silent runs between words: silence is sound more than `under` dB below the voice (the voice = the 75th
    percentile of the audible windows) and, with `hiss` (the 3.5 kHz band's levels), nothing in that band more than
    `hiss_over` dB over its floor. None when it can't tell."""
    loud = sorted(x for x in env if x > -60)
    if len(env) < 10 or len(words) < 2 or len(loud) < 10:
        return None
    quiet = loud[int(len(loud) * 0.75)] - under
    hthr = None
    if hiss:
        hs = sorted(hiss)
        hthr = hs[len(hs) // 20] + hiss_over
    first, last = words[0]["t0"], words[-1]["t1"]
    bare = lambda t: re.sub(r"[^\w'’]+", "", str(t))
    out, a = [], None
    for k, db in enumerate(env + [0.0]):
        t = k * step
        silent = k < len(env) and db < quiet and (hthr is None or k >= len(hiss) or hiss[k] < hthr)
        if silent:
            a = t if a is None else a
            continue
        if a is not None and t - a >= min_len - 1e-6 and a > first and t < last:
            before = [w for w in words if w["t0"] < a]
            after = [w for w in words if w["t1"] > t]
            if before and after and before[-1] is not after[0]:
                out.append({"at": round(a, 2), "len": round(t - a, 2), "after": bare(before[-1]["w"]),
                            "before": bare(after[0]["w"])})
        a = None
    return out


def gap_lines(gaps):
    clock = lambda x: f"{int(x // 60)}:{x % 60:04.1f}"
    where = {"join": " (a cut between takes)", "take": " (a pause inside one take)"}
    return [f'{g["len"]:.2f} s at {clock(g["at"])}, between "{g["after"]}" and "{g["before"]}"{where.get(g.get("where"), "")}'
            for g in gaps]


def check_dead_space(tl, out_path, proxy, version_dir, tmp, segs=None):
    """Dead space, measured on the voice alone (the clean proxy has no music or sound effects). Writes dead-space.txt
    next to the render, in the same words Thespis uses. Also returns the words it heard, for the words check."""
    media = proxy if proxy and Path(proxy).exists() else None
    if not media:
        if tl.get("music") or tl.get("sfx"):
            return {"status": "NOT CHECKED", "reason": "music/SFX mixed in and no clean proxy"}
        media = out_path
    # editor/config.json always names a model, so what matters is whether the file is here (setup not run, or its
    # download not finished): not measured, said plainly, instead of qa stopping halfway.
    if not speech_model():
        return {"status": "NOT CHECKED", "reason": "no speech model on this computer (the editor's setup gets it)"}
    try:
        words = transcribe(media, Path(tmp) / "dead_space_words.json")["words"]
    except (OSError, SystemExit) as e:  # the speech-to-text missing or failing: its own error is printed above
        return {"status": "NOT CHECKED", "reason": f"the speech-to-text didn't run ({str(e)[:160]})"}
    env = pcm_env(media, sr=16000, win_ms=int(DEAD_STEP * 1000))
    hiss = pcm_env(media, sr=32000, win_ms=int(DEAD_STEP * 1000), highpass=3500)
    gaps = find_gaps(env, words, hiss=hiss)
    if gaps is not None:
        gaps = classify_gaps(gaps, join_times(segs) if segs else None)
    name = Path(out_path).name
    if gaps is None:
        note = "This version couldn't be measured for dead space.\n"
    elif not gaps:
        note = "No dead space found.\n"
    else:
        note = (f"Dead space found in {name}: {len(gaps)} gap{'' if len(gaps) == 1 else 's'} between words.\n"
                + "\n".join(f"- {x}" for x in gap_lines(gaps)) + "\n" + DEAD_ADVICE)
    (Path(version_dir) / "dead-space.txt").write_text(note)
    return {"status": "NOT CHECKED" if gaps is None else "FAIL" if gaps else "PASS",
            "method": f"words + loudness every {int(DEAD_STEP * 1000)} ms on the voice; silence {DEAD_UNDER} dB under the "
                      f"voice with no hiss above 3.5 kHz; any silent run from {DEAD_MIN} s between two words, at a cut or "
                      f"inside a take (the same measure as Thespis)",
            "gaps": gaps or [], "total_s": round(sum(g["len"] for g in gaps or []), 2), "issues": gap_lines(gaps or []),
            "_words": words}


def check_flashes(out_path, fps):
    """A shot of one or two frames is a flash: almost always the talking head showing between two B-roll clips or
    pictures. Compares every frame with the one before at a small size."""
    w, h = 18, 32
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(out_path), "-vf", f"scale={w}:{h},format=gray", "-f",
                          "rawvideo", "-"], stdout=subprocess.PIPE, check=True).stdout
    n = w * h
    frames = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    diff = [0.0] + [sum(abs(x - y) for x, y in zip(frames[k], frames[k - 1])) / n for k in range(1, len(frames))]
    cut = [k for k, d in enumerate(diff) if d > 20]
    fr = float(Fraction(str(fps)))
    issues = []
    for a, b in zip(cut, cut[1:]):
        if b - a <= 2:
            issues.append(f"{b - a} frame{'s' if b - a > 1 else ''} at {a / fr:.2f} s (frame {a}): a shot this short reads "
                          "as a flash; check the switch between the clips or pictures around it")
    return {"status": "FAIL" if issues else "PASS", "issues": issues,
            "method": "frame-to-frame change; a shot of 1-2 frames between two cuts"}


def cmd_qa(args):
    """Checks a render; writes qa/report.json and qa/report.md and prints a short summary. Exits 1, with a first line
    "NOT READY: …", when a must-pass check (MUST_PASS) failed or couldn't be measured; 0 when the version is ready."""
    tl = load_json(rel(args.timeline))
    od = Path(rel(args.render)).resolve().parent
    meta = load_json(od / "render_meta.json")
    # file names in render_meta are inside the version folder (older renders: full paths)
    within = lambda v: str(v if Path(v).is_absolute() else od / v) if v else None
    meta["output"], meta["clean_proxy"] = within(meta["output"]), within(meta.get("clean_proxy"))
    W, H = meta["W"], meta["H"]
    segs = meta["segments"]
    out_path = Path(meta["output"])
    words_by_src = {k: load_json(rel(v))["words"] for k, v in tl.get("captions", {}).get("words", {}).items()}
    qd = od / "qa"
    qd.mkdir(exist_ok=True)
    rep = {"render": str(out_path), "created": now()}
    info = inspect_media(out_path)
    v = info["video"]
    exp_dur = segs[-1]["out_end"]
    fmt_issues = []
    if v["display_size"] != [W, H]:
        fmt_issues.append(f"size {v['display_size']}")
    if abs(Fraction(v["avg_frame_rate"]) - Fraction(meta["fps"])) > Fraction(1, 100):
        fmt_issues.append(f"fps {v['avg_frame_rate']} != {meta['fps']}")
    if meta["color"] == "hlg" and (v["color_transfer"] != "arib-std-b67" or v["bit_depth"] < 10):
        fmt_issues.append("HLG tags/bit depth missing")
    if meta["color"] == "sdr" and (v["color_transfer"] != "bt709" or v["color_primaries"] != "bt709"
                                   or v["color_space"] != "bt709"):
        fmt_issues.append(f"SDR output not tagged BT.709 ({v['color_primaries']}/{v['color_transfer']}/{v['color_space']})")
    if abs(info["duration"] - exp_dur) > 0.1:
        fmt_issues.append(f"duration {info['duration']:.3f} vs expected {exp_dur:.3f}")
    rep["format"] = {"status": "FAIL" if fmt_issues else "PASS", "issues": fmt_issues, "video": v,
                     "audio": info.get("audio"), "duration": info["duration"]}
    dec = run([FFMPEG, "-v", "error", "-i", out_path, "-f", "null", "-"], check=False)
    rep["decode"] = {"status": "PASS" if dec.returncode == 0 and not dec.stderr.strip() else "FAIL",
                     "method": "full ffmpeg decode; does not prove playback on phone/CapCut", "errors": dec.stderr[-1000:]}
    has_text = bool(tl.get("captions", {}).get("items") or tl.get("hook"))
    log = (od / "work" / "render.log").read_text()
    ok, sel = font_report(log, meta["fonts"])
    hashes = all(f["sha256"] == f["expected_sha256"] for f in meta["fonts"].values())
    rep["fonts"] = {"status": ("PASS" if ok and hashes else "FAIL") if has_text else "NOT CHECKED",
                    "libass_selection": sel, "sha256_match": hashes,
                    "note": "Verifies files used; caption appearance still needs user visual approval."}
    rep["censor"] = check_censor(tl, segs)
    leveled = bool((meta.get("loudness") or {}).get("applied"))
    proxy_ok = bool(meta.get("clean_proxy") and Path(meta["clean_proxy"]).exists())
    voice_path = meta["clean_proxy"] if leveled and proxy_ok else out_path  # the voice as cut, before the loudness step
    rep["audio_untouched"] = check_audio_untouched(tl, segs, out_path, meta.get("clean_proxy"), leveled)
    with tempfile.TemporaryDirectory() as td:
        rep["dead_space"] = check_dead_space(tl, out_path, meta.get("clean_proxy"), od, td, segs)
    heard = rep["dead_space"].pop("_words", None)
    rep["flashes"] = check_flashes(out_path, meta["fps"])
    rep["pace"] = check_pace(tl, segs)
    vd = video_of(od.parent)  # also for a version built in work/
    rep["variety"] = check_variety(tl, vd) if vd else {"status": "NOT CHECKED", "reason": "can't tell which video this is"}
    src_floor = min(pct(pcm_env(rel(p), win_ms=5), 0.05) for k, p in tl["sources"].items()
                    if any(s["src"] == k for s in segs))
    rep["joins"] = check_joins(voice_path, segs, words_by_src, source_floor_db=src_floor)
    jf = [i for j in rep["joins"]["joins"] for i in j["issues"]]
    # a numeric pass never approves a join: word edges still need waveform and listening review
    rep["joins"]["status"] = "FAIL" if any(i.startswith("FAIL") for i in jf) else "WARN" if jf else \
        "NUMERIC PASS - review by ear required"
    rep["joins"]["note"] = ("Envelope check only; word boundaries in natural speech are approximate. Listen to "
                            "qa/joins/*.wav and inspect the waveform PNGs before approving any cut.")
    join_assets(out_path, segs, qd / "joins")
    rep["loudness"] = loudness(out_path)
    li, lt = rep["loudness"]["integrated_lufs"], rep["loudness"]["true_peak_dbtp"]
    rep["loudness"]["status"] = "PASS" if li is not None and abs(li - LOUD_TARGET) <= 1.0 and lt is not None and lt <= LOUD_TP + 0.1 else "FAIL"
    rep["loudness"]["method"] = "-14 LUFS integrated (within 1 LU), true peak at most -1 dBTP: sfe.py render brings every render there"
    rep["loudness"]["note"] = "Delivery loudness, applied by sfe.py render (editor/tools/loudness.py)."
    boxes = caption_boxes(tl, W, H, meta, od) + overlay_boxes(tl, W)
    lay = check_layout(boxes, W, H)
    # captions must never touch an image/overlay on screen at the same time (creator, 2026-11-07): >= 16 px clear gap
    gap = CFG.get("layout", {}).get("caption_overlay_gap", 16)
    for c in [b for b in lay if b["kind"] == "caption"]:
        cx, cy, cw, ch = c["box"]
        for o in [b for b in lay if b["kind"] == "overlay"]:
            if o["t"][0] >= c["t"][1] or o["t"][1] <= c["t"][0]:
                continue
            ox, oy, ow, oh = o["box"]
            if cx < ox + ow + gap and ox < cx + cw + gap and cy < oy + oh + gap and oy < cy + ch + gap:
                c["issues"].append(f"caption box y={cy}-{cy + ch} within {gap} px of / overlapping overlay {o['label'].split('/')[-2] if '/' in o['label'] else o['label']} (y={oy}-{oy + oh})")
    rep["layout"] = {"status": "FAIL" if any(b["issues"] for b in lay) else "PASS", "boxes": lay}
    with tempfile.TemporaryDirectory() as td:
        rep["faces"] = check_faces(meta.get("clean_proxy"), boxes, W, H, args.face_fps, td)
        rep["color"] = check_color(tl, segs, out_path, meta, td, W, H)
        if heard is None and args.retranscribe and speech_model():
            try:
                heard = transcribe(out_path, Path(td) / "re.json")["words"]
            except (OSError, SystemExit):  # words then say NOT CHECKED, and qa says not ready
                heard = None
        rep["words"] = check_words(tl, segs, heard, words_by_src)
    rep["color"]["comparison_stills"] = comparison_sheet(tl, segs, out_path, meta, qd / "stills", W, H)
    rep["color"]["note"] = ("Numeric drift check. Stills show encoded signal values and are not tone-mapped HDR "
                            "views; judge appearance on the phone.")
    removed = []  # source words outside every kept segment: compare with the approved paper edit
    for src, ws in words_by_src.items():
        run_ = []
        for w in ws:
            kept = any(x["src"] == src and x["a_in"] <= (w["t0"] + w["t1"]) / 2 <= x["a_out"] for x in segs)
            if not kept:
                run_.append(w)
            elif run_:
                removed.append(f"{src} {run_[0]['t0']:.2f}-{run_[-1]['t1']:.2f}: {' '.join(x['w'] for x in run_)}")
                run_ = []
        if run_:
            removed.append(f"{src} {run_[0]['t0']:.2f}-{run_[-1]['t1']:.2f}: {' '.join(x['w'] for x in run_)}")
    rep["removed_words"] = removed
    rep["not_checked"] = ["subjective cut feel and syllable integrity by ear", "caption spelling vs actual speech by ear",
                          "phone playback / CapCut import", "platform UI on each app", "factual claims and evidence"]
    nr = not_ready(rep)
    rep["ready"], rep["not_ready"] = not nr, nr
    save_json(qd / "report.json", rep)
    lines = [f"# QA report {od.name}", "", f"Render: `{out_path}`", "",
             "Ready: yes" if not nr else "Ready: NO, " + ", ".join(nr), ""]
    for key in ("dead_space", "flashes", "words", "pace", "variety", "format", "decode", "fonts", "censor",
                "audio_untouched", "joins", "loudness", "layout", "faces", "color"):
        r = rep[key]
        lines.append(f"- **{key}**: {r.get('status')} {('- ' + r['method']) if r.get('method') else ''}")
        for i in (r.get("issues") or [])[:10] if isinstance(r.get("issues"), list) else []:
            lines.append(f"  - {i}")
        if key == "joins":
            for j in r["joins"]:
                for i in j["issues"]:
                    lines.append(f"  - join {j['join']} @ {j.get('out_t', '')}s: {i}")
            lines.append(f"  - gaps (ms): {[j.get('gap_ms') for j in r['joins'] if 'gap_ms' in j]}")
        if key == "layout":
            for b in r["boxes"]:
                for i in b["issues"]:
                    lines.append(f"  - {b['kind']} {b['label']}: {i}")
    lines.append("- **removed source speech** (each must be an approved cut):")
    lines += [f"  - {r}" for r in removed] or ["  - none"]
    L = rep["loudness"]
    lines += [f"- **loudness** (measured): {L['integrated_lufs']} LUFS, LRA {L['lra_lu']}, true peak {L['true_peak_dbtp']} dBTP",
              "- **NOT CHECKED**: " + "; ".join(rep["not_checked"]), ""]
    (qd / "report.md").write_text("\n".join(lines))
    # Jay, 12 Dec: the editor answers in a TL;DR. The full report stays in qa/report.md; the chat gets only what failed
    # or needs a look, so there's nothing long to repeat back (the "NOT CHECKED" list fed "I haven't watched it").
    keys = ("dead_space", "flashes", "words", "pace", "variety", "format", "decode", "fonts", "censor",
            "audio_untouched", "joins", "loudness", "layout", "faces", "color")
    bad = [k for k in keys if str(rep[k].get("status", "")).startswith("FAIL")]
    look = [k for k in keys if str(rep[k].get("status", "")).startswith("WARN")]
    # A must-pass check that couldn't run (no speech model, music mixed in) is said plainly, never "all pass". So is a
    # face check this computer can't do, though that one alone doesn't stop the version.
    skipped = [k for k in MUST_PASS if str(rep[k].get("status", "")).startswith("NOT CHECKED")]
    short = [f"QA {od.name}: " + ("FAIL " + ", ".join(bad) if bad else "nothing failed")
             + (f" (to look at: {', '.join(look)})" if look else "")
             + (f" NOT MEASURED: {', '.join(skipped)}" if skipped else "")]
    if nr:  # CL10: the first line says it isn't ready, and qa exits 1, so nothing reads it as a pass
        short.insert(0, "NOT READY: " + ", ".join(nr))
    short += [f"  {k}: {rep[k].get('reason') or rep[k].get('status')}" for k in skipped]
    for k in bad + look:
        r = rep[k]
        issues = r.get("issues") if isinstance(r.get("issues"), list) else []
        if k == "joins":
            issues = [f"join {j['join']} @ {j.get('out_t', '')}s: {i}" for j in r["joins"] for i in j["issues"]]
        if k == "layout":
            issues = [f"{b['kind']} {b['label']}: {i}" for b in r["boxes"] for i in b["issues"]]
        short += [f"  {k}: {i}" for i in issues[:5]] or [f"  {k}: {r.get('reason') or r.get('status')}"]
    short.append(f"Full report: {qd / 'report.md'}")
    print("\n".join(short))
    if nr:
        raise SystemExit(1)


# The checks a version must pass before anyone sees it (CL10: the same in Claude's cloud as on a Mac). The face check
# counts wherever a face finder runs; one this computer can't do, or frames with no face in them, is listed instead.
MUST_PASS = ("dead_space", "flashes", "words", "faces")
PLAIN = {"dead_space": "dead space", "flashes": "flashes", "words": "words", "faces": "face check"}


def not_ready(rep):
    """What keeps a version from being shown, in plain words ("dead space failed", "words not checked"): a must-pass
    check that failed or wasn't measured. Empty when it's ready."""
    out = []
    for k in MUST_PASS:
        r = rep.get(k) or {}
        s = str(r.get("status") or "")
        if s.startswith("FAIL"):
            out.append(f"{PLAIN[k]} failed")
        elif not s or s.startswith("NOT CHECKED"):
            if k == "faces" and (s == FACE_NO_FACE or r.get("reason") in FACE_NOT_HERE):
                continue
            out.append(f"{PLAIN[k]} not checked")
    return out


def video_of(path):
    """The video's folder for a path inside it: the folder holding work/ for a staged version (videos/NNN/work/stage/
    output/v2), else the one inside videos/, else the one holding output/."""
    p = Path(path).resolve()
    for q in [p, *p.parents]:
        if q.name == "work" and any((q.parent / x).exists() for x in ("input", "edit", "brief.md")):
            return q.parent
    for q in [p, *p.parents]:
        if q.parent.name == "videos":
            return q
    for q in [p, *p.parents]:
        if (q / "output").is_dir() and q.name != "work":
            return q
    return None


def cmd_deliver(args):
    """Moves a version built and checked in a staging folder (like videos/NNN/work/stage/output/v2) into the video's
    output folder, where Thespis shows it. Refuses a version whose checks weren't run or failed on dead space or
    flashes. Its dead-space.txt moves into qa/, so Thespis writes its own."""
    src = Path(rel(args.staged)).resolve()
    if not (src / "render_meta.json").is_file() or not load_json(src / "render_meta.json").get("segments"):
        raise SystemExit(f"{src} has no render_meta.json: render it with sfe.py render first.")
    vdir = video_of(src.parent)
    if vdir is None:
        raise SystemExit("Can't tell which video this is: build the version in the video's work/ folder.")
    dest = vdir / "output" / src.name
    if dest.exists():
        raise SystemExit(f"{dest} exists already: render the staged version as the next free number (--version).")
    rep_ = src / "qa" / "report.json"
    if not args.force:
        if not rep_.is_file():
            raise SystemExit("Run sfe.py qa on it first: a version is checked before the creator sees it.")
        r = load_json(rep_)
        bad = [k for k in ("dead_space", "flashes") if (r.get(k) or {}).get("status") == "FAIL"]
        if bad:
            raise SystemExit(f"Not delivered: {' and '.join(bad).replace('_', ' ')} failed (qa/report.md). Fix and render again.")
    if (src / "dead-space.txt").exists():
        (src / "qa").mkdir(exist_ok=True)
        os.replace(src / "dead-space.txt", src / "qa" / "dead-space.mine.txt")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    print("delivered ->", dest)


# ---------- assets ----------

def record_source(video_dir, entry):
    p = rel(video_dir) / "assets" / "sources.json"
    data = load_json(p) if p.exists() else []
    data.append({**entry, "recorded": now()})
    save_json(p, data)


def cmd_shot(args):
    out = rel(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as prof:
        run([CFG["chrome"], "--headless=new", *sfconfig.chrome_flags(), f"--user-data-dir={prof}", "--hide-scrollbars",
             f"--window-size={args.width},{args.height}", f"--force-device-scale-factor={args.scale}",
             f"--screenshot={out}", args.url])
    record_source(args.video, {"file": shown(out), "url": args.url, "kind": "headless screenshot",
                               "note": args.note or "", "verified_context": False})
    print("saved", out, "- check it is the real, logged-out view and crop before use")


def cmd_image(args):
    out = rel(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = []
    if args.crop:
        x, y, w, h = args.crop.split(",")
        vf.append(f"crop={w}:{h}:{x}:{y}")
    for b in args.blur or []:  # x,y,w,h in pixels of the cropped image, before scaling
        x, y, w, h = b.split(",")
        vf.append(f"split[m][c];[c]crop={w}:{h}:{x}:{y},gblur=sigma=25[bl];[m][bl]overlay={x}:{y}")
    if args.width:
        vf.append(f"scale={args.width}:-2:flags=lanczos")
    run([FFMPEG, "-v", "error", "-y", "-i", rel(args.input), *(["-vf", ",".join(vf)] if vf else []), out])
    record_source(args.video, {"file": shown(out), "derived_from": args.input,
                               "url": args.url or "", "note": args.note or ""})
    print("saved", out)


def cmd_frames(args):
    out = rel(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for t in args.times:
        run([FFMPEG, "-v", "error", "-y", "-ss", str(t), "-i", rel(args.media), "-frames:v", "1",
             "-vf", "scale=540:-2", out / f"frame_{float(t):07.2f}.png"])
    print("frames ->", out)


def cmd_fonts(args):
    for role, f in resolve_fonts().items():
        print(f"{role}: {f['path']} sha256 {'OK' if f['sha256'] == f['expected_sha256'] else 'MISMATCH'}")


def cmd_caption_preview(args):
    return capcut_caption_preview(args)


def capcut_caption_preview(args):
    """Render caption/hook style samples using the real fonts on neutral synthetic or supplied backgrounds."""
    out = rel(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    fonts = stage_fonts(work)
    W, H = 1080, 1920
    tiles = []
    bgs = ([("frame", str(rel(args.background)))] if args.background else []) + [
        ("dark", "color=c=0x1c1f24"), ("light", "color=c=0xd9d4cc"),
        ("busy", "gradients=n=4:c0=0x3a6ea5:c1=0xe8d8b0:c2=0x7a3b2e:c3=0xf2f2f2:speed=0")]
    for size in args.sizes:
        tl = {"hook": {"lines": ["Your two-line hook", "sits here"], "end": 10},
              "captions": {"style": {"size": size},
                           "items": [{"start": 0, "end": 10, "text": "Captions read like this", "bold": ["this"]}]}}
        (work / "captions.ass").write_text(build_ass(tl, W, H, hlg=False))
        for name, src in bgs:
            o = out / f"size{size}_{name}.png"
            inp = ["-i", src] if name == "frame" else ["-f", "lavfi", "-i", f"{src}:s={W}x{H}"]
            vf = (f"{geom(W, H, 'cover')}," if name == "frame" else "") + \
                "drawbox=x=0:y=0:w=iw:h=320:color=red@0.25:t=fill,drawbox=x=0:y=1536:w=iw:h=384:color=red@0.25:t=fill," \
                "drawbox=x=950:y=960:w=130:h=576:color=red@0.25:t=fill,ass=filename=captions.ass:fontsdir=fonts"
            p = run([FFMPEG, "-hide_banner", "-y", *inp, "-frames:v", "1", "-vf", vf, str(o)], cwd=work)
            ok, sel = font_report(p.stderr, fonts)
            print(o.name, "fonts", "OK" if ok else "CHECK FAILED", sorted({str(s.get("postscript")) for s in sel}))
            tiles.append(o)
        crop = out / f"size{size}_crop100.png"
        run([FFMPEG, "-v", "error", "-y", "-i", out / f"size{size}_dark.png", "-vf", "crop=1080:400:0:1140", crop])
    print("previews ->", out, "(red bands = provisional layout exclusion zones; not an approved style)")


def main():
    ap = argparse.ArgumentParser(prog="sfe")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("inspect"); p.add_argument("media", nargs="+"); p.add_argument("--save"); p.set_defaults(f=cmd_inspect)
    p = sp.add_parser("transcribe"); p.add_argument("media"); p.add_argument("--out", required=True)
    p.add_argument("--model"); p.add_argument("--lang", default="auto"); p.add_argument("--prompt")
    p.set_defaults(f=cmd_transcribe)
    p = sp.add_parser("tighten"); p.add_argument("timeline"); p.add_argument("--force", action="store_true")
    p.add_argument("--min-pause-ms", type=float, default=100); p.add_argument("--keep-ms", type=float, default=12)
    p.set_defaults(f=cmd_tighten)
    p = sp.add_parser("captions"); p.add_argument("timeline"); p.add_argument("--force", action="store_true")
    p.set_defaults(f=cmd_captions)
    p = sp.add_parser("render"); p.add_argument("timeline"); p.add_argument("--version")
    p.add_argument("--draft", action="store_true"); p.add_argument("--no-proxy", action="store_true")
    p.set_defaults(f=cmd_render)
    p = sp.add_parser("qa"); p.add_argument("timeline"); p.add_argument("render")
    p.add_argument("--retranscribe", action="store_true"); p.add_argument("--face-fps", type=float, default=4)
    p.set_defaults(f=cmd_qa)
    p = sp.add_parser("deliver"); p.add_argument("staged"); p.add_argument("--force", action="store_true")
    p.set_defaults(f=cmd_deliver)
    p = sp.add_parser("shot"); p.add_argument("url"); p.add_argument("--out", required=True)
    p.add_argument("--video", required=True); p.add_argument("--width", type=int, default=600)
    p.add_argument("--height", type=int, default=900); p.add_argument("--scale", type=float, default=2)
    p.add_argument("--note"); p.set_defaults(f=cmd_shot)
    p = sp.add_parser("image"); p.add_argument("input"); p.add_argument("--out", required=True)
    p.add_argument("--video", required=True); p.add_argument("--crop"); p.add_argument("--width", type=int)
    p.add_argument("--blur", action="append"); p.add_argument("--url"); p.add_argument("--note")
    p.set_defaults(f=cmd_image)
    p = sp.add_parser("frames"); p.add_argument("media"); p.add_argument("--times", nargs="+", required=True)
    p.add_argument("--out", required=True); p.set_defaults(f=cmd_frames)
    p = sp.add_parser("fonts"); p.set_defaults(f=cmd_fonts)
    p = sp.add_parser("caption-preview"); p.add_argument("--out", required=True)
    p.add_argument("--sizes", nargs="+", type=int, default=[56, 64, 72]); p.add_argument("--background")
    p.add_argument("--style", choices=["capcut"], default=CFG["style"])
    p.set_defaults(f=cmd_caption_preview)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
