#!/usr/bin/env python3
"""Count one finished video for Thespis, anonymously. Run it once, right after the creator approves a version:

    python3 editor/tools/finished.py

It sends Thespis a random number made on this Mac the first time (kept in ~/.thespis/editor/count-id), the editor's
version, and whether it ran inside the Thespis app. Never a name, an email, a file or anything about the video. It
never stops the edit: offline, or counting turned off, it says nothing and ends. To turn it off for good, put
"count": false in ~/.thespis/editor/config.json (or set THESPIS_NO_COUNT=1).
"""
import json
import os
import re
import secrets
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402

URL = os.environ.get("THESPIS_COUNT_URL") or "https://mcp.getthespis.com/v1/editor/finished"


def _json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def main():
    if os.environ.get("THESPIS_NO_COUNT"):
        return
    cfg = sfconfig.user_config_path()
    if _json(cfg).get("count") is False:
        return
    # The random number: made once on this Mac, the same for every video after.
    id_file = cfg.parent / "count-id"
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
    # Inside the Thespis app, the editor folder has Thespis's marker; the free /editor has its plugin.json.
    kit = sfconfig.KIT
    thespis = _json(kit / ".thespis-editor.json")
    plugin = _json(kit.parent.parent / ".claude-plugin" / "plugin.json")
    via = "thespis" if thespis else "plugin"
    version = str((thespis or plugin).get("version") or "")
    if not re.fullmatch(r"[\w.+-]{0,20}", version):
        version = ""
    body = json.dumps({"id": cid, "v": version, "via": via}).encode()
    req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


if __name__ == "__main__":
    main()
