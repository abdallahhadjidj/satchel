"""What an app around Satchel calls: start the server for its window, keep sign-ins, update gallery-dl.

Import this module first. The rest of the package reads its data folder from the environment, which
start() sets.
"""

import hashlib
import importlib
import io
import json
import os
import re
import shutil
import socket
import sys
import threading
import zipfile
from pathlib import Path

# Fixed, because the window keeps history, pins and "saved" marks per address.
PORT = 47653
PYPI = "https://pypi.org/pypi/gallery-dl/json"
MAX_WHEEL = 20_000_000
RELEASE = "https://api.github.com/repos/abdallahhadjidj/satchel/releases/latest"
DOWNLOADS = "https://github.com/abdallahhadjidj/satchel/releases/download/"
APP_FILE = "satchel-setup.exe" if sys.platform == "win32" else "satchel.apk"        # the systems that don't update it themselves
MAX_APP = 300_000_000

_started = None
_updates = None          # folder holding a newer gallery-dl than the bundled one


# ---------------------------------------------------------------- server

def _listen():
    """A socket only this device can reach, on the usual port when it is free."""
    for port in (PORT, 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows, SO_REUSEADDR would let another program listen on this port, too.
        option = getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR)
        sock.setsockopt(socket.SOL_SOCKET, option, 1)
        try:
            sock.bind(("127.0.0.1", port))
            sock.listen(64)
            return sock
        except OSError:
            sock.close()
            if port == 0:
                raise


def prepare(files_dir):
    """Set the data folder and use the newest gallery-dl. Needed before anything else is imported."""
    global _updates
    os.environ["SATCHEL_DATA_DIR"] = str(Path(files_dir) / "data")
    _updates = Path(files_dir) / "gallery-dl"
    _use_newest_downloader()


def start(files_dir, device="phone", version=""):
    """Start the server once. Returns [address, session cookie]. `device` is the word the pages use, and
    `version` is the app's own, for apps that the system doesn't update.

    Other apps can reach 127.0.0.1 too, so the server answers only requests with this cookie,
    which is made anew for each launch.
    """
    global _started
    if _started:
        return _started
    prepare(files_dir)
    if device == "phone":               # 1.13 had another name for the library
        for end in ("", "-wal", "-shm"):
            old, new = (Path(files_dir) / "data" / f"{name}.db{end}" for name in ("people", "library"))
            if old.exists() and not new.exists():
                old.rename(new)

    from werkzeug.serving import make_server

    from .app import app
    from .archive import prune_loop
    from .reader import Reader
    from .security import session_cookie
    app.config.update(DEVICE=device, VERSION=version, READER=Reader())
    app.config["READER"].start()
    sock = _listen()
    port = sock.getsockname()[1]
    server = make_server("127.0.0.1", port, app, threaded=True, fd=sock.detach())
    threading.Thread(target=server.serve_forever, name="satchel-server", daemon=True).start()
    threading.Thread(target=prune_loop, daemon=True).start()

    _started = [f"http://127.0.0.1:{port}", session_cookie(app)]
    return _started


# ---------------------------------------------------------------- sign-ins

def _keep_session(platform, lines):
    from . import state
    from .config import COOKIES
    path = Path(COOKIES[platform])
    if lines:
        tmp = Path(f"{path}.tmp")
        tmp.write_text("# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(path)
    else:
        path.unlink(missing_ok=True)
    # Forget everything that was read with the previous session.
    with state.LISTERS_LOCK:
        for lister in state.LISTERS.values():
            lister.cancel()
        state.LISTERS.clear()
    for cache in (state.PROFILE_CACHE, state.POSTS_CACHE, state.STORIES_CACHE, state.HIGHLIGHTS_CACHE,
                  state.TIKTOK_PAGES, state.DIRECT_MEDIA, state.DIRECT_AUDIO, state.AUDIO_META, state.AVATARS):
        cache.clear()


def import_cookies(text):
    """Keep the platforms found in a cookies.txt export. Returns their names, comma-separated."""
    from .config import COOKIES, PLATFORMS
    found = []
    for platform in COOKIES:
        sites = "|".join(map(re.escape, PLATFORMS[platform]["sites"]))
        host = re.compile(rf"(#HttpOnly_)?(.*\.)?({sites})")
        lines = [line for line in text.splitlines()
                 if len(line.split("\t")) == 7 and host.fullmatch(line.split("\t")[0])]
        if lines:
            _keep_session(platform, lines)
            found.append(PLATFORMS[platform]["name"])
    return ", ".join(found)


def save_session(platform, header):
    """Keep the cookies of a finished sign-in, given as a Cookie header."""
    from .config import PLATFORMS
    lines = []
    for pair in header.split(";"):
        name, _, value = pair.strip().partition("=")
        if name and not re.search(r"[\t\r\n]", pair):
            lines.append("\t".join((f".{PLATFORMS[platform]['sites'][0]}", "TRUE", "/", "TRUE", "0", name, value)))
    _keep_session(platform, lines)


def sign_out(platform):
    _keep_session(platform, [])


# ---------------------------------------------------------------- data exports

def read_export(paths):
    """Read data exports for the library page. Returns JSON: what was found, or an `error` to show."""
    from . import exports
    try:
        return json.dumps(exports.stage([str(path) for path in paths]))
    except exports.Unreadable as exc:
        return json.dumps({"error": str(exc)})


# ---------------------------------------------------------------- downloader updates

def _version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4])


