"""whisper-cli off a Mac: the same command and the same JSON, from whisper.cpp's Python package (pywhispercpp).

In Claude's cloud there's no Homebrew and no prebuilt whisper-cli, but PyPI is reachable and pywhispercpp ships
whisper.cpp ready to run on Linux. `setup.py --cloud` installs it and puts a small `whisper-cli` next to it that runs
this file, so sfe.py and the tools call it exactly as they call whisper-cli on a Mac:
    whisper-cli -m MODEL -f a.wav [-f b.wav …] -l en -ojf -np [-ml 1 -sow] [-ac 768] [-sns] [-nfa -dtw large.v3.turbo]
                [-of OUT] [--prompt TEXT]
Each input gets OUT.json (or a.wav.json), written like whisper-cli's -ojf: segments with their offsets in ms and every
token with its text, offsets, id, p and t_dtw. Settings follow whisper-cli's defaults (beam search of 5, best of 5,
fallback by 0.2, 4 threads at most), so the words and their times match what the editor gets on a Mac. In Claude's
cloud (CLAUDE_CODE_REMOTE=true) the computer is the editor's alone, so it uses every core.
`whisper-cli --check` says whether whisper.cpp loads here; `whisper-cli --check -m MODEL` also loads the model and hears
one second of silence with it (setup.py --cloud runs both).

A model whisper.cpp can't load: pywhispercpp 1.5.1 still hands back a context (an empty one), and the first use of it
crashes Python. So a model is checked first: whisper.cpp's file mark at its start, then loaded once in a separate
process (noted next to it as MODEL.loads, so it's done once per model); one that fails says "failed to initialize
whisper context" like whisper-cli instead of crashing."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

GGML = b"lmgg"  # whisper.cpp's model files start with 0x67676d6c, little-endian

AHEADS = {"tiny.en": "TINY_EN", "tiny": "TINY", "base.en": "BASE_EN", "base": "BASE", "small.en": "SMALL_EN",
          "small": "SMALL", "medium.en": "MEDIUM_EN", "medium": "MEDIUM", "large.v1": "LARGE_V1", "large.v2": "LARGE_V2",
          "large.v3": "LARGE_V3", "large.v3.turbo": "LARGE_V3_TURBO"}
# flag: (setting, takes a value, how to read it)
FLAGS = {
    "-m": ("model", True, str), "--model": ("model", True, str),
    "-f": ("files", True, str), "--file": ("files", True, str),
    "-of": ("out", True, str), "--output-file": ("out", True, str),
    "-l": ("language", True, str), "--language": ("language", True, str),
    "-t": ("threads", True, int), "--threads": ("threads", True, int),
    "-ac": ("audio_ctx", True, int), "--audio-ctx": ("audio_ctx", True, int),
    "-ml": ("max_len", True, int), "--max-len": ("max_len", True, int),
    "-bs": ("beam_size", True, int), "--beam-size": ("beam_size", True, int),
    "-bo": ("best_of", True, int), "--best-of": ("best_of", True, int),
    "-mc": ("max_context", True, int), "--max-context": ("max_context", True, int),
    "-wt": ("word_thold", True, float), "--word-thold": ("word_thold", True, float),
    "-tp": ("temperature", True, float), "--temperature": ("temperature", True, float),
    "-tpi": ("temperature_inc", True, float), "--temperature-inc": ("temperature_inc", True, float),
    "-ot": ("offset_ms", True, int), "--offset-t": ("offset_ms", True, int),
    "-d": ("duration_ms", True, int), "--duration": ("duration_ms", True, int),
    "-dtw": ("dtw", True, str), "--dtw": ("dtw", True, str),
    "--prompt": ("prompt", True, str),
    "-ojf": ("json_full", False, None), "--output-json-full": ("json_full", False, None),
    "-oj": ("json", False, None), "--output-json": ("json", False, None),
    "-otxt": ("txt", False, None), "--output-txt": ("txt", False, None),
    "-sow": ("split_on_word", False, None), "--split-on-word": ("split_on_word", False, None),
    "-sns": ("suppress_nst", False, None), "--suppress-nst": ("suppress_nst", False, None),
    "-nf": ("no_fallback", False, None), "--no-fallback": ("no_fallback", False, None),
    "-nfa": ("no_flash_attn", False, None), "--no-flash-attn": ("no_flash_attn", False, None),
    "-fa": ("flash_attn", False, None), "--flash-attn": ("flash_attn", False, None),
    "-np": ("no_prints", False, None), "--no-prints": ("no_prints", False, None),
    "-pp": ("print_progress", False, None), "--print-progress": ("print_progress", False, None),
    "-nt": ("no_timestamps", False, None), "--no-timestamps": ("no_timestamps", False, None),
    "-tr": ("translate", False, None), "--translate": ("translate", False, None),
    "--check": ("check", False, None),
    "--probe": ("probe", False, None),
}


def default_threads():
    """whisper-cli's: 4 at most. In Claude's cloud, every core: the speech-to-text was the slowest step there."""
    cores = os.cpu_count() or 4
    return cores if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else min(4, cores)


def parse(argv):
    o = {"files": [], "out": [], "model": "models/ggml-base.en.bin", "language": "en", "threads": default_threads(),
         "audio_ctx": 0, "max_len": 0, "beam_size": 5, "best_of": 5, "max_context": -1, "word_thold": 0.01,
         "temperature": 0.0, "temperature_inc": 0.2, "offset_ms": 0, "duration_ms": 0, "dtw": "", "prompt": ""}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in FLAGS:
            key, takes, kind = FLAGS[a]
            if takes:
                if i + 1 >= len(argv):
                    raise SystemExit(f"error: {a} needs a value")
                v = kind(argv[i + 1])
                if key in ("files", "out"):
                    o[key].append(v)
                else:
                    o[key] = v
                i += 2
                continue
            o[key] = True
        elif not a.startswith("-"):
            o["files"].append(a)
        else:
            raise SystemExit(f"error: unknown argument: {a}")
        i += 1
    return o


def timestamp(t):
    """whisper-cli's "00:00:01,230" for a time in hundredths of a second."""
    ms = int(t) * 10
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def times(t0, t1):
    return {"timestamps": {"from": timestamp(t0), "to": timestamp(t1)}, "offsets": {"from": int(t0) * 10, "to": int(t1) * 10}}


