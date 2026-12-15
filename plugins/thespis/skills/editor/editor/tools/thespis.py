"""A video started on the Thespis website: what the editor fetches from it and sends back.

The website gives the creator a first message for this chat with the video's code. Every command works from any
folder (the shell's folder doesn't matter):
  thespis.py start CODE            makes the video's folder in videos_dir, writes brief.md and START.md, fetches the
                                   pictures and song picked for it, and prints the folder
Then, with the video's folder after --video (or run from inside it; send and finished find it from the file's path):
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
  thespis.py wait                  after a version is sent: waits (up to 8 minutes) for the creator in Thespis, and
                                   prints what they did: It's done on a version (it's approved), or the notes they sent
  thespis.py prefs                 prints the lessons Thespis keeps for this creator (what they asked for before)
  thespis.py prefs save [FILE]     keeps PREFERENCES.md (or FILE) in Thespis, for their next edits (lessons another
                                   chat kept there meanwhile are merged in first)
  thespis.py get original          when copying a video: the original, into reference/
  for example: thespis.py answers --video "~/Movies/Thespis/004-my-morning"
A chat with no code from Thespis connects to the creator's account instead:
  thespis.py connect               prints a short code and a line for the creator: they approve it in the Thespis app
  thespis.py connect --wait        waits for their Approve (up to 8 minutes), then does what start does with the
                                   video Thespis made for this chat; with --video, that folder becomes the video
                                   (one outside videos_dir: its input/ and edit/ are copied into a new one there)
find also works in a video from the Thespis Mac app: it searches the library.json Thespis keeps next to config.json.
(In /editor on a computer that also has videos from the website, find without a video's folder asks for --video.)
In Claude's cloud (CLAUDE_CODE_REMOTE=true), start also sets this computer up by itself (setup.py --cloud, in the
background: the tools that need it wait for it), brings back the creator's lessons, and finished also uploads the
full-quality video to Thespis, since this computer is thrown away later. A computer that was thrown away mid-edit:
start CODE again (any folder) makes the folder again and brings back the versions' numbers and the lessons.
Only Python's standard library, plus FFmpeg for the small copy. The code reaches this one video, and the lessons the
editor keeps for the creator's account (prefs reads and saves them)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sfconfig  # noqa: E402  (kitpaths, for FFmpeg, only where it's needed: in the cloud it waits for the setup)

SERVER = os.environ.get("THESPIS_SERVER", "https://mcp.getthespis.com").rstrip("/")
CLOUD = sfconfig.cloud()
PREFS_MAX = 12000  # characters of lessons Thespis keeps
FINAL_MAX = 2e9    # the full-quality video, at most
MARK = ".thespis-web.json"
# The website sends older tools (without find) the whole library in the brief, tells only tools whose get knows the
# original to copy (3 and up) to get it, and only tools with wait (4 and up) to wait for It's done; these have all three.
AGENT = "thespis-editor/4"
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


def host_of(url):
    return urllib.parse.urlparse(url).hostname or url


def blocked(host):
    """In Claude's cloud, a host this chat isn't allowed to reach: the fix, in two lines for the creator. Thespis and its
    file storage always go in together (every file comes and goes through the storage)."""
    if host.endswith(sfconfig.STORAGE_DOMAIN.lstrip("*")):
        host = host_of(SERVER)
    fail(sfconfig.network_fix(host), 3)


def answer_of(e):
    """An HTTP error's body: (Thespis's message or None, raw text). Thespis always answers in JSON."""
    if hasattr(e, "thespis"):
        return e.thespis
    try:
        raw = e.read() or b""
    except Exception:
        raw = b""
    try:
        err = json.loads(raw).get("error")
        got = (err.get("message") if isinstance(err, dict) else str(err)) or "", raw.decode("utf-8", "replace")
    except Exception:
        got = None, raw.decode("utf-8", "replace")
    e.thespis = got  # read once: whoever looks next gets the same
    return got


# ---------- getting through in Claude's cloud ----------
# The cloud's network rules refuse an address that isn't allowed. Claude's docs (errors, "Host not allowed in a cloud
# session") name the shapes, for example: a 403, sometimes with "x-deny-reason: host_not_allowed" (only that header
# confirms it), a DNS error, or a certificate that isn't the site's; through a proxy, Python says "Tunnel connection
# failed: 403 Forbidden". Taken as the rules anytime: that header, a 407, and the refused tunnel. Anything else (a
# dropped connection, a timeout, a server restarting, a 403 page) is a hiccup: tried again, then said plainly, never
# "add this domain", unless this computer has never reached that address and couldn't connect at all (no such host,
# nothing to connect to, a certificate that isn't the site's, a 403 page): then the rules are the likely reason.
REFUSAL = sfconfig.NETWORK_REFUSAL
RETRY_CODES = (502, 503, 504)


def tries():
    return max(1, int(os.environ.get("THESPIS_TRIES") or 3)) if CLOUD else 1


def pause(n):
    time.sleep(float(os.environ.get("THESPIS_RETRY_WAIT", "4")) * n)


def reached_path():
    return config_path().parent / "reached.json"


def reached(host):
    try:
        return host in json.loads(reached_path().read_text())
    except (OSError, ValueError, TypeError):
        return False


def note_reached(host):
    """This computer got an answer from host: from now on, not getting through is a hiccup, not the network rules."""
    if not CLOUD or reached(host):
        return
    try:
        seen = json.loads(reached_path().read_text())
    except (OSError, ValueError):
        seen = {}
    seen[host] = int(time.time())
    try:
        reached_path().parent.mkdir(parents=True, exist_ok=True)
        reached_path().write_text(json.dumps(seen))
    except OSError:
        pass


def why(e):
    return str(getattr(e, "reason", e))


def never_sent(e):
    """The request never reached the server (refused, no such host, the tunnel not opened): safe to send again."""
    r = getattr(e, "reason", e)
    return isinstance(r, (ConnectionRefusedError, socket.gaierror)) or "tunnel connection failed" in str(r).lower()


def unreachable(e):
    """Not getting through in a way the network rules cause (Claude's docs: a DNS error, a certificate that isn't the
    site's; and nothing to connect to, since in the cloud everything goes through the rules' proxy). A connection
    dropped or reset after it opened, or a timeout, is a hiccup: the address was reached."""
    r = getattr(e, "reason", e)
    return isinstance(r, (socket.gaierror, ConnectionRefusedError)) or "CERTIFICATE_VERIFY_FAILED" in str(r)


def site_answered(e, text):
    """An HTTP error with the site's own answer: Thespis's JSON, or its storage's XML."""
    return answer_of(e)[0] is not None or "<Error>" in (text or "")


