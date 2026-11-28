#!/usr/bin/env python3
"""First run on a Mac: finds the tools the editor needs and saves their paths in ~/.thespis/editor/config.json.

    python3 editor/setup.py                   check, save what's found, say what's missing and how to get it
    python3 editor/setup.py --download-model  also download the speech model (1.6 GB); only after the creator says yes
    python3 editor/setup.py --json            the same check, as JSON, with the creator's choices and suggestions
    python3 editor/setup.py --videos PATH --finished PATH --images yes|no
                                              save the creator's answers (where their videos live, where finished
                                              videos go, whether to make pictures with their ChatGPT account)

It never installs anything itself: it prints the one command to run, and the creator (or Claude, after they say yes)
runs it. Standard-library Python only.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfconfig  # noqa: E402

HOME = Path.home()
MINE = sfconfig.user_config_path().parent
MODEL_NAME = "ggml-large-v3-turbo.bin"
MODEL_URL = os.environ.get("THESPIS_MODEL_URL", "https://huggingface.co/ggerganov/whisper.cpp/resolve/main") + "/" + MODEL_NAME
MODEL_SIZE = "1.6 GB"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# The Thespis app brings these tools itself: with the app installed, nothing needs Homebrew.
APP_TOOLS = [Path(a) / "Contents" / "Resources" / "tools" / "bin" for a in ("/Applications/Thespis.app", HOME / "Applications" / "Thespis.app")]


def can_draw(ff):
    """Captions need libass ("ass") and HDR footage needs zscale: Homebrew's plain ffmpeg has neither."""
    try:
        out = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    names = {line.split()[1] for line in out.splitlines() if len(line.split()) > 2}
    return "ass" in names and "zscale" in names


def find_ffmpeg():
    seen = []
    for ff in (*[str(d / "ffmpeg") for d in APP_TOOLS], "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg", "/usr/local/opt/ffmpeg-full/bin/ffmpeg",
               shutil.which("ffmpeg")):
        if ff and ff not in seen and os.path.exists(ff):
            seen.append(ff)
            if can_draw(ff):
                probe = os.path.join(os.path.dirname(ff), "ffprobe")
                return ff, probe if os.path.exists(probe) else (shutil.which("ffprobe") or "ffprobe")
    return None, None


def find_whisper():
    for w in (*[str(d / "whisper-cli") for d in APP_TOOLS], shutil.which("whisper-cli"), "/opt/homebrew/bin/whisper-cli",
              "/usr/local/bin/whisper-cli"):
        if w and os.path.exists(w):
            return w
    return None


def model_places():
    return [MINE / "models", HOME / "Library" / "Application Support" / "Creator Studio" / "models", sfconfig.KIT / "editor" / "models"]


def find_model():
    for d in model_places():
        p = d / MODEL_NAME
        if p.exists() and p.stat().st_size > 1_000_000_000:
            return str(p)
    return None


def brew():
    for b in (shutil.which("brew"), "/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
        if b and os.path.exists(b):
            return b
    return None


def download_model():
    dest = MINE / "models" / MODEL_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    print(f"Downloading the speech model ({MODEL_SIZE}) to {dest} …", flush=True)
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=60) as r, open(part, "wb") as f:
            total = int(r.headers.get("content-length") or 0)
            got, shown = 0, -1
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                pct = int(got * 100 / total) if total else -1
                if pct >= 0 and pct // 10 != shown:
                    shown = pct // 10
                    print(f"  {pct}%", flush=True)
        if total and got != total:
            raise OSError("the download stopped before the end")
    except Exception as e:  # noqa: BLE001 - said plainly, and no half file is left
        part.unlink(missing_ok=True)
        raise SystemExit(f"Couldn't download the speech model: {e}. Try again.")
    part.rename(dest)
    print("Speech model downloaded.")