def text_of(raw):
    return raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


def samples(path, ffmpeg):
    """16 kHz mono float samples, as whisper.cpp wants them: a 16-bit WAV is read as it is, anything else through FFmpeg."""
    tmp = None
    try:
        try:
            w = wave.open(path, "rb")
            ok = w.getframerate() == 16000 and w.getsampwidth() == 2 and w.getnchannels() in (1, 2)
        except (wave.Error, EOFError):
            w, ok = None, False
        if not ok:
            if w:
                w.close()
            tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
            r = subprocess.run([ffmpeg, "-v", "error", "-y", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise OSError(f"can't read {path}")
            w = wave.open(tmp, "rb")
        channels, raw = w.getnchannels(), w.readframes(w.getnframes())
        w.close()
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    try:
        import numpy as np
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        if channels == 2:
            x = x.reshape(-1, 2).mean(axis=1)
        return x / 32768.0
    except ImportError:  # only whisper.cpp's own package needs numpy: without it (a test), plain floats
        import array
        x = array.array("h", raw)
        if sys.byteorder != "little":
            x.byteswap()
        if channels == 2:
            return [(x[k] + x[k + 1]) / 65536.0 for k in range(0, len(x) - 1, 2)]
        return [v / 32768.0 for v in x]


def params(pw, o):
    """whisper_full's settings as whisper-cli sets them for these flags."""
    beam = o["beam_size"] > 1
    p = pw.whisper_full_default_params(pw.whisper_sampling_strategy.WHISPER_SAMPLING_BEAM_SEARCH if beam
                                       else pw.whisper_sampling_strategy.WHISPER_SAMPLING_GREEDY)
    settings = {
        "print_realtime": False, "print_progress": bool(o.get("print_progress")), "print_timestamps": not o.get("no_timestamps"),
        "print_special": False, "translate": bool(o.get("translate")), "language": "" if o["language"] == "auto" else o["language"],
        "detect_language": False, "n_threads": o["threads"], "offset_ms": o["offset_ms"], "duration_ms": o["duration_ms"],
        "token_timestamps": bool(o.get("json_full") or o["max_len"] > 0), "thold_pt": o["word_thold"],
        "max_len": o["max_len"], "split_on_word": bool(o.get("split_on_word")), "audio_ctx": o["audio_ctx"],
        "initial_prompt": o["prompt"], "temperature": o["temperature"],
        "temperature_inc": 0.0 if o.get("no_fallback") else o["temperature_inc"],
        "suppress_nst": bool(o.get("suppress_nst")), "no_timestamps": bool(o.get("no_timestamps")),
        "greedy": {"best_of": o["best_of"]}, "beam_search": {"beam_size": o["beam_size"], "patience": -1.0},
    }
    if o["max_context"] >= 0:
        settings["n_max_text_ctx"] = o["max_context"]
    for k, v in settings.items():
        setattr(p, k, v)
    return p


def context(pw, o):
    c = pw.whisper_context_default_params()
    if o["dtw"]:
        name = AHEADS.get(o["dtw"])
        if not name:
            raise SystemExit(f"error: unknown DTW preset '{o['dtw']}'")
        c.dtw_token_timestamps = True
        c.dtw_aheads_preset = getattr(pw.whisper_alignment_heads_preset, f"WHISPER_AHEADS_{name}")
    # DTW token times need flash attention off (as on the Mac, where sfe.py passes -nfa with -dtw).
    c.flash_attn = bool(o.get("flash_attn")) and not o.get("no_flash_attn") and not o["dtw"]
    c.use_gpu = False
    return c


def result(pw, ctx, o, model):
    segs = []
    for i in range(pw.whisper_full_n_segments(ctx)):
        t0, t1 = pw.whisper_full_get_segment_t0(ctx, i), pw.whisper_full_get_segment_t1(ctx, i)
        seg = {**times(t0, t1), "text": text_of(pw.whisper_full_get_segment_text(ctx, i))}
        if o.get("json_full"):
            toks = []
            for j in range(pw.whisper_full_n_tokens(ctx, i)):
                d = pw.whisper_full_get_token_data(ctx, i, j)
                tok = {"text": text_of(pw.whisper_token_to_bytes(ctx, d.id))}
                if d.t0 > -1 and d.t1 > -1:
                    tok.update(times(d.t0, d.t1))
                tok.update({"id": int(d.id), "p": round(float(d.p), 6), "t_dtw": int(d.t_dtw)})
                toks.append(tok)
            seg["tokens"] = toks
        segs.append(seg)
    lang = pw.whisper_lang_str(pw.whisper_full_lang_id(ctx)) if hasattr(pw, "whisper_full_lang_id") else o["language"]
    return {"systeminfo": "pywhispercpp", "model": {"file": model},
            "params": {"model": model, "language": o["language"], "translate": bool(o.get("translate"))},
            "result": {"language": lang}, "transcription": segs}


def stamp(model):
    st = os.stat(model)
    return {"size": st.st_size, "mtime": int(st.st_mtime)}


def probe(pw, model):
    """In its own process: load the model and ask it something. A model that doesn't load crashes this process only."""
    ctx = pw.whisper_init_from_file_with_params(model, pw.whisper_context_default_params())
    if ctx is None:
        return 3
    ask = getattr(pw, "whisper_model_n_vocab", None) or getattr(pw, "whisper_n_vocab", None)
    if ask is not None:
        ok = ask(ctx) > 0
    else:
        silence = [0.0] * 16000
        ok = pw.whisper_full(ctx, pw.whisper_full_default_params(pw.whisper_sampling_strategy.WHISPER_SAMPLING_GREEDY), silence, len(silence)) == 0
    return 0 if ok else 3


def unloadable(model):
    """Why whisper.cpp can't use this model (None when it can): the file mark, then one load in a separate process."""
    try:
        with open(model, "rb") as f:
            if f.read(4) != GGML:
                return "it isn't a whisper.cpp model"
    except OSError as e:
        return str(e)
    mark = model + ".loads"
    try:
        with open(mark) as f:
            if json.load(f) == stamp(model):
                return None
    except (OSError, ValueError):
        pass
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "--probe", "-m", model], env=env,
                           capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as e:
        return f"it didn't load: {e}"
    if r.returncode != 0:
        return "it didn't load"
    try:
        with open(mark, "w") as f:
            json.dump(stamp(model), f)
    except OSError:
        pass
    return None


def main(argv):
    o = parse(argv)
    try:
        import _pywhispercpp as pw
    except ImportError as e:
        print(f"error: whisper.cpp isn't installed here ({e}): run the editor's setup.py --cloud", file=sys.stderr)
        return 3
    if o.get("probe"):
        return probe(pw, o["model"])
    if o.get("check") and not any(a in argv for a in ("-m", "--model")):
        print("ok")
        return 0
    if not o["files"] and not o.get("check"):
        print("error: no input files specified", file=sys.stderr)
        return 2
    if not os.path.isfile(o["model"]):
        print(f"error: failed to initialize whisper context (no model at {o['model']})", file=sys.stderr)
        return 3
    why = unloadable(o["model"])
    if why:
        print(f"error: failed to initialize whisper context ({why})", file=sys.stderr)
        return 3
    ctx = pw.whisper_init_from_file_with_params(o["model"], context(pw, o))
    if ctx is None:
        print("error: failed to initialize whisper context", file=sys.stderr)
        return 3
    if o.get("check"):  # the model, used once: one second of silence
        silence = [0.0] * 16000
        if pw.whisper_full(ctx, params(pw, o), silence, len(silence)) != 0:
            print("error: failed to process audio", file=sys.stderr)
            return 10
        print("ok")
        return 0
    ffmpeg = os.environ.get("THESPIS_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
    p = params(pw, o)
    failed = 0
    for k, f in enumerate(o["files"]):
        try:
            audio = samples(f, ffmpeg)
        except (OSError, wave.Error, EOFError) as e:
            print(f"error: failed to read audio file '{f}' ({e})", file=sys.stderr)
            failed += 1
            continue
        if pw.whisper_full(ctx, p, audio, len(audio)) != 0:
            print(f"error: failed to process audio '{f}'", file=sys.stderr)
            return 10
        base = o["out"][k] if k < len(o["out"]) and o["out"][k] else f
        js = result(pw, ctx, o, o["model"])
        if o.get("json_full") or o.get("json"):
            with open(base + ".json", "w", encoding="utf-8") as out:
                json.dump(js, out, ensure_ascii=False, indent=2)
        if o.get("txt"):
            with open(base + ".txt", "w", encoding="utf-8") as out:
                out.write("".join(s["text"].strip() + "\n" for s in js["transcription"]))
        if not o.get("no_prints"):
            for s in js["transcription"]:
                print(f"[{s['timestamps']['from'].replace(',', '.')} --> {s['timestamps']['to'].replace(',', '.')}]  {s['text']}")
    if hasattr(pw, "whisper_free"):
        pw.whisper_free(ctx)
    return 0 if failed < len(o["files"]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
