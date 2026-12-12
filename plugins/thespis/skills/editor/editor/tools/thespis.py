"""A video started on the Thespis website: what the editor fetches from it and sends back.

The website gives the creator a first message for this chat with the video's code. Run from any folder:
  thespis.py start CODE            makes the video's folder in videos_dir, writes brief.md and START.md, fetches the
                                   pictures and song picked for it, and prints the folder
Then, from the video's folder (or with a path inside it):
  thespis.py send output/v3/x.mp4  uploads a small copy of that version for the creator to watch on the website
  thespis.py find "frying eggs"    searches their B-roll, pictures and songs and prints only the few that fit best
                                   (find alone: their folders; find "Kitchen": that folder)
  thespis.py get "Folder/name"     fetches one B-roll clip, picture or song from their library, by the name find prints
  thespis.py ask "what and where"  asks for something only they can give (a screenshot, a recording): a row on the website
  thespis.py answers               fetches what they added for each ask, and pictures they added since
  thespis.py notes                 prints the notes they sent, numbered
  thespis.py note 2 done v3        marks note 2 done in v3   (or: note 2 not "why, in a few words")
  thespis.py done-asking 1         takes ask 1 off their list (you don't need it any more)
  thespis.py finished output/v3/x.mp4   the version they approved: the video moves to Finished on the website
find also works in a video from the Thespis Mac app: it searches the library.json Thespis keeps next to config.json.
Only Python's standard library, plus FFmpeg for the small copy. The code reaches this one video and nothing else."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitpaths  # noqa: E402

SERVER = os.environ.get("THESPIS_SERVER", "https://mcp.getthespis.com").rstrip("/")
MARK = ".thespis-web.json"
# The website sends older tools (without find) the whole library in the brief; this says these have it.
AGENT = "thespis-editor/2"
IMAGE = re.compile(r"\.(png|jpe?g|webp|gif|heic)$", re.I)


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def _open(req, timeout=120):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise
        import ssl  # a Python without its certificates installed: use certifi's when it's there
        try:
            import certifi
        except ImportError:
            raise e
        return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))


def call(server, code, method, action, body=None, query=None):
    url = f"{server}/v1/web/edit/{urllib.parse.quote(code)}/{action}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request(url, data=data, method=method, headers={"content-type": "application/json", "user-agent": AGENT})
    try:
        with _open(req) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", {}).get("message")
        except Exception:
            msg = None
        fail(msg or f"The Thespis website said {e.code}.")
    except urllib.error.URLError as e:
        fail(f"Couldn't reach the Thespis website ({e.reason}). Check the internet connection and try again.")


def absolute(server, url):
    return url if re.match(r"^https?://", url) else server + url


def download(server, url, to):
    to = Path(to)
    to.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(absolute(server, url), headers={"user-agent": AGENT})
    tmp = to.with_name(to.name + ".part")
    with _open(req, timeout=600) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    tmp.replace(to)
    return to


def free_name(folder, name):
    p = Path(folder) / name
    n = 2
    while p.exists():
        p = Path(folder) / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    return p


def config_path():
    return Path(os.environ.get("THESPIS_EDITOR_CONFIG") or Path.home() / ".thespis" / "editor" / "config.json")


def videos_dir():
    p = config_path()
    try:
        d = json.loads(p.read_text()).get("videos_dir")
    except (OSError, ValueError):
        d = None
    return Path(d).expanduser() if d else None


def try_mark(start=None):
    """The video this folder (or a file in it) belongs to: its .thespis-web.json, looking up from there. None if none."""
    here = Path(start or os.getcwd()).resolve()
    if here.is_file() or not here.exists():
        here = here.parent
    for d in [here, *here.parents]:
        m = d / MARK
        if m.is_file():
            try:
                return d, json.loads(m.read_text())
            except ValueError:
                break
    if os.environ.get("THESPIS_CODE"):
        return Path(os.getcwd()), {"code": os.environ["THESPIS_CODE"], "server": SERVER}
    return None


def find_mark(start=None):
    return try_mark(start) or fail("This isn't a video from the Thespis website: run this from the video's folder (the one `thespis.py start` made).")


def slug(title):
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return "-".join(s.split("-")[:5])[:40]


def start(code):
    root = videos_dir()
    if not root:
        fail("Do the first-time setup first (where to keep videos), then run this again.", 2)
    info = call(SERVER, code, "GET", "start")
    name = info["number"] + (f"-{slug(info.get('title'))}" if slug(info.get("title")) else "")
    folder = root / name
    # The same video started again keeps its folder; another video with the same name gets its own.
    n = 2
    while folder.exists() and (folder / MARK).is_file() and json.loads((folder / MARK).read_text()).get("code") != code:
        folder = root / f"{name}-{n}"
        n += 1
    for sub in ("input", "pictures", "broll", "music", "output", "edit"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / MARK).write_text(json.dumps({"code": code, "server": SERVER, "number": info["number"]}))
    (folder / "brief.md").write_text(info.get("brief") or "")
    got = []
    for p in info.get("pictures") or []:
        to = folder / "pictures" / p["name"]
        if not to.exists():
            download(SERVER, p["url"], to)
        got.append(f"pictures/{p['name']}")
    song = info.get("song")
    if song:
        to = folder / "music" / song["name"]
        if not to.exists():
            download(SERVER, song["url"], to)
        got.append(f"music/{song['name']}")
    start_md = (info.get("note") or "").strip() + "\n\n"
    start_md += f"This video's folder: {folder}\nIts brief: brief.md (the script, how to edit it, and the creator's B-roll, pictures and songs).\n"
    if got:
        start_md += "Already here: " + ", ".join(got) + "\n"
    if info.get("versions"):
        start_md += "Versions the creator already has on the website: " + ", ".join(f"v{v}" for v in info["versions"]) + ". Number the next one after them.\n"
    start_md += "The tools above are thespis.py in this skill's editor/tools folder: run them from this folder.\n"
    (folder / "START.md").write_text(start_md)
    print(folder)
    print(start_md)


def small_copy(src):
    """A copy small enough to upload quickly and play anywhere: at most 1280 px tall (720 wide for a vertical video),
    H.264 and AAC, ready to play before it has all downloaded."""
    out = Path(tempfile.mkdtemp(prefix="thespis-")) / (Path(src).stem + ".mp4")
    cmd = [kitpaths.FFMPEG, "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
           "-vf", "scale='if(gt(iw,ih),min(1280,iw),-2)':'if(gt(iw,ih),-2,min(1280,ih))'",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        fail("Couldn't make the small copy: " + (r.stderr.strip().splitlines() or ["FFmpeg failed"])[-1])
    return out


def version_number(path):
    m = re.search(r"(?:^|[/_\-.])v(\d+)(?=[/_\-.]|$)", str(path), re.I)
    return int(m.group(1)) if m else 0


def send(path):
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        fail(f"There's no file at {path}.")
    folder, mark = find_mark(src)
    server, code = mark.get("server") or SERVER, mark["code"]
    copy = small_copy(src)
    size = copy.stat().st_size
    target = call(server, code, "POST", "send", {"name": copy.name, "size": size})
    with open(copy, "rb") as f:
        req = urllib.request.Request(absolute(server, target["url"]), data=f, method=target.get("method", "PUT"),
                                     headers={"content-length": str(size), "content-type": "video/mp4"})
        try:
            _open(req, timeout=900).close()
        except urllib.error.HTTPError as e:
            fail(f"The upload didn't go through ({e.code}). Try again.")
    r = call(server, code, "POST", "sent", {"key": target["key"], "n": version_number(src)})
    try:
        copy.unlink()
        copy.parent.rmdir()
    except OSError:
        pass
    print(f"v{r['n']} is on the Thespis website for the creator to watch.")


def get(name):
    folder, mark = find_mark()
    server, code = mark.get("server") or SERVER, mark["code"]
    r = call(server, code, "GET", "get", query={"name": name})
    sub = {"broll": "broll", "picture": "pictures", "song": "music"}[r["kind"]]
    to = folder / sub / r["name"]
    if not to.exists():
        download(server, r["url"], to)
    print(to.relative_to(folder))


# ---------- find: the creator's library, searched here so only the few that fit reach the chat ----------

STOP = set("a an and are as at be but by can do for from get had has have he her his i if in into is it its just me my "
           "no not of on or our out she so some than that the their them then there these they this to up us was we "
           "what when where which who will with you your".split())
KINDS = (("broll", "B-roll", ("clip", "clips")), ("pictures", "Pictures", ("picture", "pictures")), ("songs", "Songs", ("song", "songs")))
SHOW = 6       # the best few of each kind
FOLDER = 40    # a whole folder, asked for by its name
FRESH = 300    # seconds the website's index is kept in the video's folder before it's asked again


def stem(w):
    for end in ("ing", "ed", "s"):
        if len(w) > len(end) + 2 and w.endswith(end):
            return w[: -len(end)]
    return w


def words(text):
    return {stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 1 and w not in STOP}


def score(want, have):
    """1 for each word looked for that it has, ½ for a near one (dish, dishes)."""
    n = 0.0
    for q in want:
        if q in have:
            n += 1
        elif len(q) >= 3 and any(len(h) >= 3 and (h.startswith(q) or q.startswith(h)) for h in have):
            n += 0.5
    return n


def folder_of(name):
    return name.split("/")[0] if "/" in name else ""


def overview(items, noun):
    n = {}
    for x in items:
        f = folder_of(x["name"])
        n[f] = n.get(f, 0) + 1
    loose = n.pop("", 0)
    parts = [f"{f} {k}" for f, k in sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))]
    if loose and parts:
        parts.append(f"{loose} not in a folder")
    return f"{len(items)} {noun[0] if len(items) == 1 else noun[1]}" + (": " + ", ".join(parts) if parts else "")


def web_index(folder, mark):
    cache = folder / "edit" / "library.json"
    try:
        if time.time() - cache.stat().st_mtime < FRESH:
            return json.loads(cache.read_text())
    except (OSError, ValueError):
        pass
    ix = call(mark.get("server") or SERVER, mark["code"], "GET", "library")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(ix))
    return ix


def libraries():
    """The creator's library on the website (a video from the website) and on this Mac (from the Thespis app)."""
    out = []
    mark = try_mark()
    if mark:
        out.append(("web", web_index(*mark)))
    local = config_path().parent / "library.json"
    if local.is_file():
        try:
            out.append(("mac", json.loads(local.read_text())))
        except ValueError:
            pass
    return out


