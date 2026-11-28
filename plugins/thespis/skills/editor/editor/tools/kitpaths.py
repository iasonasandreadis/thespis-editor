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
