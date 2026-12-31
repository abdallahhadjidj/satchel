"""Media streaming, downloads for ZIP jobs, and post payloads."""

import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

from .config import (
    FILE_RE,
    IMAGE_EXT,
    MAX_MEDIA_FILE_BYTES,
    MAX_USER_MEDIA_BYTES,
    MEDIA_HOSTS,
    PARALLEL_DOWNLOADS,
    PLATFORMS,
    VIDEO_EXT,
)
from .helpers import directory_size, log, section_dir, timed, to_int
from .listing import list_page
from .resolve import resolve_media
from .state import COVERS, DIRECT_AUDIO, DIRECT_MEDIA, user_lock


def allowed(u):
    p = urlparse(u)
    h = p.hostname or ""
    return p.scheme in ("http", "https") and any(
        h == d or h.endswith("." + d) for d in MEDIA_HOSTS
    )


BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")
_THREAD_LOCAL = threading.local()
_HOST_COOKIE_PREF = {}       # hostname -> bool (remember whether CDN expects cookies)
_HOST_COOKIE_LOCK = threading.Lock()


def _http_session():
    """Reuse one session per thread for TCP/TLS keep-alive across stream fetches."""
    sess = getattr(_THREAD_LOCAL, "http_session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers["User-Agent"] = BROWSER_UA
        _THREAD_LOCAL.http_session = sess
    return sess


def fetch_media(session, u, send_cookies=True, range_header=None):
    """GET through a browser-like handshake, reusing keep-alive connections."""
    host = urlparse(u).hostname or ""
    owner = next((name for name, p in PLATFORMS.items() if any(host == d or host.endswith("." + d) for d in p["media"])), "tiktok")
    home = PLATFORMS[owner]["home"]
    headers = {"Referer": f"{home}/"}
    if owner == "instagram":
        headers["Origin"] = home
    if range_header:
        headers["Range"] = range_header
    if send_cookies and session is not None:
        try:
            cookie = session.prepare_request(requests.Request("GET", u)).headers.get("Cookie")
            if cookie:
                headers["Cookie"] = cookie
        except Exception as exc:
            log.info("cookies not attached type=%s", type(exc).__name__)
    proxies = (session.proxies or None) if session is not None else None
    return _http_session().get(u, headers=headers, proxies=proxies, stream=True, timeout=(5, 15))


def open_media_stream(session, url, range_header=None):
    """Open an upstream streaming response for an allowed CDN URL, remembering cookie preference."""
    if not allowed(url):
        log.warning("blocked disallowed stream host: %s", urlparse(url).hostname)
        return None
    host = urlparse(url).hostname or ""
    with _HOST_COOKIE_LOCK:
        prefer_cookies = _HOST_COOKIE_PREF.get(host)
    if prefer_cookies is None or prefer_cookies:
        order = (True, False) if session is not None else (False,)
    else:
        order = (False, True) if session is not None else (False,)

    last = None
    for idx, send_cookies in enumerate(order):
        try:
            r = fetch_media(session, url, send_cookies=send_cookies, range_header=range_header)
        except Exception as exc:
            log.info("stream open error host=%s type=%s", host, type(exc).__name__)
            continue
        if r.status_code in (401, 403) and idx == 0 and len(order) > 1:
            r.close()
            last = r
            continue
        if r.status_code < 400 and host:
            with _HOST_COOKIE_LOCK:
                if len(_HOST_COOKIE_PREF) < 512:
                    _HOST_COOKIE_PREF[host] = send_cookies
        return r
    return last


# ----------------------------------------------------------- downloads for ZIP jobs

class _Stop(Exception):
    """The job was cancelled, or the account's storage is used up."""


def scan(dest):
    """{post id: [(num, filename, 'image'|'video'), ...]} for what is on disk."""
    found = {}
    for path in dest.iterdir() if dest.is_dir() else ():
        m = FILE_RE.match(path.name)
        ext = m.group(3).lower() if m else ""
        kind = "video" if ext in VIDEO_EXT else "image" if ext in IMAGE_EXT else None
        if kind and path.stat().st_size:
            found.setdefault(m.group(1), []).append((int(m.group(2)), path.name, kind))
    for files in found.values():
        files.sort()
    return found


def _save(session, url, path, check):
    """Download one URL to `path`. Returns the HTTP status, or 0 when nothing was saved."""
    upstream = open_media_stream(session, url)
    if upstream is None:
        return 0
    part = path.with_name(f"{path.name}.part")
    size = 0
    try:
        if upstream.status_code >= 400:
            return upstream.status_code
        with part.open("wb") as out:
            for chunk in upstream.iter_content(256 * 1024):
                check(len(chunk))
                size += len(chunk)
                if size > MAX_MEDIA_FILE_BYTES:
                    log.warning("skipped a file over the size limit name=%s", path.name)
                    return 0
                out.write(chunk)
        expected = to_int(upstream.headers.get("Content-Length"))
        if not size or (expected and not upstream.headers.get("Content-Encoding") and size != expected):
            return 0
        part.replace(path)
        return upstream.status_code
    finally:
        upstream.close()
        part.unlink(missing_ok=True)


def _save_post(platform, key, kind, meta, dest, found, check):
    """Download every file of one post, reading the post again if its links have expired."""
    pid = meta["id"]
    for retry in (False, True):
        session, items = found
        statuses = []
        for idx, item in enumerate(items, 1):
            path = dest / f"{pid}.{idx:02d}.{item['ext']}"
            if not path.exists():
                try:
                    statuses.append(_save(session, item["url"], path, check))
                except (requests.RequestException, OSError) as exc:
                    log.info("download interrupted post=%s type=%s", pid, type(exc).__name__)
                    statuses.append(0)
        if retry or all(200 <= status < 300 for status in statuses):
            return
        found = resolve_media(platform, key, kind, pid, t=meta.get("hint"), direct_url=meta["url"],
                              force=True, bulk=True)


def ensure(platform, user, kind, metas, progress=None, cancel_check=None):
    """Download whatever of `metas` is missing and return what is on disk (used by ZIP jobs).

    Posts are looked up one after another, at the careful pace; their files come from the
    platforms' media servers, a few at a time.
    """
    key = user.lower()
    dest = section_dir(platform, key, kind)
    with user_lock(platform, key):
        have = scan(dest)
        missing = [m for m in metas if m["id"] not in have]
        if not missing:
            return have
        dest.mkdir(parents=True, exist_ok=True)
        budget = MAX_USER_MEDIA_BYTES - directory_size(dest.parent)
        lock, full = threading.Lock(), threading.Event()
        done = len(metas) - len(missing)

        def check(size=0):
            nonlocal budget
            with lock:
                budget -= size
                if budget <= 0:
                    full.set()
            if full.is_set() or (cancel_check and cancel_check()):
                raise _Stop

        def work(meta, found):
            nonlocal done
            try:
                check()
                _save_post(platform, key, kind, meta, dest, found, check)
            except _Stop:
                return
            except Exception as exc:
                log.warning("download failed %s:%s:%s: %s", platform, key, meta["id"], exc)
            with lock:
                done += 1
                if progress:
                    progress(done)

        with timed(f"download {platform}/{kind} x{len(missing)}"), \
             ThreadPoolExecutor(PARALLEL_DOWNLOADS) as pool:
            for meta in missing:
                try:
                    check()
                    found = resolve_media(platform, key, kind, meta["id"], t=meta.get("hint"),
                                          direct_url=meta["url"], bulk=True)
                except _Stop:
                    break
                except Exception as exc:
                    log.warning("%s resolve failed %s:%s: %s", platform, key, meta["id"], exc)
                    found = (None, [])
                pool.submit(work, meta, found)
        if full.is_set():
            log.warning("stopped at the storage limit for one account platform=%s section=%s", platform, kind)
        return scan(dest)


def _post_type(media):
    kinds = {x["kind"] for x in media}
    return "mixed" if len(kinds) > 1 else ("photo" if "image" in kinds else "video") if kinds else None


def media_list(platform, key, kind, files):
    media = [
        {"kind": k, "src": f"/files/{platform}/{key}/{kind}/{name}", "name": name}
        for _, name, k in files
    ]
    return media, _post_type(media)


def stream_media_list(platform, key, kind, pid, items):
    media = [
        {
            "kind": item["kind"],
            "src": f"/stream/{platform}/{key}/{kind}/{pid}/{idx}",
            "name": item["name"],
        }
        for idx, item in enumerate(items)
    ]
    if kind == "highlights":            # a collection of stories, each from another day
        for shown, item in zip(media, items, strict=True):
            shown["date"] = item.get("date")
    return media, _post_type(media)


def build_posts(platform, whose, kind, metas, have=None):
    out = []
    for m in metas:
        pid = m["id"]
        key = m.get("user") or whose            # the posts of a hashtag have one each
        if have is not None:
            media, ptype = media_list(platform, key, kind, have.get(pid, []))
        else:
            cached_direct = DIRECT_MEDIA.get((platform, key, kind, pid))
            if cached_direct and cached_direct[1]:
                media, ptype = stream_media_list(platform, key, kind, pid, cached_direct[1])
            else:
                media, ptype = [], None
        has_thumb = (platform, key, pid) in COVERS
        post_type = ptype or m["hint"]
        has_audio = post_type != "video" and (platform, key, kind, pid) in DIRECT_AUDIO
        entry = {
            "id": pid,
            "date": m["date"],
            "description": m["description"],
            "stats": m["stats"],
            "url": m["url"],
            "type": post_type,
            "thumb": f"/files/{platform}/{key}/thumbs/{pid}.jpg" if has_thumb else None,
            "total": m.get("total"),
            "pinned": bool(m.get("pinned")),
            "media": media,
            "complete": True,
        }
        # Omit empty/null optional keys to shrink listing JSON payloads.
        for opt in ("views", "duration", "width", "height", "hashtags", "tagged_users", "location", "user"):
            val = m.get(opt)
            if val is not None and val != []:
                entry[opt] = val
        if post_type != "video" and m.get("music"):
            entry["music"] = m["music"]
        if has_audio:
            entry["audio"] = f"/audio/{platform}/{key}/{kind}/{pid}"
        out.append(entry)
    return out


def page_posts(platform, user, kind, offset, count, fresh=False):
    key = user.lower()
    page, more, _lister = list_page(platform, user, kind, offset, count, fresh)
    return build_posts(platform, key, kind, page), more
