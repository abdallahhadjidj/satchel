"""In-process gallery-dl setup, retry policy and scrape errors."""

import random
import re
import time

from gallery_dl import config, extractor

from .config import (
    BULK_PACE,
    BULK_WAIT_429,
    COOKIES,
    PACE,
    RETRY_BASE,
    TRANSIENT_RETRIES,
    UPSTREAM_TIMEOUT,
    WAIT_429,
)
from .helpers import log
from .state import GDL_LOCK


class PrivateProfile(Exception):
    """The account is private and the platform gave no profile data for it."""


class NotFound(Exception):
    """The platform says that there is no such account."""


class PostGone(NotFound):
    """The platform says that this post doesn't exist (any more)."""


class ScrapeError(Exception):
    def __init__(self, reason, message, status):
        super().__init__(message)
        self.reason, self.message, self.status = reason, message, status


class ListingAborted(Exception):
    """Raised inside the listing thread to stop it (lister replaced or idle)."""


def said(exc):
    """What an error says, in lower case, for looking for words in it. Without the address that was asked for:
    a "429" or "login" in there is part of a post's id or somebody's name."""
    return re.sub(r"https?://\S+|(?<=with url: )\S+", "", f"{type(exc).__name__} {exc}").lower()


def is_transient_error(exc):
    """True for network timeouts, resets, 429, or 5xx errors worth retrying."""
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    msg = said(exc)
    if any(tok in msg for tok in ("404", "not found", "private", "403", "forbidden")):
        return False
    return any(tok in msg for tok in (
        "timeout", "timed out", "connection", "reset", "temporar",
        "502", "503", "504", "500", "429", "rate limit", "bad gateway",
        "eof", "broken pipe", "ssl", "proxy",
    ))


def with_retry(fn, label, retries=TRANSIENT_RETRIES):
    last = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except (NotFound, PrivateProfile, ScrapeError):
            raise
        except Exception as exc:
            last = exc
            if attempt >= retries or not is_transient_error(exc):
                raise
            delay = RETRY_BASE * (2 ** attempt) + random.uniform(0.05, 0.35)
            log.info("retry %d/%d for %s after %.2fs (%s)",
                            attempt + 1, retries, label, delay, exc)
            time.sleep(delay)
    raise last


def gdl(platform, url, bulk=lambda: False):
    """Initialised in-process gallery-dl extractor.

    `bulk` tells, before each request, whether this is a long unattended job.
    Only config mutation + extractor lookup hold GDL_LOCK; network init runs concurrently.
    """
    with GDL_LOCK:
        t = ("extractor", platform)
        config.set(t, "cookies", COOKIES[platform])
        config.set(t, "sleep-request", BULK_PACE[platform])
        # Defaults (30s x 5 attempts) kept requests hanging for minutes.
        config.set(t, "timeout", UPSTREAM_TIMEOUT)
        config.set(t, "retries", 1)
        if platform == "instagram":
            # Search results can contain only an account ID. Try the profile
            # info API first so the profile card gets counts and biography.
            config.set(t, "user-strategy", ("info", "search", "web"))
            # Instagram's profile record contains signed CDN URLs. Keep user
            # records in memory so refreshes can invalidate them without stale
            # persistent gallery-dl cache entries getting reused.
            config.set(t, "user-cache", "memory")
            # Include background audio tracks attached to photo carousels.
            config.set(t, "audio", True)
        ex = extractor.find(url)
        if ex is None:
            raise RuntimeError(f"gallery-dl does not recognise URL: {url}")
    if not hasattr(ex.log, "traceback"):        # gallery-dl's own program adds it; without it, errors hide behind another
        ex.log.traceback = lambda exc: ex.log.debug("", exc_info=exc)
    ex.initialize()
    ex._interval_request = lambda: random.uniform(*(BULK_PACE if bulk() else PACE)[platform])
    ex._interval_429 = lambda _tries: BULK_WAIT_429 if bulk() else WAIT_429
    return ex


def follow_cursor(ex, lister):
    """Begin a listing where `lister` wants to, and tell it when a page is done and where the next one begins."""
    request, keep = ex.request, getattr(ex, "_update_cursor", None)

    def paged(*args, **kwargs):
        lister.settle()
        return request(*args, **kwargs)

    def next_cursor(cursor):
        if cursor:
            lister.cursors.append((len(lister.metas), cursor))
        return keep(cursor)

    ex.request = paged
    if lister.start:
        ex._init_cursor = lambda: lister.start
    if keep:
        ex._update_cursor = next_cursor
