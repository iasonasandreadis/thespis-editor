#!/usr/bin/env python3
"""Send Thespis the editor's own short note on where it let the creator down on a video (Jay, 12 Dec: "make a
conclusion of where the user found a problem with the editor and submit it somewhere so that we can see it and fix
it"). Only after the creator said yes to sending it, from the video's folder or with that folder after --video (then
it works from any folder):

    python3 editor/tools/feedback.py "Cut into a word twice; they had to ask again."
    python3 editor/tools/feedback.py --video "~/Movies/Thespis/012-eggs" "Cut into a word twice."

It sends the note (at most 800 characters, plain text: never the script, names or what's in the video), the same
random number for this Mac that finished.py sends, the editor's version, and, for a video from the Thespis website or
iPhone app, that video's code (so Thespis knows which account it came from). Nothing else. It prints one line saying
whether it went, and never stops the edit.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import finished  # noqa: E402

URL = os.environ.get("THESPIS_FEEDBACK_URL") or "https://mcp.getthespis.com/v1/editor/feedback"
MOST = 800
CODE = re.compile(r"[A-Za-z0-9_-]{12,64}")


def web_code(start=None):
    """The website or iPhone video's code, from its folder's .thespis-web.json (looking up from here), or ''."""
    here = Path(start or os.getcwd()).expanduser().resolve()
    for d in [here, *here.parents]:
        m = d / ".thespis-web.json"
        if m.is_file():
            code = str(finished._json(m).get("code") or "")
            return code if CODE.fullmatch(code) else ""
    return ""


def main(args):
    args, video = list(args), None
    if "--video" in args:
        i = args.index("--video")
        video = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    # Plain text: no control characters, spaces tidied, at most a few lines.
    text = " ".join(args)
    text = re.sub(r"[^\S\n]+", " ", re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", text))
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()
    if not text:
        print('Nothing to send: give the note in quotes, like feedback.py "Cut into a word twice."')
        return 0
    size = len(text.encode("utf-16-le")) // 2  # counted the way Thespis's server counts
    if size > MOST:
        print(f"Too long to send ({size} characters; at most {MOST}). Make it a few short lines.")
        return 0
    version, _ = finished.editor_version()
    body = json.dumps({"id": finished.install_id(), "code": web_code(video), "v": version, "text": text}).encode()
    req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            print("Not sent: Thespis already has enough notes from this Mac today.")
        else:
            print("Not sent: Thespis couldn't take this note.")
        return 0
    except Exception:
        print("Not sent: couldn't reach Thespis (no internet?).")
        return 0
    print("Sent to Thespis. Thanks.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