def check():
    ff, probe = find_ffmpeg()
    found = {"ffmpeg": ff, "ffprobe": probe, "whisper_cli": find_whisper(), "whisper_model": find_model(),
             "chrome": CHROME if os.path.exists(CHROME) else None}
    missing, need_brew = [], []
    if platform.system() != "Darwin":
        missing.append("This editor runs on a Mac only.")
    if not ff:
        need_brew.append("ffmpeg-full")
    if not found["whisper_cli"]:
        need_brew.append("whisper-cpp")
    steps = []
    if need_brew:
        if brew():
            steps.append(f"brew install {' '.join(need_brew)}")
        else:
            steps.append("Install Homebrew first (brew.sh: the creator runs its install command in Terminal, it asks for the Mac's password), then: "
                         f"brew install {' '.join(need_brew)}")
        missing += [{"ffmpeg-full": "FFmpeg with captions and HDR (Homebrew's ffmpeg-full)", "whisper-cpp": "whisper.cpp, the speech-to-text"}[n] for n in need_brew]
    if not found["whisper_model"]:
        missing.append(f"The speech model ({MODEL_SIZE})")
        steps.append(f"python3 {Path(__file__).resolve()} --download-model")
    notes = []
    if platform.machine() != "arm64":
        notes.append("This Mac isn't Apple silicon: the face and text helpers in editor/bin won't run, so check faces and text by eye.")
    if not found["chrome"]:
        notes.append("Google Chrome isn't installed: web screenshots and animations need it (everything else works).")
    return found, missing, steps, notes


def save(found):
    MINE.mkdir(parents=True, exist_ok=True)
    p = sfconfig.user_config_path()
    try:
        cur = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        cur = {}
    cur.update({k: v for k, v in found.items() if v})
    p.write_text(json.dumps(cur, indent=2) + "\n")
    return p


ICLOUD = HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs"


def choices():
    """The creator's answers so far, and what to suggest for the ones not given yet."""
    p = sfconfig.user_config_path()
    try:
        cur = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        cur = {}
    picked = {k: cur.get(k) for k in ("videos_dir", "finished_dir", "image_gen") if k in cur}
    suggest = {"videos_dir": str(HOME / "Movies" / "Thespis")}
    if ICLOUD.exists():
        suggest["videos_dir_icloud"] = str(ICLOUD / "Thespis")
    return picked, suggest, [k for k in ("videos_dir", "finished_dir", "image_gen") if k not in picked]


def save_choices(a):
    p = sfconfig.user_config_path()
    MINE.mkdir(parents=True, exist_ok=True)
    try:
        cur = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        cur = {}
    if a.videos:
        cur["videos_dir"] = str(Path(a.videos).expanduser())
        Path(cur["videos_dir"]).mkdir(parents=True, exist_ok=True)
    if a.finished:
        cur["finished_dir"] = str(Path(a.finished).expanduser())
        Path(cur["finished_dir"]).mkdir(parents=True, exist_ok=True)
    if a.images:
        cur["image_gen"] = a.images == "yes"
    p.write_text(json.dumps(cur, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--download-model", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--videos", help="where the creator keeps their videos (a folder per video goes in it)")
    ap.add_argument("--finished", help="where finished videos are copied")
    ap.add_argument("--images", choices=["yes", "no"], help="make pictures with the creator's ChatGPT (Codex app)")
    a = ap.parse_args()
    if a.videos or a.finished or a.images:
        save_choices(a)
    if a.download_model and not find_model():
        download_model()
    found, missing, steps, notes = check()
    where = save(found)
    if a.json:
        picked, suggest, ask = choices()
        print(json.dumps({"ready": not missing, "found": found, "missing": missing, "steps": steps, "notes": notes, "config": str(where),
                          "choices": picked, "ask": ask, "suggest": suggest, "codex": bool(shutil.which("codex"))}, indent=2))
        return
    if missing:
        print("Not ready yet. Missing:")
        for m in missing:
            print(f"  - {m}")
        print("To fix it (ask the creator first):")
        for s in steps:
            print(f"  {s}")
    else:
        print("Ready to edit.")
    for n in notes:
        print(f"Note: {n}")
    print(f"Tool paths saved in {where}")
    picked, suggest, ask = choices()
    if ask:
        print("Still to ask the creator: " + ", ".join({"videos_dir": "where to keep their videos", "finished_dir": "where finished videos go",
                                                        "image_gen": "whether to make pictures with their ChatGPT account"}[k] for k in ask))


if __name__ == "__main__":
    main()
