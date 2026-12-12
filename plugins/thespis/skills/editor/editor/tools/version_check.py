#!/usr/bin/env python3
"""Is a newer version of this editor out? (Jay, 1 Dec: changes to the free /editor don't reach people who installed
it themselves, because Claude Code only updates plugins from Anthropic's own directory by itself.)

    python3 editor/tools/version_check.py

Prints one line when a newer version is out, and nothing otherwise. It looks at most once a day (the answer is kept in
~/.thespis/editor/latest.json), reads only the editor's public version file on GitHub (nothing about the creator or
their videos is sent), gives up after 3 seconds, and never stops the edit. Inside the Thespis app's own editor folder
(no plugin file) it says nothing: Thespis keeps that one current. Off with "update_check": false in
~/.thespis/editor/config.json.

It also turns on Claude Code's automatic updates for the editor (autoupdate.py, Jay, 12 Dec): silent when they're
already on, one line the first time.

In Claude's cloud (a fresh computer each time, so nothing to update) it only says so, in one line: it's the first
command of every new chat, so the editor knows before its first reply to skip the Mac's tips and guide.
"""
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402

DAY = 86400


def _json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def parts(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3]) or (0,)


CLOUD_LINE = 'This chat runs in Claude\'s cloud: follow "In a cloud session" in the skill.'


def main():
    if sfconfig.cloud():
        print(CLOUD_LINE)
        return
    if os.environ.get("THESPIS_NO_UPDATE_CHECK"):
        return
    cfg = sfconfig.user_config_path()
    if _json(cfg).get("update_check") is False:
        return
    try:
        import autoupdate
        if autoupdate.turn_on() == "turned on":
            print(autoupdate.LINE)
    except Exception:
        pass
    plugin = _json(sfconfig.KIT.parent.parent / ".claude-plugin" / "plugin.json")
    mine, repo, name = plugin.get("version"), str(plugin.get("repository") or ""), plugin.get("name")
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?$", repo)
    if not (mine and m and name):
        return
    cache = cfg.parent / "latest.json"
    seen = _json(cache)
    latest = seen.get("latest")
    if not latest or time.time() - float(seen.get("checked", 0)) > DAY:
        url = f"https://raw.githubusercontent.com/{m.group(1)}/main/plugins/{name}/.claude-plugin/plugin.json"
        try:
            latest = json.loads(urllib.request.urlopen(url, timeout=3).read().decode()).get("version") or latest
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"checked": int(time.time()), "latest": latest}) + "\n")
        except Exception:
            pass
    if latest and parts(latest) > parts(mine):
        print(f"A newer version of the editor is out ({latest}; this one is {mine}).")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
