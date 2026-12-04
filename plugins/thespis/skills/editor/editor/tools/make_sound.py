#!/usr/bin/env python3
"""A sound effect the library in assets/sfx doesn't have, made from a request in words with Earshot (Jay, 3 Dec: "can we
set up Earshot … add that to my editor"). Earshot is MIT (github.com/Leonxlnx/earshot): what it makes is free for any
use, commercial too, without credit, and it works on this Mac with no account and nothing sent anywhere.

  python3 editor/tools/make_sound.py setup                    once, only after the creator says yes: installs Earshot
                                                              (a one-time download of about 350 MB, under a minute)
  python3 editor/tools/make_sound.py find "paper rustle"      the sounds Earshot has for these words, best first
  python3 editor/tools/make_sound.py "a soft paper rustle" ~/.thespis/editor/sfx/paper-rustle.flac
        [--sound paper/page]   one of find's sounds instead of Earshot's own pick
        [--dur 0.8]            seconds, for a sound that can be longer or shorter
        [--seed 2]             another take of the same sound

What it writes is like the library's sounds: mono, 48 kHz, silence trimmed, at the level of assets/sfx/pop.wav (a
400 ms loudness peak of -24 LUFS, peaks at most -3 dBFS), so the timeline's default gain_db of -24 fits it. It prints
the file's full path (use that path in the timeline), what the sound is, and the other sounds that fit almost as well.
Standard library only, like the rest of the editor: Earshot lives in its own folder, ~/.thespis/editor/earshot.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kitpaths import FFMPEG  # noqa: E402
import sfconfig  # noqa: E402  (kitpaths put editor/ on the path)

# The version checked on 3 Dec 2026 (MIT; makes sounds with no model download and no network use). Pinned, so every
# Mac makes the same sounds; a newer one is a change to this line.
EARSHOT = "7a7f7c5c70d4a763a1eca4b3666af7c77e313f97"
SOURCE = os.environ.get("THESPIS_EARSHOT_SOURCE") or f"https://github.com/Leonxlnx/earshot/archive/{EARSHOT}.tar.gz"
HOME = sfconfig.user_config_path().parent
VENV = HOME / "earshot"
CLI = VENV / "bin" / "earshot"
MARK = VENV / "thespis.json"
SR = 48000
TARGET, CAP = -24.0, -3.0        # pop.wav's level: momentary-max loudness, sample peak


def ready():
    """Earshot installed here, the pinned version, and it starts."""
    try:
        if json.loads(MARK.read_text()).get("earshot") != EARSHOT:
            return False
        return subprocess.run([str(CLI), "--version"], capture_output=True, timeout=60).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def not_ready():
    sys.exit("Earshot isn't set up on this Mac yet. Ask the creator once whether to set it up (a one-time download of "
             "about 350 MB), then run: python3 editor/tools/make_sound.py setup")


def base_python():
    """A Python 3.10 or newer to install Earshot with: Thespis's own first."""
    cands = [HOME / "bin" / "python3", "/Applications/Thespis.app/Contents/Resources/tools/python/bin/python3"]
    cands += [shutil.which(f"python3.{m}") for m in range(16, 9, -1)]
    cands += ["/opt/homebrew/bin/python3", shutil.which("python3"), sys.executable]
    for c in cands:
        if c and os.access(str(c), os.X_OK):
            try:
                r = subprocess.run([str(c), "-c", "import sys, venv; print(sys.version_info >= (3, 10))"],
                                   capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                continue
            if r.stdout.strip() == "True":
                return str(c)
    return None


def setup():
    if ready():
        print(f"Earshot is ready ({VENV}).")
        return
    py = base_python()
    if not py:
        sys.exit("Earshot needs Python 3.10 or newer and this Mac has none. Install it with `brew install python@3.12`, "
                 "then run setup again.")
    shutil.rmtree(VENV, ignore_errors=True)
    subprocess.run([py, "-m", "venv", str(VENV)], check=True)
    r = subprocess.run([str(VENV / "bin" / "python3"), "-m", "pip", "install", "--disable-pip-version-check", "-q",
                        f"earshot @ {SOURCE}"], capture_output=True, text=True)
    if r.returncode:
        shutil.rmtree(VENV, ignore_errors=True)
        sys.exit("Installing Earshot failed:\n" + (r.stderr or r.stdout)[-1500:])
    MARK.write_text(json.dumps({"earshot": EARSHOT, "python": py}) + "\n")
    if not ready():
        sys.exit(f"Earshot installed but doesn't start; run setup again ({VENV}).")
    mb = sum(f.stat().st_size for f in VENV.rglob("*") if f.is_file() and not f.is_symlink()) / 1e6
    print(f"Earshot is ready ({mb:.0f} MB in {VENV}).")


def earshot(*args):
    r = subprocess.run([str(CLI), *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit("Earshot couldn't do that:\n" + (r.stderr or r.stdout).strip()[-1500:])
    return r.stdout


def as_json(text):
    """Earshot's --json result (anything printed before it is skipped)."""
    return json.loads(text[text.index("{"):])


def find(words):
    lines = as_json(earshot("sounds", "--search", words, "--json")).get("summary", "").splitlines()
    print("\n".join(lines[:11]) if len(lines) > 1 else f"Earshot has nothing for '{words}'.")


def describe(sound_id):
    """The catalogue's one line on a sound."""
    try:
        for ln in as_json(earshot("sounds", "--search", sound_id.replace("/", " "), "--json"))["summary"].splitlines()[1:]:
            parts = ln.split(None, 3)
            if parts and parts[0] == sound_id and len(parts) == 4:
                return parts[3]
    except (ValueError, KeyError, SystemExit):
        pass
    return ""


# ---------- level (the same measure the library was levelled with on 2 Dec) ----------

def biquad(x, b, a):
    y = array("d", bytes(8 * len(x)))
    x1 = x2 = y1 = y2 = 0.0
    b0, b1, b2 = b
    _, a1, a2 = a
    for i, v in enumerate(x):
        o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, o
        y[i] = o
    return y


def loudness(x):
    """Sample peak (dBFS) and momentary-max loudness (LUFS: ITU-R BS.1770 K-weighting at 48 kHz, 400 ms windows every
    10 ms), with 200 ms of silence before and 500 ms after, as pop.wav was measured."""
    peak = 20 * math.log10(max((abs(v) for v in x), default=0) + 1e-12)
    padded = array("d", bytes(8 * (SR // 5))) + array("d", x) + array("d", bytes(8 * (SR // 2)))
    k = biquad(padded, (1.53512485958697, -2.69169618940638, 1.19839281085285), (1, -1.69065929318241, 0.73248077421585))
    k = biquad(k, (1.0, -2.0, 1.0), (1, -1.99004745483398, 0.99007225036621))
    acc = array("d", [0.0])
    for v in k:
        acc.append(acc[-1] + v * v)
    w, hop = int(0.4 * SR), int(0.01 * SR)
    best = max(((acc[i + w] - acc[i]) / w for i in range(0, len(k) - w, hop)), default=0.0)
    return peak, -0.691 + 10 * math.log10(best + 1e-12)


def level(x):
    """Silence trimmed (below -60 dBFS, 5 ms kept before the start and 20 ms after the end), a 10 ms fade-out, then the
    gain that puts it at pop.wav's level without a peak above -3 dBFS."""
    thr = 10 ** (-60 / 20)
    loud = [i for i, v in enumerate(x) if abs(v) > thr]
    if not loud:
        sys.exit("Earshot made a silent file; try other words or --sound.")
    x = x[max(0, loud[0] - int(0.005 * SR)):min(len(x), loud[-1] + int(0.02 * SR))]
    fade = min(int(0.01 * SR), len(x) // 4)
    for j in range(fade):
        x[len(x) - fade + j] *= 1 - (j + 1) / fade
    peak, mmax = loudness(x)
    g = 10 ** (min(TARGET - mmax, CAP - peak) / 20)
    return array("f", (v * g for v in x))


def read(path):
    r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le",
                        "-"], capture_output=True, check=True)
    x = array("f")
    x.frombytes(r.stdout)
    return x


def write(x, out):
    codec = ["-c:a", "flac", "-sample_fmt", "s16"] if out.suffix.lower() == ".flac" else ["-c:a", "pcm_s16le"]
    subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    *codec, str(out)], input=x.tobytes(), check=True)


def make(words, out, sound=None, dur=None, seed=1):
    out = Path(out).expanduser().resolve()
    if out.suffix.lower() not in (".flac", ".wav"):
        sys.exit("Name the sound .flac (or .wav).")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "raw.wav"
        args = ["make", words, "-o", str(raw), "--mono", "--seed", str(seed), "--json"]
        if sound:
            args += ["--sound", sound]
        if dur:
            args += ["--dur", str(dur)]
        info = as_json(earshot(*args))
        if not raw.is_file():
            sys.exit("Earshot made no file for that; try other words or --sound.")
        x = level(read(raw))
    write(x, out)
    peak, mmax = loudness(read(out))
    what = info.get("sound") or sound or ""
    say = f"{out}: {what}"
    d = describe(what) if what else ""
    if d:
        say += f", {d}"
    say += f" ({len(x) / SR:.2f} s, level {mmax:.1f} LUFS, peak {peak:.1f} dBFS)."
    if info.get("also"):
        say += f" Close too: {', '.join(info['also'])} (pick one with --sound)."
    print(say)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "setup":
        return setup()
    if len(sys.argv) > 2 and sys.argv[1] == "find":
        if not ready():
            not_ready()
        return find(" ".join(sys.argv[2:]))
    ap = argparse.ArgumentParser(description="Make a sound effect from words with Earshot, at the library's level.")
    ap.add_argument("words", help='what the sound is, e.g. "a soft paper rustle"')
    ap.add_argument("out", help="where to write it (.flac or .wav), e.g. ~/.thespis/editor/sfx/paper-rustle.flac")
    ap.add_argument("--sound", help="a sound id from `find` instead of Earshot's own pick")
    ap.add_argument("--dur", type=float, help="seconds, for a sound that can be longer or shorter")
    ap.add_argument("--seed", type=int, default=1, help="another take of the same sound")
    a = ap.parse_args()
    if not ready():
        not_ready()
    make(a.words, a.out, a.sound, a.dur, a.seed)


if __name__ == "__main__":
    main()