def find(query):
    libs = libraries()
    if not libs:
        fail("There's no library to search here: run this from the video's folder.")
    query = (query or "").strip().strip("\"'")
    want = words(query)
    groups = []  # (heading, lines) for each kind in each library
    found = []   # (heading, hits) to rank, once every kind is scored
    for kind, title, noun in KINDS:
        for where, ix in libs:
            part = ix.get(kind) or {}
            items = part.get("items") or []
            if not items:
                continue
            place = " on the website" if where == "web" and len(libs) > 1 else ""
            if where == "mac" and part.get("dir"):
                place = f" in {part['dir']}"
            if not query:
                groups.append((f"{title}{place}: {overview(items, noun)}", []))
                continue
            folder = sorted((x for x in items if folder_of(x["name"]).lower() == query.lower()), key=lambda x: (x.get("used", 0), x["name"]))
            if folder:
                more = [f"…and {len(folder) - FOLDER} more in it."] if len(folder) > FOLDER else []
                groups.append((f"{title}{place}, the {folder_of(folder[0]['name'])} folder:", [f"- {x['line']}" for x in folder[:FOLDER]] + more))
                continue
            hits = []
            for x in items:
                text = " ".join([re.sub(r"[/._-]+", " ", x["name"]), x.get("line", "")] + [p.get("what", "") for p in x.get("parts") or []])
                n = score(want, words(text))
                if n > 0:
                    hits.append((n, x))
            if hits:
                found.append((f"{title}{place}:", hits))
    # Only what fits about as well as the best match: one near word ("view" for "tiktok views") isn't a match.
    best = max((n for _, hits in found for n, _ in hits), default=0)
    for heading, hits in found:
        hits = sorted((h for h in hits if h[0] >= max(0.5, best * 0.6)), key=lambda h: (-h[0], h[1].get("used", 0), h[1]["name"]))
        if not hits:
            continue
        lines = []
        for n, x in hits[:SHOW]:
            lines.append(f"- {x['line']}")
            parts = [(score(want, words(p.get("what", ""))), p) for p in x.get("parts") or []]
            parts = [pp for pp in parts if pp[0] > 0]
            if len(x.get("parts") or []) > 1 and parts:
                fit = max(parts, key=lambda pp: pp[0])[1]
                lines.append(f"  the part that fits: {fit['at']} {fit['what']}")
        if len(hits) > SHOW:
            lines.append(f"  ({len(hits) - SHOW} more fit as well or a little less: add a word to narrow it)")
        groups.append((heading, lines))
    if not groups:
        print(f'Nothing in the library fits "{query}". Try other words, or run find alone to see the folders.')
        return
    out = [line for heading, lines in groups for line in [heading, *lines]]
    if query and any(where == "web" for where, _ in libs):
        out.append('Get one from the website with: thespis.py get "<its name, as above>"')
    print("\n".join(out))


