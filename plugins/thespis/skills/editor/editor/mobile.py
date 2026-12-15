"""Thespis on a fresh Linux cloud task. Credentials and media stay outside the kit."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def fingerprint(src):
    sha = hashlib.sha256()
    with src.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def deliver(api, action, path):
    src = Path(path).expanduser().resolve(strict=True)
    folder, mark = api.find_mark(src)
    if mark.get("server") != api.SERVER or folder.parent != api.videos_dir().resolve():
        raise SystemExit("Use the original Thespis project.")
    n = api.version_number(src)
    if not n or src.parent != folder / "output" / f"v{n}" or src.suffix.lower() not in (".mp4", ".mov", ".m4v"):
        raise SystemExit("Choose the checked render in output/vN.")
    code = mark["code"]
    if action == "send":
        digest = fingerprint(src)
        version = api.send(str(src))
        with (folder / f".preview-{version}.json").open("x") as f:
            json.dump({"sha256": digest, "file": str(src.relative_to(folder))}, f)
        return
    approval = api.call(api.SERVER, code, "GET", "wait", query={"last": "1"})
    version = int(approval.get("finish") or 0)
    saved = folder / f".preview-{version}.json"
    if not version or not saved.is_file():
        raise SystemExit("Open the original chat for the version approved in Thespis.")
    receipt = json.loads(saved.read_text())
    if receipt["file"] != str(src.relative_to(folder)) or receipt["sha256"] != fingerprint(src):
        raise SystemExit(f"Use the unchanged original render for approved v{version}.")
    if not api.upload_final(api.SERVER, code, src, version, require_approval=True):
        raise SystemExit("Delivery unconfirmed. Keep the original file and check approval in Thespis.")
    print(f"Full-quality v{version} delivered to Thespis.")


def main(args):
    os.umask(0o077)
    import sfconfig
    if sfconfig.system() != "Linux":
        sys.exit("Open a new cloud task on your phone.")
    if not args:
        sys.exit("Read MOBILE.md before starting.")
    os.environ["THESPIS_MOBILE_CLOUD"] = "1"
    if args == ["setup"]:
        subprocess.run([sys.executable, str(ROOT / "setup.py"), "--cloud"], check=True)
        return
    if args[0] == "start" and (len(args) != 2 or not re.fullmatch(r"[a-zA-Z0-9_-]{16}", args[1])):
        sys.exit("Copy the first message again from Thespis.")
    sys.path.insert(0, str(ROOT / "tools"))
    import thespis as api
    if args[0] in ("send", "finished"):
        if len(args) != 2:
            sys.exit("Include the full path of the checked render.")
        deliver(api, *args)
    else:
        api.main(args)
        if args[0] == "start":
            # Each later cloud command runs in a new shell. Wait here for the shared config.
            sfconfig.wait_for_setup()


if __name__ == "__main__":
    main(sys.argv[1:])
