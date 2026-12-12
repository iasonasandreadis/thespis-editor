"""Where this editor's tools are on this Mac: editor/config.json, with this Mac's paths from
~/.thespis/editor/config.json when it exists (see editor/sfconfig.py). Every tool script imports its paths from
here instead of assuming one Mac's folders."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402

ROOT = str(sfconfig.KIT)
_CFG = sfconfig.load()

FFMPEG = _CFG.get("ffmpeg") or "ffmpeg"
FFPROBE = _CFG.get("ffprobe") or "ffprobe"
WHISPER = _CFG.get("whisper_cli") or "whisper-cli"
MODEL = str(sfconfig.kit_path(_CFG.get("whisper_model") or "editor/models/ggml-large-v3-turbo.bin"))
CHROME = _CFG.get("chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME_FLAGS = sfconfig.chrome_flags()  # --no-sandbox when run as root on Linux (Claude's cloud)


def whisper_many(wavs, extra=(), prompt=None, lang="en"):
    """Transcribe each file alone, all in one run of whisper.cpp (the model loads once), and return each file's JSON
    (whisper's -ojf, written next to it as FILE.json). A file up to 14 s is heard in a 15 s window instead of the
    default 30 s: about twice as fast, with the same words on video 035's pieces (2026-12-01, when checking takes and
    timing words took the editor about 10 minutes of a 16-minute clip)."""
    import json, subprocess, wave
    def secs(w):
        try:
            with wave.open(w) as f:
                return f.getnframes() / float(f.getframerate())
        except Exception:
            return 99.0
    out = {}
    short = [w for w in wavs if secs(w) <= 14]
    rest = [w for w in wavs if w not in set(short)]
    for group, ac in ((short, "768"), (rest, "0")):
        for i in range(0, len(group), 200):
            part = group[i:i + 200]
            cmd = [WHISPER, "-m", MODEL]
            for w in part:
                cmd += ["-f", w]
            cmd += ["-l", lang, "-ojf", "-np", "-ac", ac, *extra]
            if prompt:
                cmd += ["--prompt", prompt]
            subprocess.run(cmd, check=True, capture_output=True)
            for w in part:
                try:
                    out[w] = json.load(open(w + ".json"))
                except (OSError, ValueError):
                    out[w] = {"transcription": []}
    return [out[w] for w in wavs]


def whisper_text(js):
    """The words of one whisper -ojf result as plain text."""
    return " ".join(" ".join(s.get("text", "").split()) for s in js.get("transcription", [])).strip()