def ask(text):
    folder, mark = find_mark()
    r = call(mark.get("server") or SERVER, mark["code"], "POST", "ask", {"text": text})
    print(f"Ask {r['n']} is on the creator's Edit page, with a place to add the file. Get what they add with: thespis.py answers")


def answers():
    folder, mark = find_mark()
    server, code = mark.get("server") or SERVER, mark["code"]
    r = call(server, code, "GET", "answers")
    seen_file = folder / "edit" / "thespis-got.json"
    try:
        seen = json.loads(seen_file.read_text())
    except (OSError, ValueError):
        seen = {}
    lines = []
    for q in r.get("requests") or []:
        got = []
        for f in q.get("files") or []:
            sub = "pictures" if IMAGE.search(f["name"]) else "input"
            mark_key = f"ask:{q['ask']}:{f['name']}:{f.get('at')}"
            if mark_key not in seen:
                to = free_name(folder / sub, f["name"])
                download(server, f["url"], to)
                seen[mark_key] = str(to.relative_to(folder))
            got.append(seen[mark_key])
        lines.append(f"{q['n']}. {q['ask']} → " + (", ".join(got) if got else "nothing yet"))
    for p in r.get("pictures") or []:
        mark_key = f"pic:{p['name']}"
        if mark_key not in seen and not (folder / "pictures" / p["name"]).exists():
            to = free_name(folder / "pictures", p["name"])
            download(server, p["url"], to)
            seen[mark_key] = str(to.relative_to(folder))
            lines.append(f"New picture: {seen[mark_key]}")
    seen_file.parent.mkdir(parents=True, exist_ok=True)
    seen_file.write_text(json.dumps(seen))
    print("\n".join(lines) if lines else "Nothing asked yet.")