def _forget_downloader():
    for name in [name for name in sys.modules if name.partition(".")[0] == "gallery_dl"]:
        del sys.modules[name]
    importlib.invalidate_caches()


def _use_newest_downloader():
    """Load the updated gallery-dl if there is one that works; otherwise the bundled one."""
    folders = sorted((p for p in _updates.glob("*") if p.is_dir()), key=lambda p: _version(p.name)) \
        if _updates.is_dir() else []
    if not folders:
        return
    from gallery_dl.version import __version__ as bundled
    newest = folders.pop()
    try:
        if _version(newest.name) <= _version(bundled):
            raise ImportError("the app came with a newer one")
        _forget_downloader()
        sys.path.insert(0, str(newest))
        from gallery_dl import extractor

        from .config import PLATFORMS
        for site in PLATFORMS.values():
            if extractor.find(site["post"].format(user="a", id="1" * 12, type="video")) is None:
                raise ImportError("a platform is missing")
    except Exception as exc:
        print(f"not using gallery-dl {newest.name}: {exc}")
        if str(newest) in sys.path:
            sys.path.remove(str(newest))
        _forget_downloader()
        folders.append(newest)
    for old in folders:
        shutil.rmtree(old, ignore_errors=True)


def update_downloader():
    """Fetch the newest gallery-dl from PyPI for the next start. Returns what happened."""
    import requests
    from gallery_dl.version import __version__ as current

    release = requests.get(PYPI, timeout=20)
    release.raise_for_status()
    release = release.json()
    latest = release["info"]["version"]
    if not re.fullmatch(r"[\d.]+", latest) or _version(latest) <= _version(current):
        return f"gallery-dl {current} is already the newest version."
    target = _updates / latest
    if not target.is_dir():
        wheel = next(u for u in release["urls"] if u["packagetype"] == "bdist_wheel")
        if not wheel["url"].startswith("https://files.pythonhosted.org/") or wheel["size"] > MAX_WHEEL:
            raise ValueError("The update looks wrong, so it wasn't installed.")
        body = requests.get(wheel["url"], timeout=60).content
        if hashlib.sha256(body).hexdigest() != wheel["digests"]["sha256"]:
            raise ValueError("The update arrived damaged, so it wasn't installed.")
        part = _updates / f"{latest}.part"
        shutil.rmtree(part, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            archive.extractall(part, [n for n in archive.namelist() if n.startswith("gallery_dl/")])
        part.replace(target)
    return f"gallery-dl {latest} is ready. Close Satchel and open it again to use it."


# ---------------------------------------------------------------- newer versions of the app

def _find_newer_app():
    """Look for a newer app on GitHub, for the notice on the Accounts page. Returns whether there is one."""
    import requests

    from .app import app
    found = requests.get(RELEASE, timeout=20)
    if found.status_code == 404:                # nothing released yet
        return False
    found.raise_for_status()
    found = found.json()
    version = str(found["tag_name"]).removeprefix("v")
    file = next((a for a in found["assets"] if a["name"] == APP_FILE), {})
    url = file.get("browser_download_url", "")
    if not re.fullmatch(r"\d+(\.\d+)+", version) or not url.startswith(DOWNLOADS) or _version(version) <= _version(app.config["VERSION"]):
        app.config["NEWER"] = None
        return False
    app.config["NEWER"] = {"version": version, "url": url, "digest": file.get("digest") or ""}
    return True


def fetch_newer_app(folder):
    """Download the installer that the notice is about into `folder`, and check it. Returns its path."""
    import requests

    from .app import app
    newer = app.config.get("NEWER")
    if not newer or not re.fullmatch(r"sha256:[0-9a-f]{64}", newer["digest"]):
        raise ValueError("there is nothing to check the update against")
    folder = Path(folder)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    target, got, size = folder / APP_FILE, hashlib.sha256(), 0
    with requests.get(newer["url"], timeout=60, stream=True) as answer, target.open("wb") as out:
        answer.raise_for_status()
        for chunk in answer.iter_content(256 * 1024):
            size += len(chunk)
            if size > MAX_APP:
                raise ValueError("the update is too large")
            got.update(chunk)
            out.write(chunk)
    if f"sha256:{got.hexdigest()}" != newer["digest"]:
        target.unlink()
        raise ValueError("the update arrived damaged")
    return target


def check_updates():
    """For the Update button on Android and Windows: a newer app, and a newer gallery-dl. Returns what to say."""
    said, failed = [], 0
    try:
        if not _find_newer_app():
            said.append("This is the newest Satchel.")
    except Exception:
        failed += 1
        said.append("Couldn't check for a newer Satchel.")
    try:
        said.append(update_downloader())
    except Exception:
        failed += 1
        said.append("Couldn't check for a newer gallery-dl.")
    if failed == 2:
        raise ConnectionError("nothing could be checked")
    return " ".join(said)
