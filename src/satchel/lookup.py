"""Cached profile and first-page lookups."""

import os
import threading
import time

from . import platforms
from .base import LATEST
from .config import (
    CACHE_FRESH,
    CACHE_STALE,
    COOKIES,
    LOOKUP_DEADLINE,
    PAGE,
    PLATFORMS,
)
from .gdl import NotFound, PrivateProfile, ScrapeError, said, with_retry
from .helpers import log, timed, touch
from .media import page_posts
from .state import COMPUTE_LOCK, COMPUTING


def _refused(platform, exc):
    """The error to show when a platform turned down the account or asked for a break, else None."""
    low, name = said(exc), PLATFORMS[platform]["name"]
    if any(tok in low for tok in ("429", "rate limit", "too many", "wait a few minutes")):
        return ScrapeError("rate_limited", f"{name} asked for a break. Try again in about 15 minutes.", 502)
    if any(tok in low for tok in ("login", "auth", "401", "unauthorized", "cookie", "challenge", "checkpoint")):
        return ScrapeError("auth_expired", f"Your {name} sign-in has expired or was blocked. "
                           "Open Accounts at the top to sign in again.", 502)
    return None


def compute_profile(platform, user):
    get_prof = platforms.of(platform).profile
    with timed(f"profile {platform}:{user}"):
        try:
            profile = with_retry(lambda: get_prof(user), f"profile {platform}:{user}")
        except NotFound as exc:
            raise ScrapeError("not_found", f"@{user} does not exist", 404) from exc
        except PrivateProfile:
            profile = {
                "username": user, "nickname": user, "bio": "", "avatar": None,
                "verified": False, "private": True,
                "followers": None, "following": None, "likes": None, "videos": None,
            }
        except ScrapeError:
            raise
        except Exception as exc:
            log.warning("profile failed %s:%s: %s", platform, user, exc)
            low = said(exc)
            name = PLATFORMS[platform]["name"]
            if not PLATFORMS[platform]["open"] and not os.path.exists(COOKIES[platform]):
                raise ScrapeError("auth_expired", f"{name} only shows profiles to people who are signed in. "
                                  "Open Accounts at the top to sign in.", 502) from exc
            if refused := _refused(platform, exc):
                raise refused from exc
            if platform == "tiktok" and ("403" in low or "forbidden" in low):
                raise ScrapeError(
                    "limited_access",
                    "TikTok refused this request. Try again shortly, or Open Accounts at the top to sign in.",
                    502,
                ) from exc
            raise ScrapeError("access_error", "Couldn't read this profile. Check the username, or try again in a minute.", 502) from exc
    touch(platform, user.lower())
    return profile


def compute_posts(platform, user):
    with timed(f"first page {platform}:{user}"):
        try:
            return with_retry(
                lambda: page_posts(platform, user, "posts", 0, PAGE, True),
                f"posts {platform}:{user}",
            )
        except Exception as exc:
            log.warning("listing failed %s:%s: %s", platform, user, exc)
            if isinstance(exc, ScrapeError) and exc.reason == "auth_expired":
                raise
            if not PLATFORMS[platform]["open"] and not os.path.exists(COOKIES[platform]):
                raise ScrapeError("auth_expired", f"{PLATFORMS[platform]['name']} only shows {'hashtags' if user.startswith('#') else 'posts'} to people who are signed in. "
                                  "Open Accounts at the top to sign in.", 502) from exc
            if refused := _refused(platform, exc):
                raise refused from exc
            what = f"the posts of {user.removesuffix(LATEST)}" if user.startswith("#") else "this profile's posts"
            raise ScrapeError("listing_failed", f"Couldn't list {what}", 502) from exc


def _start(store, key, compute, keep):
    """Run compute() in the background, or join the identical run already in progress."""
    token = (id(store), key)
    with COMPUTE_LOCK:
        job = COMPUTING.get(token)
        if job is not None:
            return job
        job = COMPUTING[token] = {"event": threading.Event(), "value": None, "error": None}

    def run():
        try:
            job["value"] = compute()
            if keep(job["value"]):
                store[key] = (time.time(), job["value"])
        except Exception as exc:
            job["error"] = exc
        finally:
            with COMPUTE_LOCK:
                COMPUTING.pop(token, None)
            job["event"].set()

    threading.Thread(target=run, daemon=True).start()
    return job


def cached(store, key, compute, keep=lambda v: True, deadline=LOOKUP_DEADLINE):
    """Stale-while-revalidate cache with request sharing and a hard deadline.

    - A recent result is returned at once; an older one is returned at once and refreshed.
    - Identical requests share one computation.
    - A lookup that outlives the deadline fails with a clear message but keeps running,
      so a retry usually finds the finished result.
    """
    hit = store.get(key)
    if hit:
        age = time.time() - hit[0]
        if age < CACHE_STALE:
            if age >= CACHE_FRESH:
                _start(store, key, compute, keep)
            return hit[1]

    job = _start(store, key, compute, keep)
    if not job["event"].wait(deadline):
        raise ScrapeError("timeout", "This is taking longer than usual. Try again in a moment.", 504)
    if job["error"] is not None:
        raise job["error"]
    return job["value"]
