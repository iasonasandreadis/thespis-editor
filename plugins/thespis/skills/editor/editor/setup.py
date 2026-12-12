#!/usr/bin/env python3
"""First run on a Mac: finds the tools the editor needs and saves their paths in ~/.thespis/editor/config.json.

    python3 editor/setup.py                   check, save what's found, say what's missing and how to get it
    python3 editor/setup.py --download-model  also download the speech model (1.6 GB); only after the creator says yes
    python3 editor/setup.py --json            the same check, as JSON, with the creator's choices and suggestions
    python3 editor/setup.py --videos PATH --finished PATH --images yes|no
                                              save the creator's answers (where their videos live, where finished
                                              videos go, whether to make pictures with their ChatGPT account)
    python3 editor/setup.py --cloud [--code CODE]
                                              Linux, and Claude's cloud (thespis.py start runs it there by itself):
                                              installs FFmpeg (apt), whisper.cpp (PyPI) and the speech model (from
                                              Thespis with the edit's code, checked against its sha256), asking nothing

On a Mac it never installs anything itself: it prints the one command to run, and the creator (or Claude, after they
say yes) runs it. Standard-library Python only.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfconfig  # noqa: E402

HOME = Path.home()
MINE = sfconfig.user_config_path().parent
MODEL_NAME = "ggml-large-v3-turbo.bin"
MODEL_URL = os.environ.get("THESPIS_MODEL_URL", "https://huggingface.co/ggerganov/whisper.cpp/resolve/main") + "/" + MODEL_NAME
# The model's checksum as Hugging Face lists it: a download that isn't exactly that file is thrown away, never used.
# THESPIS_MODEL_SHA256 only goes with THESPIS_MODEL_URL (a test's stand-in); the real address always checks this one.
MODEL_SHA256 = (os.environ.get("THESPIS_MODEL_URL") and os.environ.get("THESPIS_MODEL_SHA256")) or "1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69"
MODEL_SIZE = "1.6 GB"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# The Thespis app brings these tools itself: with the app installed, nothing needs Homebrew.
APP_TOOLS = [Path(a) / "Contents" / "Resources" / "tools" / "bin" for a in ("/Applications/Thespis.app", HOME / "Applications" / "Thespis.app")]
ON_MAC = sfconfig.on_mac()
CLOUD = sfconfig.cloud()
SERVER = os.environ.get("THESPIS_SERVER", "https://mcp.getthespis.com").rstrip("/")
# Off a Mac, whisper-cli is whisper.cpp from PyPI (manylinux wheels; built from its source where there's no wheel),
# run by editor/tools/whisper_cli.py, which takes whisper-cli's flags and writes its JSON.
PYWHISPER = "pywhispercpp==1.5.1"
WHISPER_DIR = MINE / "whisper"
WHISPER_CLI = MINE / "bin" / "whisper-cli"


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
    places = ((*[str(d / "ffmpeg") for d in APP_TOOLS], "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg", "/usr/local/opt/ffmpeg-full/bin/ffmpeg",
               shutil.which("ffmpeg")) if ON_MAC else (shutil.which("ffmpeg"), "/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"))
    for ff in places:
        if ff and ff not in seen and os.path.exists(ff):
            seen.append(ff)
            if can_draw(ff):
                probe = os.path.join(os.path.dirname(ff), "ffprobe")
                return ff, probe if os.path.exists(probe) else (shutil.which("ffprobe") or "ffprobe")
    return None, None


def find_whisper():
    if not ON_MAC:
        # The one setup.py --cloud puts here, when whisper.cpp loads; else one someone installed themselves.
        if WHISPER_CLI.exists() and runs([str(WHISPER_CLI), "--check"]):
            return str(WHISPER_CLI)
        return shutil.which("whisper-cli")
    for w in (*[str(d / "whisper-cli") for d in APP_TOOLS], shutil.which("whisper-cli"), "/opt/homebrew/bin/whisper-cli",
              "/usr/local/bin/whisper-cli"):
        if w and os.path.exists(w):
            return w
    return None


def runs(cmd, timeout=60):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def find_chrome():
    if ON_MAC:
        return CHROME if os.path.exists(CHROME) else None
    for c in (os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
              shutil.which("chromium"), shutil.which("chromium-browser")):
        if c and os.path.exists(c):
            return c
    return None


def model_places():
    return [MINE / "models", HOME / "Library" / "Application Support" / "Creator Studio" / "models", sfconfig.KIT / "editor" / "models"]


def checked(p):
    """A model downloaded from Thespis and matched to its sha256 (setup.py --cloud notes that next to it)."""
    try:
        return json.loads(p.with_name(p.name + ".ok").read_text()).get("size") == p.stat().st_size
    except (OSError, ValueError, AttributeError):
        return False


def find_model():
    for d in model_places():
        p = d / MODEL_NAME
        if p.exists() and (p.stat().st_size > 1_000_000_000 or checked(p)):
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
            digest = hashlib.sha256()
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                pct = int(got * 100 / total) if total else -1
                if pct >= 0 and pct // 10 != shown:
                    shown = pct // 10
                    print(f"  {pct}%", flush=True)
        if total and got != total:
            raise OSError("the download stopped before the end")
        if digest.hexdigest() != MODEL_SHA256:
            raise OSError("the file that came wasn't the right one")
    except Exception as e:  # noqa: BLE001 - said plainly, and no half file is left
        part.unlink(missing_ok=True)
        raise SystemExit(f"Couldn't download the speech model: {e}. Try again.")
    part.rename(dest)
    print("Speech model downloaded.")


def check():
    ff, probe = find_ffmpeg()
    found = {"ffmpeg": ff, "ffprobe": probe, "whisper_cli": find_whisper(), "whisper_model": find_model(),
             "chrome": find_chrome()}
    if not ON_MAC:
        return check_linux(found)
    missing, need_brew = [], []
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


def check_linux(found):
    """Linux (Claude's cloud): one command sets everything up, with no Homebrew and nothing to ask."""
    missing = []
    if not found["ffmpeg"]:
        missing.append("FFmpeg with captions and HDR")
    if not found["whisper_cli"]:
        missing.append("whisper.cpp, the speech-to-text")
    if not found["whisper_model"]:
        missing.append(f"The speech model ({MODEL_SIZE})")
    steps = [f"python3 {Path(__file__).resolve()} --cloud"] if missing else []
    notes = ["The face and hand checks need a Mac: check faces and pointing by eye."]
    if not found["chrome"]:
        notes.append("Chrome isn't installed: web screenshots and animations need it (everything else works).")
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
    if CLOUD:  # nothing to ask: videos go in ~/Thespis, and every version and the finished video go to the Thespis app
        return picked, {}, []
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


# ---------- Linux and Claude's cloud: everything installed by itself, asking nothing ----------

class Problem(Exception):
    """Why the cloud setup stopped, in a few plain words (Claude reads it)."""


def say(msg):
    print(msg, flush=True)


set_state = sfconfig.set_setup_state  # cloud-setup.json: running, ready or failed; the tools wait on it


def install_ffmpeg():
    if find_ffmpeg()[0]:
        return
    apt = shutil.which("apt-get")
    if not apt:
        raise Problem("FFmpeg isn't here, and there's no apt-get to install it")
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    say("Installing FFmpeg …")
    for args in (["update", "-qq"], ["install", "-y", "-qq", "--no-install-recommends", "ffmpeg"]):
        cmd = [apt, "-o", "DPkg::Lock::Timeout=120", *args]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900)
        if r.returncode != 0 and re.search(r"permission denied|are you root", r.stderr, re.I) and shutil.which("sudo"):
            r = subprocess.run(["sudo", "-n", *cmd], env=env, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            print(r.stderr[-2000:], flush=True)
            raise Problem("FFmpeg didn't install (apt-get " + args[0] + " failed)")
    if not find_ffmpeg()[0]:
        raise Problem("the FFmpeg that installed can't draw captions (it has no libass or zscale)")


def install_whisper():
    if find_whisper():
        return
    say("Installing the speech-to-text …")
    target, new = WHISPER_DIR / "py", WHISPER_DIR / "py.new"
    shutil.rmtree(new, ignore_errors=True)
    WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    tries = [[sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-input", "--target", str(new), PYWHISPER]]
    if shutil.which("uv"):
        tries.append(["uv", "pip", "install", "--quiet", "--target", str(new), "--python", sys.executable, PYWHISPER])
    for cmd in tries:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        if r.returncode == 0:
            break
        print(r.stderr[-2000:], flush=True)
        shutil.rmtree(new, ignore_errors=True)
    else:
        raise Problem("the speech-to-text didn't install from PyPI")
    shutil.rmtree(target, ignore_errors=True)
    new.replace(target)
    shutil.copy(Path(__file__).resolve().parent / "tools" / "whisper_cli.py", WHISPER_DIR / "whisper_cli.py")
    WHISPER_CLI.parent.mkdir(parents=True, exist_ok=True)
    WHISPER_CLI.write_text(f"#!{sys.executable}\n"
                           "# whisper-cli on this computer: whisper.cpp from PyPI, run by the editor's whisper_cli.py (setup.py --cloud).\n"
                           f"import sys\nsys.path[:0] = [{str(target)!r}, {str(WHISPER_DIR)!r}]\n"
                           "import whisper_cli\nsys.exit(whisper_cli.main(sys.argv[1:]))\n")
    WHISPER_CLI.chmod(0o755)
    if not find_whisper():
        raise Problem("the speech-to-text installed but doesn't start")


def opener(req, timeout=60):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise
        import ssl
        try:
            import certifi
        except ImportError:
            raise e
        return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))


def model_link(code, server):
    """Where Thespis keeps the speech model (a signed link, its size and sha256), or None if it isn't there yet."""
    if not code:
        return None
    req = urllib.request.Request(f"{server}/v1/web/edit/{urllib.parse.quote(code)}/tools", headers={"user-agent": "thespis-editor/2"})
    try:
        with opener(req) as r:
            m = json.loads(r.read() or b"{}").get("model") or {}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Problem(f"Thespis didn't give the speech model ({e.code})")
    except (urllib.error.URLError, OSError) as e:
        if sfconfig.NETWORK_REFUSAL.search(str(getattr(e, "reason", e))):
            raise Problem(f"Claude can't reach Thespis ({getattr(e, 'reason', e)}): add {urllib.parse.urlparse(server).hostname} to this chat's allowed domains")
        raise Problem(f"Thespis didn't answer ({getattr(e, 'reason', e)}): try again in a minute")
    if not m.get("url"):
        return None
    url = m["url"] if re.match(r"^https?://", m["url"]) else server + m["url"]
    return {"url": url, "sha256": (m.get("sha256") or "").lower() or None, "size": int(m.get("size") or 0) or None}


def fetch_model(url, sha256=None, size=None):
    dest = MINE / "models" / MODEL_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    h, got = hashlib.sha256(), 0
    say(f"Downloading the speech model ({MODEL_SIZE}) …")
    try:
        with opener(urllib.request.Request(url, headers={"user-agent": "thespis-editor/2"}), timeout=120) as r, open(part, "wb") as f:
            total = int(r.headers.get("content-length") or 0)
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
        if (total and got != total) or (size and got != size):
            raise OSError("the download stopped before the end")
        if sha256 and h.hexdigest() != sha256:
            raise OSError("it isn't the right file (its sha256 doesn't match)")
    except Exception as e:  # noqa: BLE001 - said plainly, and no half file is left
        part.unlink(missing_ok=True)
        raise Problem(f"the speech model didn't download: {getattr(e, 'reason', e)}")
    part.replace(dest)
    if sha256:
        dest.with_name(dest.name + ".ok").write_text(json.dumps({"sha256": sha256, "size": got}) + "\n")
    say("Speech model downloaded.")


def install_model(code, server):
    if find_model():
        return
    link = model_link(code, server)
    if link:
        fetch_model(link["url"], link["sha256"], link["size"])
        return
    try:  # not on Thespis yet: where the Mac gets it, if this computer may reach it
        fetch_model(MODEL_URL)
    except Problem:
        raise Problem("the speech model isn't on Thespis yet, and its usual download can't be reached from here")
    if not find_model():
        (MINE / "models" / MODEL_NAME).unlink(missing_ok=True)
        raise Problem("the speech model that downloaded is too small to be the right one")


def speech_works(problems):
    """whisper.cpp loads the downloaded model and hears a second of silence with it. One it can't load ("failed to
    initialize whisper context") is removed (it would crash the first transcription), so the next setup downloads it
    again. Any other failure (the check taking too long, the speech-to-text itself failing) is said, and the 1.6 GB
    model is kept."""
    cli, model = find_whisper(), find_model()
    if not cli or not model:
        return
    try:
        r = subprocess.run([cli, "--check", "-m", model], capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        problems.append("the speech check took too long (the speech model is kept): run the setup again")
        return
    except (OSError, subprocess.SubprocessError) as e:
        problems.append(f"the speech-to-text didn't start ({e}; the speech model is kept): run the setup again")
        return
    if r.returncode == 0:
        return
    if "failed to initialize whisper context" not in (r.stderr or ""):
        last = ((r.stderr or "").strip().splitlines() or [f"it stopped with {r.returncode}"])[-1].strip()[:200]
        problems.append(f"the speech check failed ({last}; the speech model is kept): run the setup again")
        return
    if Path(model).parent == MINE / "models":
        for p in (Path(model), Path(model + ".ok"), Path(model + ".loads")):
            p.unlink(missing_ok=True)
    problems.append("the speech model doesn't load (it was removed: run the setup again to download it again)")


def default_videos_dir():
    p = sfconfig.user_config_path()
    try:
        cur = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        cur = {}
    if not cur.get("videos_dir"):
        cur["videos_dir"] = str(HOME / "Thespis")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cur, indent=2) + "\n")
    Path(cur["videos_dir"]).expanduser().mkdir(parents=True, exist_ok=True)