def through(make, url, timeout=120, again=True):
    """Opens make()'s request (built again for each try). On a Mac: one try, errors as they come. In Claude's cloud: the
    network rules refusing the address → the two-line fix (exit 3); a hiccup → tried again (again: a GET, an upload to
    a signed link, or a POST that's safe to repeat; any request that never left), then said plainly (exit 4). The site's
    own answers (an HTTPError) go back to the caller."""
    host = host_of(url)
    n = 0
    while True:
        n += 1
        try:
            r = _open(make(), timeout=timeout)
        except urllib.error.HTTPError as e:
            if not CLOUD:
                raise
            # The cloud's own refusal first, whatever its body looks like (a JSON one isn't Thespis's answer).
            if (e.headers or {}).get("x-deny-reason") or e.code == 407:
                blocked(host)
            msg, text = answer_of(e)
            if site_answered(e, text):
                note_reached(host)
                raise
            if e.code in (403, 451) and not reached(host):
                blocked(host)
            if e.code in RETRY_CODES and again and n < tries():
                pause(n)
                continue
            if e.code in RETRY_CODES:
                fail(f"Thespis didn't answer ({e.code}). Run this again straight away.", 4)
            raise
        except (urllib.error.URLError, OSError) as e:
            if not CLOUD:
                raise
            if REFUSAL.search(why(e)):
                blocked(host)
            if n < tries() and (again or never_sent(e)):
                pause(n)
                continue
            if not reached(host) and unreachable(e):
                blocked(host)
            fail(f"Thespis didn't answer ({why(e)}). Run this again straight away.", 4)
        note_reached(host)
        return r


def call(server, code, method, action, body=None, query=None, quiet=False, again=None, refused=None):
    """One call to the website. quiet: an address an older website doesn't have yet gives None instead of stopping.
    again: safe to send twice (every GET; a POST only when it says so). refused: called first when Thespis itself says
    404 (the code ran out, or its video was deleted)."""
    url = f"{server}/v1/web/edit/{urllib.parse.quote(code)}/{action}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body or {}).encode() if method == "POST" else None
    make = lambda: urllib.request.Request(url, data=data, method=method, headers={"content-type": "application/json", "user-agent": AGENT})  # noqa: E731
    try:
        with through(make, url, again=method == "GET" if again is None else again) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg, text = answer_of(e)
        if quiet:
            return None
        if refused and e.code == 404 and msg is not None:
            refused()
        fail(msg or f"The Thespis website said {e.code}.")
    except (urllib.error.URLError, OSError) as e:
        fail(f"Couldn't reach the Thespis website ({getattr(e, 'reason', e)}). Check the internet connection and try again.")


def absolute(server, url):
    return url if re.match(r"^https?://", url) else server + url


