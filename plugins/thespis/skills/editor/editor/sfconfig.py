"""This editor's settings, wherever the editor is installed (an editor folder or the Claude skill).

editor/config.json holds the defaults that ship with the editor (caption style, fonts, colour conversion, layout).
This Mac's tool paths come from ~/.thespis/editor/config.json when it exists (the skill's setup writes it), and
override the defaults. Relative paths in either file are inside the editor's own folder; videos are found from the
folder you run the tools in.
"""
import json
import os
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
MACHINE_KEYS = ("ffmpeg", "ffprobe", "whisper_cli", "whisper_model", "chrome")


def user_config_path():
    return Path(os.environ.get("THESPIS_EDITOR_CONFIG") or Path.home() / ".thespis" / "editor" / "config.json")


def load():
    cfg = json.loads((KIT / "editor" / "config.json").read_text())
    p = user_config_path()
    if p.is_file():
        try:
            mine = json.loads(p.read_text())
        except ValueError:
            mine = {}
        cfg.update({k: mine[k] for k in MACHINE_KEYS if mine.get(k)})
    return cfg


def kit_path(p):
    p = Path(str(p)).expanduser()
    return p if p.is_absolute() else KIT / p