def cloud_setup(code=None, server=None):
    """Everything the editor needs on this Linux computer. FFmpeg and whisper.cpp install while the model downloads."""
    st = sfconfig.setup_state()
    code = code or st.get("code")
    server = (server or st.get("server") or SERVER).rstrip("/")
    set_state("running", pid=os.getpid(), code=code, server=server, message="")
    problems = []

    def model():
        try:
            install_model(code, server)
        except Problem as e:
            problems.append(str(e))

    t = threading.Thread(target=model)
    t.start()
    try:
        install_ffmpeg()
        install_whisper()
    except Problem as e:
        problems.append(str(e))
    except Exception as e:  # noqa: BLE001 - anything else still ends the setup with a reason
        problems.append(f"setup stopped: {e}")
    t.join()
    if not problems:
        speech_works(problems)
    default_videos_dir()
    found, missing, steps, notes = check()
    where = save(found)
    if problems or missing:
        set_state("failed", message="; ".join(problems) or ", ".join(missing))
    else:
        set_state("ready", message="")
    return found, missing, steps, notes, where, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--download-model", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--videos", help="where the creator keeps their videos (a folder per video goes in it)")
    ap.add_argument("--finished", help="where finished videos are copied")
    ap.add_argument("--images", choices=["yes", "no"], help="make pictures with the creator's ChatGPT (Codex app)")
    ap.add_argument("--cloud", action="store_true", help="Linux and Claude's cloud: install everything, asking nothing")
    ap.add_argument("--code", help="the edit's code from Thespis, for the speech model's link (with --cloud)")
    ap.add_argument("--server", help="Thespis's address (with --cloud)")
    a = ap.parse_args()
    if a.videos or a.finished or a.images:
        save_choices(a)
    if a.cloud:
        found, missing, steps, notes, where, problems = cloud_setup(a.code, a.server)
        ok = not (problems or missing)
        if a.json:
            print(json.dumps({"ready": ok, "found": found, "missing": missing, "problems": problems, "notes": notes,
                              "config": str(where)}, indent=2))
        else:
            print("Ready to edit." if ok else "Not ready: " + "; ".join(problems or missing))
        sys.exit(0 if ok else 1)
    if a.download_model and not find_model():
        download_model()
    found, missing, steps, notes = check()
    where = save(found)
    try:  # the first time on a Mac: the editor's updates come by themselves from now on (autoupdate.py)
        sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
        import autoupdate
        if autoupdate.turn_on() == "turned on":
            notes.append(autoupdate.LINE)
    except Exception:
        pass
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