def download(server, url, to):
    to = Path(to)
    to.parent.mkdir(parents=True, exist_ok=True)
    url = absolute(server, url)
    tmp = to.with_name(to.name + ".part")
    n = 0
    while True:
        n += 1
        r = through(lambda: urllib.request.Request(url, headers={"user-agent": AGENT}), url, timeout=600)
        try:
            with r, open(tmp, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
        except (urllib.error.URLError, OSError) as e:  # the connection dropped halfway: in the cloud, start it again
            tmp.unlink(missing_ok=True)
            if not CLOUD:
                raise
            if n < tries():
                pause(n)
                continue
            fail(f"Thespis didn't answer ({why(e)}). Run this again straight away.", 4)
        break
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


VIDEO = None  # the video's folder, from --video: the commands then work from any folder


def try_mark(start=None):
    """The video this folder (or a file in it) belongs to: its .thespis-web.json, looking up from there. None if none."""
    here = Path(start or VIDEO or os.getcwd()).expanduser().resolve()
    if here.is_file() or not here.exists():
        here = here.parent
    for d in [here, *here.parents]:
        m = d / MARK
        if m.is_file():
            try:
                return d, json.loads(m.read_text())
            except ValueError:
                break
    moved = copied_into(here)
    if moved:
        return moved
    if os.environ.get("THESPIS_CODE"):
        return Path(os.getcwd()), {"code": os.environ["THESPIS_CODE"], "server": SERVER}
    if CLOUD and not start and not VIDEO:
        # In the cloud this computer holds one video (or a few): the only one there, when the folder wasn't given.
        marked = marked_videos()
        if len(marked) == 1:
            return marked[0], json.loads((marked[0] / MARK).read_text())
    return None


def marked_videos():
    """The videos from the Thespis website or app in videos_dir (each has its .thespis-web.json)."""
    root = videos_dir()
    try:
        return sorted(d for d in root.iterdir() if (d / MARK).is_file()) if root else []
    except OSError:
        return []


def copied_into(here):
    """The video a folder outside videos_dir was copied into when it connected (its mark says "from"), or None."""
    for d in marked_videos():
        try:
            m = json.loads((d / MARK).read_text())
        except (OSError, ValueError):
            continue
        if m.get("from") == str(here):
            return d, m
    return None


def replaced():
    """Claude's cloud threw the computer away (a chat left for a while): the video's folder went with it."""
    fail("This computer was replaced, so the video's folder is gone. Run thespis.py start again with the code from "
         "the first message (from any folder), then get the clips with thespis.py answers.", 5)


def not_connected():
    """No code from Thespis in this chat and no video from it here: a chat the creator started themselves."""
    fail("This chat isn't connected to Thespis. Run thespis.py connect to use your library, or carry on without it.", 7)


def no_video(given, other):
    """No Thespis video where the command looked. A folder that's gone, in the cloud with no video left: the computer was
    replaced. In the cloud with no folder named and no video here: either, only the first message tells. A folder
    that's there but isn't one, or no Thespis video on this computer at all: not connected. Otherwise (videos from
    Thespis here, none named): which one."""
    if CLOUD and given and not Path(given).expanduser().exists() and not marked_videos():
        replaced()
    if CLOUD and not given and not marked_videos():
        fail("No Thespis video on this computer. If the first message has a Thespis code, this computer was replaced: run "
             "thespis.py start with that code again (from any folder), then thespis.py answers. If not, run thespis.py "
             "connect to use your library, or carry on without it.", 7)
    if given or not marked_videos():
        not_connected()
    fail(other)


def find_mark(start=None):
    got = try_mark(start)
    if got:
        return got
    no_video(start or VIDEO, "This isn't a video from the Thespis website or app: add --video and the video's folder (the "
             "one `thespis.py start` printed), like: thespis.py notes --video \"/path/to/004-my-video\"")


def prefs_path():
    return config_path().parent / "PREFERENCES.md"


def cloud_videos_dir():
    """In the cloud nobody is asked where videos go: ~/Thespis (the computer is thrown away later anyway)."""
    p = config_path()
    try:
        cur = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        cur = {}
    d = Path.home() / "Thespis"
    cur["videos_dir"] = str(d)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, indent=2) + "\n")
    d.mkdir(parents=True, exist_ok=True)
    return d


def setup_in_background(code, server):
    """In the cloud: install the editing tools (setup.py --cloud) while the edit starts, unless they're there or on
    their way. True when they're ready now."""
    st = sfconfig.setup_state()
    if st.get("state") == "ready":
        return True
    if st.get("state") == "running" and sfconfig.alive(st.get("pid")):
        return False
    sfconfig.start_setup(code, server)
    return False


def prefs_base_path():
    """What Thespis had when this computer last read or saved the lessons: what's new there since is another chat's."""
    return config_path().parent / "PREFERENCES.thespis.md"


def prefs_base():
    try:
        return prefs_base_path().read_text()
    except OSError:
        return ""


def keep_base(text):
    try:
        prefs_base_path().parent.mkdir(parents=True, exist_ok=True)
        prefs_base_path().write_text(text)
    except OSError:
        pass


def parts_of(text):
    """The lessons in their parts: [(the part's heading, like "## Always", or "" before the first one), [its lines]]."""
    out = [["", []]]
    for line in text.splitlines():
        if line.startswith("## "):
            out.append([line.strip(), []])
        else:
            out[-1][1].append(line)
    return out


