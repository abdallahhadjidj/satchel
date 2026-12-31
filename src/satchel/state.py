"""Global mutable runtime state: caches, locks, jobs."""

from __future__ import annotations

import threading
from typing import Any

# ------------------------------------------------------------------ caches

PROFILE_CACHE: dict[str, tuple[float, Any]] = {}        # "platform:user" -> (timestamp, profile)
POSTS_CACHE: dict[str, tuple[float, Any]] = {}          # "platform:user" -> (timestamp, (posts, has_more))
COMPUTING: dict[tuple[int, str], dict[str, Any]] = {}   # in-flight computations, shared by identical requests
COMPUTE_LOCK = threading.Lock()
STORIES_CACHE: dict[str, tuple[float, Any]] = {}        # "platform:user" -> (timestamp, (items, has_more))
HIGHLIGHTS_CACHE: dict[str, tuple[float, Any]] = {}     # "platform:user:offset:limit" -> (timestamp, (items, has_more))
TIKTOK_PAGES: dict[str, tuple[float, Any, dict[str, Any], dict[str, Any]]] = {}  # user -> (monotonic time, session, user detail, app context)
IG_MEDIA_IDS: dict[tuple[str, str], str] = {}           # (key, pid) -> numeric Instagram media_id for comments API

# ------------------------------------------------------------------ media caches

COVERS: dict[tuple[str, str, str], tuple[str, Any]] = {}               # (platform, user, id) -> (cover url, session)
AVATARS: dict[tuple[str, str], tuple[Any, list[str]]] = {}              # (platform, user) -> (session, [urls])
DIRECT_MEDIA: dict[tuple[str, str, str, str], tuple[Any, list[dict[str, Any]]]] = {}  # (platform, user, kind, id) -> (session, [{kind, url, name, ext}])
DIRECT_AUDIO: dict[tuple[str, str, str, str], tuple[Any, str, str, str]] = {}  # (platform, user, kind, id) -> (session, url, ext, name)
AUDIO_META: dict[tuple[str, str, str, str], dict[str, Any] | None] = {}  # (platform, user, kind, id) -> {title, author, original, duration} | None

POST_FACTS: dict[tuple[str, str], dict[str, Any]] = {}  # (platform, id) -> {id, user, date, description, music, location}

SCREENSHOTS: dict[str, bytes] = {}                      # token -> PNG, until the app has saved it

# ------------------------------------------------------------------ locks & semaphores

STRIPES: list[threading.Lock] = [threading.Lock() for _ in range(64)]
USER_LOCKS: dict[tuple[str, str], threading.Lock] = {}
LOCKS_GUARD = threading.Lock()
GDL_LOCK = threading.Lock()             # gallery-dl's config is process-global

STREAM_SLOTS = threading.BoundedSemaphore(16)  # max concurrent proxied CDN streams

# ------------------------------------------------------------------ jobs

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()

# ------------------------------------------------------------------ lister state

LISTERS: dict[tuple[str, str, str], Any] = {}
LISTERS_LOCK = threading.Lock()


def user_lock(platform: str, key: str) -> threading.Lock:
    with LOCKS_GUARD:
        return USER_LOCKS.setdefault((platform, key), threading.Lock())


def remember(d: dict[Any, Any], k: Any, v: Any, cap: int) -> None:
    d[k] = v
    while len(d) > cap:
        d.pop(next(iter(d)))


def stripe(*k: Any) -> threading.Lock:
    return STRIPES[hash(k) % len(STRIPES)]
