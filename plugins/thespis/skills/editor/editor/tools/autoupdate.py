#!/usr/bin/env python3
"""Turn on automatic updates for the Thespis editor in Claude Code (Jay, 12 Dec: "It has to be updated automatically").

    python3 editor/tools/autoupdate.py

Claude Code updates a plugin by itself only when its marketplace has "autoUpdate": true (off by default for plugins
not made by Anthropic). This adds it to the thespis entry under extraKnownMarketplaces in Claude Code's settings.json,
and changes nothing else in that file. version_check.py (every new chat) and setup.py (the first time on a Mac) run it
too, so each /editor turns it on for itself: silent when it's already on, one line when it turned it on.

Only for the editor installed from the thespis marketplace (it lives in <Claude's folder>/plugins/cache/thespis/…, and
that folder's settings.json is the one changed). The Thespis Mac app's own editor and a copied folder are left alone.
An "autoUpdate": false someone set by hand stays, unless they ask for updates (running this tool by hand). Off with
"update_check": false in ~/.thespis/editor/config.json. It never stops the edit (a file it can't read is left alone).
THESPIS_CLAUDE_SETTINGS names another settings file (the tests use a temporary one).
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402

MARKET = "thespis"
LINE = "Automatic updates are on: new versions of the editor arrive by themselves."


def settings_path():
    """Claude Code's settings.json for this editor, or None when it isn't the installed plugin."""
    if os.environ.get("THESPIS_CLAUDE_SETTINGS"):
        return Path(os.path.expanduser(os.environ["THESPIS_CLAUDE_SETTINGS"]))
    # <config>/plugins/cache/thespis/<plugin>/<version>/skills/editor/editor/tools/autoupdate.py
    up = Path(__file__).resolve().parents
    if len(up) > 9 and up[6].name == MARKET and up[7].name == "cache" and up[8].name == "plugins":
        return up[9] / "settings.json"
    return None


def repo():
    """The editor's repository on GitHub (owner/name), from its own plugin.json."""
    plugin = Path(__file__).resolve().parents[2].parent.parent / ".claude-plugin" / "plugin.json"
    try:
        url = str(json.loads(plugin.read_text()).get("repository") or "")
    except (OSError, ValueError, AttributeError):
        return None
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else None


def opted_out():
    if os.environ.get("THESPIS_NO_UPDATE_CHECK"):
        return True
    try:
        return json.loads(sfconfig.user_config_path().read_text()).get("update_check") is False
    except (OSError, ValueError, AttributeError):
        return False


def turn_on(asked=False):
    """'on' (it already was), 'turned on', or None (not the installed plugin, turned off, or a file it can't change).
    asked: the creator asked for updates, so an "autoUpdate": false and the editor's own off switch don't hold."""
    path = settings_path()
    if path is None or (not asked and opted_out()):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
    except FileNotFoundError:
        settings = {}
    except Exception:
        return None  # unreadable or not JSON: never touch it
    if not isinstance(settings, dict):
        return None
    known = settings.get("extraKnownMarketplaces")
    if known is None:
        known = settings["extraKnownMarketplaces"] = {}
    if not isinstance(known, dict):
        return None
    entry = known.get(MARKET)
    if not isinstance(entry, dict):
        if not repo():
            return None
        entry = known[MARKET] = {"source": {"source": "github", "repo": repo()}}
    if entry.get("autoUpdate") is True:
        return "on"
    if entry.get("autoUpdate") is False and not asked:
        return None  # turned off by hand: theirs
    entry["autoUpdate"] = True
    # A settings.json that is a link (kept in a dotfiles folder, say): the file it points to is the one changed, and
    # the link stays a link.
    path = path.resolve()
    folder = path.parent
    tmp = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".settings-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)  # all at once: never half a settings file
    except Exception:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return None
    return "turned on"


def main():
    got = turn_on(asked=True)
    if got == "turned on":
        print(LINE)
    elif got == "on":
        print("Automatic updates were already on.")
    elif settings_path() is None:
        print("This editor wasn't installed with Claude's plugin command, so it can't update itself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