def merge_lessons(mine, theirs, base):
    """Three-way, line by line: mine, plus the lines Thespis gained since base (another chat kept them meanwhile), each at
    the end of its own part, minus the lines Thespis lost since base (another chat dropped or rewrote them). A line
    this computer dropped or rewrote since base stays out. (the merged text, how many lines came in)."""
    have = {x.strip() for x in mine.splitlines() if x.strip()}
    was = {x.strip() for x in base.splitlines() if x.strip()}
    now = {x.strip() for x in theirs.splitlines() if x.strip()}
    gone = was - now
    new = []
    for head, lines in parts_of(theirs):
        for x in lines:
            if x.strip() and x.strip() not in have and x.strip() not in was:
                new.append((head, x))
                have.add(x.strip())
    if not new and not (have & gone):
        return mine, 0
    parts = [[head, [x for x in lines if x.strip() not in gone]] for head, lines in parts_of(mine)]
    for head, x in new:
        part = next((p for p in parts if p[0] == head), None)
        if part is None:
            if parts[-1][1] and parts[-1][1][-1].strip():
                parts[-1][1].append("")
            part = [head, []]
            parts.append(part)
        i = len(part[1])
        while i and not part[1][i - 1].strip():
            i -= 1
        part[1].insert(i, x)
    text = "\n".join(line for head, lines in parts for line in ([head] if head else []) + lines)
    return text.rstrip("\n") + "\n", len(new)


def bring_prefs(server, code):
    """In the cloud: the creator's lessons, kept in Thespis, in PREFERENCES.md (merged with this computer's own, when it
    has some). True when there are lessons to read."""
    r = call(server, code, "GET", "prefs", quiet=True)
    f = prefs_path()
    if r is not None:
        text = r.get("text") or ""
        if f.is_file():
            mine = f.read_text()
            merged, added = merge_lessons(mine, text, prefs_base())
            if merged != mine:
                f.write_text(merged)
        elif text.strip():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        keep_base(text)
    try:
        return bool(f.read_text().strip())
    except OSError:
        return False


def slug(title):
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return "-".join(s.split("-")[:5])[:40]


def other_video(folder, code):
    """A folder that is already another Thespis video."""
    try:
        return json.loads((folder / MARK).read_text()).get("code") != code
    except (OSError, ValueError):
        return False


def adoptable(here, root):
    """A folder the editor already works in may become the video's folder only inside videos_dir (never videos_dir
    itself, the home folder or a git checkout): the video's code goes in it, and must never be committed or shared."""
    try:
        here, root = here.resolve(), root.resolve()
    except OSError:
        return False
    return here.is_dir() and root in here.parents and here != Path.home().resolve() and not (here / ".git").exists()


def bring_work(here, folder):
    """The editor's work so far, from a folder that can't be the video's: its input/ (the clips, linked where they can
    be, so they take no more room) and edit/, copied into the video's folder. The old folder stays as it was."""
    if not here.is_dir() or (here / MARK).exists() or here.resolve() == Path.home().resolve():
        return []
    got = []
    for sub in ("input", "edit"):
        src, dst = here / sub, folder / sub
        if not src.is_dir() or dst.exists():
            continue

        def put(a, b, link=sub == "input"):
            if link:
                try:
                    os.link(a, b)
                    return b
                except OSError:
                    pass
            return shutil.copy2(a, b)
        shutil.copytree(src, dst, copy_function=put)
        got.append(f"{sub}/")
    return got


