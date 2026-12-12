#!/usr/bin/env python3
"""Count one finished video for Thespis, anonymously. Run it once, right after the creator approves a version, with
that version's render (or from the video's folder):

    python3 editor/tools/finished.py output/v3/034_v3.mp4

It sends Thespis a random number made on this Mac the first time (kept in ~/.thespis/editor/count-id), the editor's
version, whether it ran inside the Thespis app, and (roadmap D4) how many versions the video took, how many minutes
since its folder was made (at most a day: 1440) and where it started: the Thespis website or iPhone app, the Thespis
Mac app, or the editor on its own. Never a name, an email, a file or anything else about the video. It never stops the
edit: offline, or counting turned off, it says nothing and ends. To turn it off for good, put "count": false in
~/.thespis/editor/config.json (or set THESPIS_NO_COUNT=1).
"""
import json
import os
import re
import secrets
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402

URL = os.environ.get("THESPIS_COUNT_URL") or "https://mcp.getthespis.com/v1/editor/finished"


def _json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def install_id():
    """The random number: made once on this Mac, the same for every video after (the feedback sends it too)."""
    id_file = sfconfig.user_config_path().parent / "count-id"
    try:
        cid = id_file.read_text().strip()
    except OSError:
        cid = ""
    if not re.fullmatch(r"[0-9a-f]{32}", cid):
        cid = secrets.token_hex(16)
        try:
            id_file.parent.mkdir(parents=True, exist_ok=True)
            id_file.write_text(cid + "\n")
        except OSError:
            pass
    return cid


def editor_version():
    """(version, via): inside the Thespis app, the editor folder has Thespis's marker; the free /editor has its
    plugin.json."""
    kit = sfconfig.KIT
    thespis = _json(kit / ".thespis-editor.json")
    plugin = _json(kit.parent.parent / ".claude-plugin" / "plugin.json")
    version = str((thespis or plugin).get("version") or "")
    if not re.fullmatch(r"[\w.+-]{0,20}", version):
        version = ""
    return version, "thespis" if thespis else "plugin"


VERSION_DIR = re.compile(r"v\d+")


def video_folder(start=None):
    """The video's folder: the one with its versions (output/v1…), its website mark or its clips and brief, at or
    a few levels above `start` (the approved render, or the folder this runs in). None when it isn't found."""
    here = Path(start or os.getcwd()).expanduser().resolve()
    if not here.is_dir():
        here = here.parent
    for d in [here, *here.parents][:5]:
        try:
            out = d / "output"
            if (d / ".thespis-web.json").is_file() or (out.is_dir() and any(x.is_dir() and VERSION_DIR.fullmatch(x.name) for x in out.iterdir())) \
                    or ((d / "input").is_dir() and (d / "brief.md").is_file()):
                return d
        except OSError:
            return None
    return None


def about(folder, via):
    """{versions, minutes, src} for the count: only what can be told from the video's folder."""
    got = {}
    if folder is not None:
        out = folder / "output"
        try:
            n = sum(1 for x in out.iterdir() if x.is_dir() and VERSION_DIR.fullmatch(x.name))
        except OSError:
            n = 0
        if n:
            got["versions"] = min(n, 99)
        born = getattr(folder.stat(), "st_birthtime", None)
        if born:
            got["minutes"] = max(0, min(1440, int((time.time() - born) // 60)))
    mark = _json(folder / ".thespis-web.json") if folder is not None else {}
    if mark:
        got["src"] = mark.get("src") if mark.get("src") in ("website", "iphone") else "website"
    elif via == "thespis" or (folder is not None and (folder.parent.parent / ".thespis-editor.json").is_file()):
        got["src"] = "mac"
    else:
        got["src"] = "editor"
    return got


def main(args=()):
    if os.environ.get("THESPIS_NO_COUNT"):
        return
    if _json(sfconfig.user_config_path()).get("count") is False:
        return
    cid = install_id()
    version, via = editor_version()
    try:
        extra = about(video_folder(args[0] if args else None), via)
    except Exception:
        extra = {"src": "mac" if via == "thespis" else "editor"}
    body = json.dumps({"id": cid, "v": version, "via": via, **extra}).encode()
    req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
