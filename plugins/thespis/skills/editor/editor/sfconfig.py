"""This editor's settings, wherever the editor is installed (an editor folder or the Claude skill).

editor/config.json holds the defaults that ship with the editor (caption style, fonts, colour conversion, layout).
This Mac's tool paths come from ~/.thespis/editor/config.json when it exists (the skill's setup writes it), and
override the defaults. Relative paths in either file are inside the editor's own folder; videos are found from the
folder you run the tools in.
"""
import json
import os
import platform
import re
import shutil
import sys
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
MACHINE_KEYS = ("ffmpeg", "ffprobe", "whisper_cli", "whisper_model", "chrome")


def system():
    """The computer's system: "Darwin" on a Mac, "Linux" in Claude's cloud. THESPIS_PLATFORM stands in for it in tests."""
    return os.environ.get("THESPIS_PLATFORM") or platform.system()


def on_mac():
    return system() == "Darwin"


def mobile_cloud():
    return os.environ.get("THESPIS_MOBILE_CLOUD") == "1"


def cloud():
    return mobile_cloud() or os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def chrome_flags():
    """What headless Chrome needs on this computer on top of its usual flags: run as root on Linux (Claude's cloud),
    Chrome won't start without --no-sandbox, and the small shared memory there crashes pages without
    --disable-dev-shm-usage. Nothing on a Mac."""
    if on_mac() or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return []
    return ["--no-sandbox", "--disable-dev-shm-usage"]


# Claude's cloud refusing an address its network rules don't allow, as Python sees it: the proxy refusing the tunnel
# with a 403 (the shape Claude's docs describe; a 407 is taken the same way). Anything else is a hiccup.
NETWORK_REFUSAL = re.compile(r"tunnel connection failed:?\s*40[37]|connect tunnel failed,?\s*response\s*40[37]", re.I)
# A cloud chat reaches Thespis and its file storage (every clip, picture, song, version and the speech model go through
# signed links there): both go in the chat's allowed domains, always together.
SERVER_DOMAIN = "mcp.getthespis.com"
STORAGE_DOMAIN = "*.r2.cloudflarestorage.com"


def network_fix(server_host=None):
    """The two lines for the creator when Claude's cloud blocks Thespis or its storage. (The menu is the one Claude's
    docs give for a running cloud session on claude.ai/code; on the iPhone it isn't checked yet.)"""
    if mobile_cloud():
        return (f"This cloud task needs access to {server_host or SERVER_DOMAIN} and {STORAGE_DOMAIN}. "
                "Check the network settings for the environment or choose another editor in Thespis.")
    return ("Claude can't reach Thespis yet.\n"
            "Tap ⋯ next to this chat's title, then Edit environment, then Network access: add "
            f"{server_host or SERVER_DOMAIN} and {STORAGE_DOMAIN} under Allowed domains (one per line), save, and say done.")


def user_config_path():
    return Path(os.environ.get("THESPIS_EDITOR_CONFIG") or Path.home() / ".thespis" / "editor" / "config.json")


def setup_path():
    """In the cloud, how the first-time setup (setup.py --cloud, run in the background) is getting on."""
    return user_config_path().parent / "cloud-setup.json"


def setup_state():
    try:
        return json.loads(setup_path().read_text())
    except (OSError, ValueError):
        return {}


def set_setup_state(state, **more):
    """running (with the process doing it), ready or failed (with why); the tools wait on it (wait_for_setup)."""
    p = setup_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = setup_state()
    cur.update(more, state=state, at=time.time())
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(cur, indent=2) + "\n")
    tmp.replace(p)


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def start_setup(code=None, server=None):
    """In the cloud: install the editing tools (setup.py --cloud) in the background, its output in cloud-setup.log."""
    import subprocess
    log = user_config_path().parent / "cloud-setup.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(KIT / "editor" / "setup.py"), "--cloud"]
    cmd += ["--code", code] if code else []
    cmd += ["--server", server] if server else []
    with open(log, "ab") as out:
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    set_setup_state("running", pid=proc.pid, code=code, server=server, message="", blocked=False)
    return proc


def wait_for_setup():
    """In the cloud the tools install in the background while the editor starts: wait for them, up to nine minutes
    (one Bash call has ten), with a line once a minute so it's clear nothing is stuck, then carry on. A setup the
    network rules stopped is tried once more (the creator may have let Claude through since). Never on a Mac."""
    if not cloud():
        return
    retry = 'python3 "%s" --cloud' % (KIT / "editor" / "setup.py")
    began = time.time()
    end = began + float(os.environ.get("THESPIS_SETUP_WAIT") or 540)
    beat = float(os.environ.get("THESPIS_SETUP_BEAT") or 60)
    said, again = 0, None
    while True:
        st = setup_state()
        if st.get("state") in (None, "ready"):
            return
        if st.get("state") == "failed" and st.get("blocked") and not again:
            again = start_setup(st.get("code"), st.get("server"))
            continue
        if again and again.poll() is not None and st.get("state") == "running":
            st = {"state": "running", "pid": None}  # the setup started here ended without a word: said below
        if st.get("state") == "failed" and st.get("blocked"):
            from urllib.parse import urlparse
            print(network_fix(urlparse(st.get("server") or "").hostname), file=sys.stderr)
            sys.exit(3)
        if st.get("state") == "failed":
            sys.exit(f"The editing tools didn't install ({st.get('message') or 'no reason given'}). Try again with: {retry}")
        if not alive(st.get("pid")):
            sys.exit(f"The editing tools stopped installing halfway. Start again with: {retry}")
        now = time.time()
        if now >= end:
            print("The editing tools are still installing. Run this again straight away.", file=sys.stderr)
            sys.exit(4)
        if int((now - began) // beat) > said:
            said = int((now - began) // beat)
            print(f"Still installing the editing tools ({max(1, round((now - began) / 60))} min so far).", file=sys.stderr, flush=True)
        time.sleep(min(1, beat / 4))


def load():
    wait_for_setup()
    cfg = json.loads((KIT / "editor" / "config.json").read_text())
    p = user_config_path()
    if p.is_file():
        try:
            mine = json.loads(p.read_text())
        except ValueError:
            mine = {}
        cfg.update({k: mine[k] for k in MACHINE_KEYS if mine.get(k)})
    if not on_mac() and str(cfg.get("chrome") or "").startswith("/Applications/"):
        cfg["chrome"] = os.environ.get("CHROME_PATH") or shutil.which("google-chrome") or shutil.which("chromium") or cfg["chrome"]
    return cfg


def kit_path(p):
    p = Path(str(p)).expanduser()
    return p if p.is_absolute() else KIT / p