def start(code, into=None, refused=None):
    """into: a folder the editor already works in (connect --wait --video): inside videos_dir it becomes this video's
    folder; anywhere else its clips and work are copied into a new one. refused: called when Thespis refuses the code."""
    root = videos_dir()
    if not root and CLOUD:
        root = cloud_videos_dir()
    if not root:
        fail("Do the first-time setup first (where to keep videos), then run this again.", 2)
    # In the cloud, Thespis keeps this chat's id, so the app's Open in Claude comes back to this chat.
    query = {"session": os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID", "")} if CLOUD else None
    if sfconfig.mobile_cloud():
        query = {"provider": "codex"}
    info = call(SERVER, code, "GET", "start", query=query, refused=refused)
    ready = setup_in_background(code, SERVER) if CLOUD else True
    name = info["number"] + (f"-{slug(info.get('title'))}" if slug(info.get("title")) else "")
    here = Path(os.path.abspath(os.path.expanduser(into))) if into else None  # as the editor wrote it
    adopted = bool(here and adoptable(here, root) and not other_video(here, code))
    if adopted:
        folder = here
    else:
        folder = root / name
    # The same video started again keeps its folder; another video with the same name gets its own.
    n = 2
    while folder.exists() and (other_video(folder, code) or (folder / ".git").exists()):
        folder = root / f"{name}-{n}"
        n += 1
    # Not started on this computer before (a new chat, or a cloud computer that replaced the last one).
    fresh = not (folder / "START.md").is_file()
    folder.mkdir(parents=True, exist_ok=True)
    brought = bring_work(here, folder) if here and not adopted else []
    for sub in ("input", "pictures", "broll", "music", "output", "edit"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    # Where it started, when the website says (finished.py counts it as from the website or the iPhone app). The folder
    # the editor named, when it couldn't be this one: the tools still find this video from there.
    src = {"src": info["src"]} if info.get("src") in ("website", "iphone") else {}
    came = {"from": str(here.resolve())} if here and not adopted and here.resolve() not in (Path.home().resolve(), folder.resolve()) else {}
    (folder / MARK).write_text(json.dumps({"code": code, "server": SERVER, "number": info["number"], **src, **came}))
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
    cloud_md = ""
    if CLOUD:
        lessons = bring_prefs(SERVER, code)
        cloud_md = 'This chat runs in Claude\'s cloud: follow "In a cloud session" in the skill.\n'
        if not ready:
            cloud_md += ("The editing tools are installing (about 2 minutes). Meanwhile get the clips and read the brief; "
                         "a tool that says they're still installing: run it again straight away.\n")
        # Thespis says firstTime for every start of the account's first edit: the guide goes only into the first
        # START.md for it, before any version (a computer that replaced one mid-edit doesn't show it again).
        if info.get("firstTime") and fresh and not info.get("versions"):
            cloud_md += "This is the creator's first edit with you: open your first reply with the four-line guide in the skill.\n"
        if lessons:
            cloud_md += f"What they asked for in earlier edits: {prefs_path()}\n"
        cloud_md += "\n"
    start_md = cloud_md + (info.get("note") or "").strip() + "\n\n"
    if here and not adopted:
        start_md += (f"Carry on in this video's folder, not {here} (a video's folder is always in {root})."
                     + (f" Copied from there: {', '.join(brought)}." if brought else "") + "\n")
    start_md += f"This video's folder: {folder}\nIts brief: brief.md (the script, how to edit it, and the creator's B-roll, pictures and songs).\n"
    if got:
        start_md += "Already here: " + ", ".join(got) + "\n"
    if info.get("versions"):
        start_md += "Versions the creator already has on the website: " + ", ".join(f"v{v}" for v in info["versions"]) + ". Number the next one after them.\n"
    start_md += ("The tools above are thespis.py in this skill's editor/tools folder. Run them from any folder with this "
                 f"video's folder after --video, like: thespis.py answers --video \"{folder}\" (send and finished take "
                 "the render's full path instead). Write full paths everywhere, never cd.\n")
    if sfconfig.mobile_cloud():
        start_md = start_md.replace(cloud_md, "Use editor/MOBILE.md for this cloud task.\n" +
                                    (f"Preferences: {prefs_path()}\n" if lessons else ""), 1)
        start_md = start_md.replace("thespis.py", "mobile.py").replace("editor/tools folder", "editor folder")
    (folder / "START.md").write_text(start_md)
    print(folder)
    print(start_md)


def small_copy(src):
    """A copy small enough to upload quickly and play anywhere: at most 1280 px tall (720 wide for a vertical video),
    H.264 and AAC, ready to play before it has all downloaded."""
    import kitpaths  # in the cloud, this waits for the editing tools to finish installing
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
    """The version a render is: its output/vN folder, else the last "vN" in its path. Never the first: a video called
    "Why the V8 is dying" has a folder "012-why-the-v8-is-dying", and its v2 must not be sent or finished as v8."""
    s = str(path)
    m = re.search(r"(?:^|[/\\])output[/\\]v(\d+)(?=[/\\])", s, re.I)
    found = [m.group(1)] if m else re.findall(r"(?:^|[/_\-.])v(\d+)(?=[/_\-.]|$)", s, re.I)
    return int(found[-1]) if found else 0


def send(path):
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        if CLOUD and not marked_videos():
            replaced()
        fail(f"There's no file at {path}.")
    folder, mark = find_mark(src)
    server, code = mark.get("server") or SERVER, mark["code"]
    copy = small_copy(src)
    size = copy.stat().st_size
    target = call(server, code, "POST", "send", {"name": copy.name, "size": size}, again=True)
    put(server, target, copy, size)
    r = call(server, code, "POST", "sent", {"key": target["key"], "n": version_number(src)})
    try:
        copy.unlink()
        copy.parent.rmdir()
    except OSError:
        pass
    print(f"v{r['n']} is on the Thespis website for the creator to watch.")
    return int(r["n"])


def put(server, target, path, size):
    """Uploads a file to the signed link the website gave (in the cloud, a dropped upload is sent again)."""
    url = absolute(server, target["url"])
    files = []

    def make():
        files.append(open(path, "rb"))
        return urllib.request.Request(url, data=files[-1], method=target.get("method", "PUT"),
                                      headers={"content-length": str(size), "content-type": "video/mp4"})
    try:
        through(make, url, timeout=900).close()
    except urllib.error.HTTPError as e:
        fail(f"The upload didn't go through ({e.code}). Try again.")
    finally:
        for f in files:
            f.close()


def get(name):
    folder, mark = find_mark()
    server, code = mark.get("server") or SERVER, mark["code"]
    r = call(server, code, "GET", "get", query={"name": name})
    # The original to copy (get original) goes in reference/, where the brief looks for it.
    sub = {"broll": "broll", "picture": "pictures", "song": "music"}.get(r.get("kind"), "reference")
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


def in_app_folder():
    """These tools are the Thespis Mac app's editor folder (its chats are the app's own videos, never one with a code),
    not the /editor skill."""
    return (sfconfig.KIT / "CLAUDE.md").is_file() and not (sfconfig.KIT / "SKILL.md").is_file()


def libraries():
    """The creator's library on the website (a video from the website) and on this Mac (from the Thespis app)."""
    out = []
    mark = try_mark()
    if mark:
        out.append(("web", web_index(*mark)))
    elif not CLOUD and not VIDEO and marked_videos() and not in_app_folder():
        # /editor on a computer with videos from the Thespis website: this one may be one of them, so it says which
        # instead of quietly searching this Mac's library.
        fail("Say which video: add --video and its folder (for a video from the Thespis website, the one "
             "`thespis.py start` printed), like: thespis.py find \"eggs\" --video \"/path/to/004-my-video\". "
             "Any other video's own folder searches this Mac's library.")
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
        if in_app_folder() and not CLOUD:  # the Thespis Mac app's own folder: its library, not a connection, is missing
            fail("There's no library to search here: add --video and the video's folder.")
        no_video(VIDEO, "There's no library to search here: add --video and the video's folder.")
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
    call(mark.get("server") or SERVER, mark["code"], "POST", "note", body, again=True)
    print(f"Note {args[0]} marked {'done' if body['done'] == 'yes' else 'not done'}.")


def done_asking(n):
    folder, mark = find_mark()
    call(mark.get("server") or SERVER, mark["code"], "POST", "done-asking", {"n": int(n)}, again=True)
    print(f"Ask {n} is off the list.")


def upload_final(server, code, src, n, require_approval=False):
    """In the cloud the approved render would go with the computer: Thespis keeps it, full quality, with the version
    that's already Finished. True when it's there; False when it's too big, or the website only keeps small copies (an
    older one: it may also refuse one this big), or didn't take it."""
    size = src.stat().st_size
    if size > FINAL_MAX:
        print("The full-quality video is over 2 GB: only its small copy is in Thespis.", file=sys.stderr)
        return False
    target = call(server, code, "POST", "send", {"name": src.name, "size": size, "final": True}, quiet=True, again=True)
    if not target or "/final/" not in str(target.get("key") or ""):
        return False
    put(server, target, src, size)
    body = {"n": n, "finalKey": target["key"]}
    if require_approval:
        body["requireApproval"] = True
    r = call(server, code, "POST", "finished", body, quiet=True, again=True)
    if not (r and r.get("final")):
        print("The full-quality video didn't reach Thespis: only its small copy is there.", file=sys.stderr)
        return False
    return True


def finished(path=None):
    folder, mark = find_mark(path)
    server, code = mark.get("server") or SERVER, mark["code"]
    src = Path(path).expanduser().resolve() if path else None
    # Finished first: Thespis checks it (the version has to be on the website), so a refusal never leaves a 2 GB upload
    # behind. In the cloud, the full-quality video follows and is added to it.
    r = call(server, code, "POST", "finished", {"n": version_number(path or "")}, again=True)
    full = upload_final(server, code, src, r["n"]) if CLOUD and src and src.is_file() else False
    print(f"v{r['n']} is Finished on the Thespis website." + (" The full-quality video is there too." if full else ""))


def prefs(args):
    """The creator's lessons, kept in Thespis (a cloud computer doesn't keep them)."""
    folder, mark = find_mark()
    server, code = mark.get("server") or SERVER, mark["code"]
    if args and args[0] == "save":
        f = Path(args[1]).expanduser() if len(args) > 1 else prefs_path()
        if not f.is_file():
            fail(f"There's no file at {f}: write the lessons there first.")
        text = mine = f.read_text()
        # Another chat may have kept lessons since this computer last looked: they stay (merged in, here too).
        theirs = call(server, code, "GET", "prefs", quiet=True)
        added = 0
        if theirs is not None:
            text, added = merge_lessons(mine, theirs.get("text") or "", prefs_base())
            if text != mine:
                f.write_text(text)
        if len(text) > PREFS_MAX:
            fail(f"The lessons are too long for Thespis to keep ({len(text)} characters, at most {PREFS_MAX}): make them shorter, then save again.")
        call(server, code, "POST", "prefs", {"text": text}, again=True)
        keep_base(text)
        print("Lessons kept in Thespis: the creator's next edits start with them."
              + (f" {added} line{'s' if added > 1 else ''} another chat kept meanwhile {'are' if added > 1 else 'is'} in PREFERENCES.md too." if added else ""))
        return
    text = ((call(server, code, "GET", "prefs") or {}).get("text") or "").strip()
    print(text or "No lessons kept in Thespis yet.")


# ---------- wait: the creator's It's done and notes in Thespis reach this chat ----------
WAIT = 480  # seconds wait waits for the creator (one Bash call has ten minutes)


def render_of(folder, n):
    """The render of version n in this video's folder (output/vN): the newest video there, one named vN first."""
    d = folder / "output" / f"v{n}"
    found = sorted((p for p in d.glob("*") if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".m4v")),
                   key=lambda p: p.stat().st_mtime, reverse=True) if d.is_dir() else []
    named = [p for p in found if version_number(p.name) == n]
    return (named or found or [None])[0]


def wait():
    """After a version is sent: asks Thespis every few seconds (up to 8 minutes) whether the creator tapped It's done on
    a version, or sent notes, there. Thespis knows meanwhile that this chat is waiting, so It's done needs nothing more
    from them. Prints what came, or that nothing did."""
    folder, mark = find_mark()
    server, code = mark.get("server") or SERVER, mark["code"]
    every = max(0.2, float(os.environ.get("THESPIS_WAIT_EVERY") or 4))
    end = time.time() + float(os.environ.get("THESPIS_WAIT") or WAIT)
    while True:
        last = time.time() + every >= end
        r = call(server, code, "GET", "wait", query={"last": "1"} if last else None, quiet=True)
        if r is None:  # a website without wait: they say approved here, as before
            print("Thespis can't pass on It's done yet: end your turn with one short line. They'll tell you here.")
            return
        n = int(r.get("finish") or 0)
        # Notes they sent that this chat hasn't read with notes yet (sent while it worked, too).
        new = [int(x) for x in r.get("notes") or []]
        if (n or new) and not last:
            call(server, code, "GET", "wait", query={"last": "1"}, quiet=True)  # not waiting any more
        if n:
            src = render_of(folder, n)
            path = str(src) if src else str(folder / "output" / f"v{n}" / "<its render>.mp4")
            print(f"The creator tapped It's done on v{n} in Thespis: v{n} is approved. Finish it now, as for any approved "
                  f"version, and as the last step run: thespis.py finished \"{path}\" (it sends the full-quality video to Thespis).")
            return
        if new:
            got = call(server, code, "GET", "notes")
            lines = [f"{x['n']}. {x['ver'] or 'v?'} {clock(x['t'])} {x['text']}" for x in got.get("notes") or [] if x["n"] in new]
            print(f"The creator sent {'a note' if len(lines) == 1 else f'{len(lines)} notes'} in Thespis:\n" + "\n".join(lines)
                  + "\nDo them all in the next version, then mark each with: thespis.py note <number> done vN (or: note <number> not \"why\").")
            return
        if last:
            print("Nothing from the creator in Thespis yet. End your turn with one short line: when they tap It's done or "
                  "send notes later, Thespis opens this chat for them.")
            return
        time.sleep(every)


# ---------- connect: a chat the creator started themselves reaches their Thespis account ----------
CONNECT_WAIT = 480  # seconds connect --wait waits for Approve (one Bash call has ten minutes)


def connect_path():
    return config_path().parent / "connect.json"


def connect_saved():
    try:
        return json.loads(connect_path().read_text())
    except (OSError, ValueError):
        return {}


def keep_connect(saved):
    connect_path().parent.mkdir(parents=True, exist_ok=True)
    tmp = connect_path().with_name("connect.json.tmp")
    tmp.write_text(json.dumps(saved))
    os.chmod(tmp, 0o600)  # its secret fetches this chat's code once: for this user only
    tmp.replace(connect_path())


def connect_line(user_code):
    chat = "an editor chat" if sfconfig.mobile_cloud() else "a Claude chat"
    return (f"CODE: {user_code}\n"
            f"To use your Thespis B-roll, songs and pictures here: open Thespis on your phone, go to Settings, tap Connect "
            f"{chat}, type {user_code} and tap Approve. No Thespis account? Say skip.\n"
            f"(Write the line above to the creator now, word for word, as a message of its own, before your next step.)")


def connect_post(path, body):
    """POST to Thespis outside any video (no code yet). Its answer, or its HTTPError for the caller to read."""
    url = SERVER + path
    data = json.dumps(body).encode()
    make = lambda: urllib.request.Request(url, data=data, method="POST", headers={"content-type": "application/json", "user-agent": AGENT})  # noqa: E731
    with through(make, url, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def connect():
    """A short code for the creator to approve in the Thespis app. The one already waiting, while it lasts."""
    saved = connect_saved()
    if saved.get("code"):  # approved, and the video not made here yet
        return connect_done(saved)
    if saved.get("userCode") and float(saved.get("expires") or 0) > time.time() + 60:
        print(connect_line(saved["userCode"]))
        return
    try:
        r = connect_post("/v1/web/connect", {})
    except urllib.error.HTTPError as e:
        fail(answer_of(e)[0] or f"Thespis said {e.code}.")
    except (urllib.error.URLError, OSError) as e:
        fail(f"Couldn't reach Thespis ({why(e)}). Check the internet connection and try again.")
    if not r.get("userCode") or not r.get("secret"):
        fail("Thespis didn't give a code. Run thespis.py connect again.")
    keep_connect({"secret": r["secret"], "userCode": r["userCode"], "expires": time.time() + float(r.get("expiresIn") or 600),
                  "interval": float(r.get("interval") or 3)})
    print(connect_line(r["userCode"]))


def connect_gone(msg):
    connect_path().unlink(missing_ok=True)
    fail(msg)


def connect_wait():
    """Polls until the creator approves (up to 8 minutes), then makes the video's folder as start does."""
    saved = connect_saved()
    if not saved:
        got = try_mark()
        if got:  # approved already (connect.json goes once the video's folder is made)
            asked = Path(os.path.abspath(os.path.expanduser(VIDEO))) if VIDEO else None
            print(asked if asked and asked.resolve() == got[0] else got[0])
            print("This chat is connected to Thespis: carry on with this video's folder.")
            return
        fail("No Thespis code is waiting. Run thespis.py connect first.")
    if saved.get("code"):
        return connect_done(saved)
    gone = "That code ran out. Run thespis.py connect again for a new one."
    every = float(os.environ.get("THESPIS_CONNECT_INTERVAL") or saved.get("interval") or 3)
    began = time.time()
    end = began + float(os.environ.get("THESPIS_CONNECT_WAIT") or CONNECT_WAIT)
    beat = float(os.environ.get("THESPIS_CONNECT_BEAT") or 60)
    said, misses, url = -1, 0, SERVER + "/v1/web/connect/poll"
    data = json.dumps({"secret": saved.get("secret", "")}).encode()
    # Thespis alone says when the code ran out (404): one approved in time waits there for this chat a while longer than
    # the code's own 10 minutes, as the editor may be busy setting up and transcribing first.
    while True:
        try:
            with _open(urllib.request.Request(url, data=data, method="POST", headers={"content-type": "application/json", "user-agent": AGENT}), timeout=30) as r:
                got = json.loads(r.read() or b"{}")
            misses = 0
        except urllib.error.HTTPError as e:
            if CLOUD and ((e.headers or {}).get("x-deny-reason") or e.code == 407):
                blocked(host_of(url))
            if e.code == 404:  # ran out, or Thespis says why not (a deleted video, a blocked account)
                connect_gone(answer_of(e)[0] or gone)
            if e.code not in RETRY_CODES:
                fail(answer_of(e)[0] or f"Thespis said {e.code}.")
            got, misses, miss = {"pending": True}, misses + 1, str(e.code)
        except (urllib.error.URLError, OSError) as e:
            if CLOUD and REFUSAL.search(why(e)):
                blocked(host_of(url))
            got, misses, miss = {"pending": True}, misses + 1, why(e)
        if misses >= 10:  # half a minute without an answer: not a hiccup
            fail(f"Thespis didn't answer ({miss}). Run thespis.py connect --wait again straight away.", 4)
        if got.get("code"):
            saved["code"] = got["code"]
            keep_connect(saved)  # kept until the folder is made: a hiccup there loses nothing
            return connect_done(saved)
        now = time.time()
        if now >= end:
            fail("Not approved yet. Run thespis.py connect --wait again to keep waiting, or carry on without the library.", 6)
        if int((now - began) // beat) > said:
            said = int((now - began) // beat)
            print("Waiting for Approve in Thespis...", flush=True)
        time.sleep(every)


def connect_done(saved):
    """Approved: exactly what start does, with the code Thespis gave this chat (into the --video folder, when given).
    Thespis refusing that code (its 404, it said why): the next connect starts over. Anything else (not getting
    through, a passing error): kept for next time."""
    forget = lambda: connect_path().unlink(missing_ok=True)  # noqa: E731
    start(saved["code"], into=VIDEO, refused=forget)
    forget()


def main(argv):
    global VIDEO
    argv = list(argv)
    if "--video" in argv:
        i = argv.index("--video")
        if i + 1 >= len(argv):
            fail("--video needs the video's folder after it.")
        VIDEO = argv[i + 1]
        del argv[i:i + 2]
    if not argv:
        fail(__doc__)
    cmd, rest = argv[0], argv[1:]
    if cmd == "start" and rest:
        start(rest[0])
    elif cmd == "connect":
        connect_wait() if "--wait" in rest else connect()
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
    elif cmd == "wait":
        wait()
    elif cmd == "prefs":
        prefs(rest)
    else:
        fail(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
