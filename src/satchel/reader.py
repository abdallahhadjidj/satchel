"""Reads the links that were added to the library: what their posts say, and whether they are still online."""

import threading
import time

from . import library, store
from .config import BULK_PACE, PLATFORMS
from .gdl import NotFound, PostGone, PrivateProfile, ScrapeError, said
from .helpers import log
from .resolve import resolve_media
from .state import POST_FACTS

LOOK_EVERY = 600                # seconds


class Stop(Exception):
    """Reading can't go on now. `reason`: rate, signin, gone, private, offline or other."""

    def __init__(self, reason, message=""):
        super().__init__(message)
        self.reason, self.message = reason, message


def explain(platform, exc):
    """What an error from a platform means, as a Stop."""
    name = PLATFORMS[platform]["name"]
    if isinstance(exc, Stop):
        return exc
    text = said(exc)
    if isinstance(exc, ScrapeError) and exc.reason == "auth_expired":
        return Stop("signin", exc.message)
    if isinstance(exc, PrivateProfile):
        return Stop("private", "This account is private.")
    if any(word in text for word in ("429", "rate limit", "too many", "wait a few minutes")):
        return Stop("rate", f"{name} asked for a break.")
    if any(word in text for word in ("resolve", "connection", "timeout", "timed out", "unreachable", "network")):
        return Stop("offline", f"Couldn't reach {name}.")
    if any(word in text for word in ("login", "challenge", "checkpoint", "401", "authoriz", "authentic", "consent")):
        return Stop("signin", f"{name} wants a new sign-in. Import fresh cookies in Accounts.")
    if isinstance(exc, NotFound) or "notfound" in text or "not found" in text:
        return Stop("gone", "This account doesn't exist any more, or has a new name.")
    return Stop("other", f"{name} stopped before the end of the list. Satchel goes on at the next check.")
    return Stop("other", f"{name} didn't answer as expected.")


def look_up(platform, key, post):
    """Whether a post is still online; None when that can't be said. Raises the Stops that concern everything."""
    try:
        _session, items = resolve_media(platform, key, "posts", post["pid"], t=post.get("hint"), direct_url=post["url"],
                                        force=True, bulk=True)
    except PostGone:
        return False
    except Exception as exc:
        stop = explain(platform, exc)
        if stop.reason in ("rate", "offline", "signin"):
            raise stop from exc
        return None
    return True if items else None


def read_link(row):
    """Find out what the post behind a link in the library says, and keep a small picture of it. Its files stay online."""
    if row["pid"].startswith("~"):
        row = library.follow_short_link(row)
        if row is None:
            return
    platform, pid = row["platform"], row["pid"]
    session, items = resolve_media(platform, "_link", "posts", pid, direct_url=row["url"], bulk=True)
    facts = POST_FACTS.get((platform, pid))
    if not items or not facts or not facts["user"]:
        library.link_failed(row, "This post couldn't be read.")
        return
    kinds = {item["kind"] for item in items}
    cover = facts.get("cover") or next((item["url"] for item in items if item["kind"] == "image"), None)
    if cover:
        library.keep_picture(platform, pid, session, cover)
    library.link_read(row, facts, "mixed" if len(kinds) > 1 else "video" if "video" in kinds else "photo", len(items))


def read_links(tell, offline):
    """Read the links that were added to the library."""
    while row := library.next_link(skip=offline):
        platform = row["platform"]
        tell()
        try:
            read_link(row)
        except Exception as exc:
            stop = explain(platform, exc)
            if stop.reason == "offline":
                offline.add(platform)
            elif stop.reason in ("rate", "signin"):
                store.rest(platform, PLATFORMS[platform]["rest"], stop.message)
            else:
                log.info("link not read platform=%s type=%s", platform, type(exc).__name__)
                gone = isinstance(exc, PostGone)
                library.link_failed(row, "It was deleted." if gone else "This account is private." if stop.reason == "private"
                                    else "This post couldn't be read.", final=gone or stop.reason == "private", gone=gone)
        time.sleep(BULK_PACE[platform][0])


def look_at_links(offline):
    """See whether some of the posts in the library are still online."""
    for row in library.to_look_up(20):
        platform = row["platform"]
        if platform in offline or store.rest_until(platform) > time.time():
            continue
        try:
            there = look_up(platform, "_link", row)
        except Stop as stop:
            if stop.reason == "offline":
                offline.add(platform)
            else:
                store.rest(platform, PLATFORMS[platform]["rest"], stop.message)
            continue
        library.looked_at(row["id"], there)
        time.sleep(BULK_PACE[platform][0])


class Reader:
    """Does that in the background while the app is open."""

    def __init__(self):
        self.lock, self.running, self.asked = threading.Lock(), False, False

    def start(self):
        """Look for links now and every ten minutes: some may be left from last time, or wait for a platform's break to end."""
        def look():
            while True:
                self.wake()
                time.sleep(LOOK_EVERY)
        threading.Thread(target=look, name="satchel-links", daemon=True).start()

    def wake(self):
        """Read what waits, in the background. Asked again meanwhile, it looks once more at the end."""
        with self.lock:
            self.asked = True
            if self.running:
                return
            self.running = True
        threading.Thread(target=self._run, name="satchel-reader", daemon=True).start()

    def _run(self):
        while True:
            with self.lock:
                if not self.asked:
                    self.running = False
                    return
                self.asked = False
            offline = set()
            try:
                read_links(lambda: store.note("run", {"account": None, "saved": 0, "at": time.time()}), offline)
                look_at_links(offline)
            except Exception:
                log.warning("reading links failed", exc_info=True)
            finally:
                store.note("run")