def clock(t):
    s = max(0, int(float(t or 0)))
    return f"{s // 60}:{s % 60:02d}"


def notes():
    folder, mark = find_mark()
    r = call(mark.get("server") or SERVER, mark["code"], "GET", "notes")
    out = []
    for x in r.get("notes") or []:
        state = f" (done in {x['in']})" if x["done"] == "yes" and x.get("in") else " (done)" if x["done"] == "yes" else f" (not done: {x['why']})" if x["done"] == "no" else ""
        out.append(f"{x['n']}. {x['ver'] or 'v?'} {clock(x['t'])} {x['text']}{state}")
    print("\n".join(out) if out else "No notes yet.")


def note(args):
    if len(args) < 2 or args[1] not in ("done", "not"):
        fail('Use: thespis.py note 2 done v3   or   thespis.py note 2 not "why, in a few words"')
    folder, mark = find_mark()
    body = {"n": int(args[0]), "done": "yes" if args[1] == "done" else "no"}
    if args[1] == "done":
        body["in"] = args[2] if len(args) > 2 else ""
    else:
        body["why"] = " ".join(args[2:])
    call(mark.get("server") or SERVER, mark["code"], "POST", "note", body)
    print(f"Note {args[0]} marked {'done' if body['done'] == 'yes' else 'not done'}.")


def done_asking(n):
    folder, mark = find_mark()
    call(mark.get("server") or SERVER, mark["code"], "POST", "done-asking", {"n": int(n)})
    print(f"Ask {n} is off the list.")


def finished(path=None):
    folder, mark = find_mark(path)
    r = call(mark.get("server") or SERVER, mark["code"], "POST", "finished", {"n": version_number(path or "")})
    print(f"v{r['n']} is Finished on the Thespis website.")


def main(argv):
    if not argv:
        fail(__doc__)
    cmd, rest = argv[0], argv[1:]
    if cmd == "start" and rest:
        start(rest[0])
    elif cmd == "send" and rest:
        send(rest[0])
    elif cmd == "find":
        find(" ".join(rest))
    elif cmd == "get" and rest:
        get(" ".join(rest))
    elif cmd == "ask" and rest:
        ask(" ".join(rest))
    elif cmd == "answers":
        answers()
    elif cmd == "notes":
        notes()
    elif cmd == "note" and rest:
        note(rest)
    elif cmd == "done-asking" and rest:
        done_asking(rest[0])
    elif cmd == "finished":
        finished(rest[0] if rest else None)
    else:
        fail(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
