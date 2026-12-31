"""Resumable profile listings shared between requests."""

import threading
import time

from . import platforms
from .config import LISTER_IDLE, MIN_PAGE
from .gdl import ListingAborted
from .helpers import log
from .state import COVERS, LISTERS, LISTERS_LOCK, remember


class Lister:
    """
    One user's listing, read by a background thread and handed out page by page.

    The thread keeps reading only while fewer posts are known than were asked for, so a
    profile with 300 posts costs two or three page requests until someone asks for more.
    """

    def __init__(self, platform, user, kind, bulk=False, start=None):
        self.platform, self.user, self.kind = platform, user, kind
        self.key = user.lower()
        self.cond = threading.Condition()
        self.metas, self.done, self.error = [], False, None
        self.want, self.cancelled = 0, False
        self.aborted = False        # it stopped because nobody asked for more, not because the list ended
        self.settled = 0            # posts that were complete when the next page was requested
        self.bulk = bulk            # reading a whole profile, for a ZIP
        self.start = start          # where it `resumes`: the cursor of the page to begin with
        self.cursors = []           # where it `resumes`: (posts known, cursor of the page after them)
        self.problem = None         # why a listing that ended isn't the whole one
        self.session = None
        self.last = time.time()
        threading.Thread(target=self._run, daemon=True).start()

    # -- called from the listing thread
    def emit(self, meta):
        with self.cond:
            self.metas.append(meta)
            if meta.get("cover"):
                remember(COVERS, (self.platform, meta.get("user") or self.key, meta["id"]),
                         (meta["cover"], self.session), 20000)
            self.cond.notify_all()

    def settle(self):
        """Everything known so far is final; more is about to be requested."""
        with self.cond:
            self.settled = len(self.metas)
            self.cond.notify_all()

    def wait_turn(self):
        with self.cond:
            while len(self.metas) >= self.want:
                if self.cancelled or time.time() - self.last > LISTER_IDLE:
                    raise ListingAborted()
                self.cond.wait(timeout=5)
            if self.cancelled:
                raise ListingAborted()

    def _run(self):
        try:
            platforms.of(self.platform).listing(self.user, self.kind, self)
        except ListingAborted as exc:
            with self.cond:
                self.aborted, self.problem = True, exc
        except Exception as exc:
            if not self.metas:
                log.warning("listing %s:%s:%s failed: %s",
                                   self.platform, self.user, self.kind, exc)
            else:
                log.info("listing ended after %d posts: %s", len(self.metas), exc)
            with self.cond:
                self.error = self.problem = exc
        finally:
            with self.cond:
                self.done = True
                self.cond.notify_all()

    # -- called from request threads
    def cancel(self):
        with self.cond:
            self.cancelled = True
            self.cond.notify_all()

    def take(self, upto, timeout=30, patience=None, enough=None):
        """Wait until `upto` posts are known, the listing ended, or time ran out.

        With `enough`, that many finished posts will do: they can be shown at once
        while the thread goes on reading up to `upto`.

        With `patience`, settle for what is there once nothing new arrived for that many
        seconds: a rate-limited platform should not hide posts that are already loaded.
        """
        now = time.monotonic()
        deadline = now + timeout
        known, quiet_since = 0, now
        with self.cond:
            self.last = time.time()
            self.want = max(self.want, upto)
            self.cond.notify_all()
            while len(self.metas) < upto and not self.done:
                if enough is not None and self.settled >= enough:
                    break
                now = time.monotonic()
                if len(self.metas) != known:
                    known, quiet_since = len(self.metas), now
                if known and patience is not None and now - quiet_since >= patience:
                    break
                if now >= deadline:
                    if not self.metas:
                        self.cancelled = True
                        self.cond.notify_all()
                        raise TimeoutError(f"listing {self.platform}:{self.user}:{self.kind} timed out")
                    break
                self.cond.wait(timeout=min(1, deadline - now))
            if not self.metas and self.error:
                raise self.error
            return self.metas


def get_lister(platform, user, kind, fresh=False):
    k = (platform, user.lower(), kind)
    with LISTERS_LOCK:
        lister = LISTERS.get(k)
        if fresh or lister is None or lister.aborted:
            if lister is not None:
                lister.cancel()
            lister = LISTERS[k] = Lister(platform, user, kind)
        return lister


def list_page(platform, user, kind, offset, count, fresh=False):
    lister = get_lister(platform, user, kind, fresh)
    try:
        # One extra tells whether there is more. A story set is always read to its end.
        metas = list(lister.take(offset + count + 1, patience=6,
                                 enough=None if kind == "stories" else offset + MIN_PAGE))
    except Exception:
        lister.cancel()
        with LISTERS_LOCK:
            if LISTERS.get((platform, user.lower(), kind)) is lister:
                del LISTERS[(platform, user.lower(), kind)]
        raise
    page = metas[offset:offset + count]
    return page, len(metas) > offset + count or not lister.done or lister.aborted, lister


def all_metas(platform, user, kind, limit=None):
    lister = get_lister(platform, user, kind)
    lister.bulk = True
    try:
        metas = lister.take(limit or 10 ** 6, timeout=600)
    finally:
        lister.bulk = False
    return list(metas[:limit] if limit else metas)
