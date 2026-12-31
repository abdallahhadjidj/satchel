"""Runtime configuration: environment variable parsing and constants."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

PKG_DIR: Path = Path(__file__).resolve().parent
APP_NAME: str = "Satchel"
DATA_DIR: Path = Path(os.environ.get("SATCHEL_DATA_DIR", Path.cwd() / "data")).expanduser().resolve()

def _positive_int(name: str, default: str | int) -> int:
    default = int(default)
    try:
        return max(1, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default

MEDIA_DIR: Path = DATA_DIR / "media"
ZIP_DIR: Path = DATA_DIR / "zips"

for _d in (MEDIA_DIR, ZIP_DIR):
    _d.mkdir(parents=True, exist_ok=True)

MAX_MEDIA_FILE_BYTES: int = _positive_int("SATCHEL_MAX_MEDIA_FILE_BYTES", str(512 * 1024 * 1024))
MAX_USER_MEDIA_BYTES: int = _positive_int("SATCHEL_MAX_USER_MEDIA_BYTES", str(2 * 1024 * 1024 * 1024))
MAX_ARCHIVE_BYTES: int = _positive_int("SATCHEL_MAX_ARCHIVE_BYTES", str(1024 * 1024 * 1024))

TAG_OK: re.Pattern[str] = re.compile(r"#\w{1,100}(?: #\w{1,100}){0,4}")     # one or more hashtags, looked up like a user of this name
USER_OK: re.Pattern[str] = re.compile(r"[\w][\w.-]{0,99}")
SECTIONS: tuple[str, ...] = ("posts", "stories", "highlights")

PAGE: int = 18
MIN_PAGE: int = 6                   # fewest new posts worth showing before a page is complete
MAX_POST_OFFSET: int = 10_000
MAX_SECTION_ITEMS: int = 500
ZIP_MAX_POSTS: int = 200
WAIT_429: int = 4                   # after "too many requests" while someone is waiting...
BULK_WAIT_429: int = 60             # ...and during a ZIP job
PARALLEL_DOWNLOADS: int = 3
MEDIA_TTL: int = 6 * 3600
ZIP_TTL: int = 3600
LISTER_IDLE: int = 900

DATABASE: Path = DATA_DIR / "library.db"

CACHE_FRESH: int = 120
CACHE_STALE: int = 1800
TRANSIENT_RETRIES: int = 1
UPSTREAM_TIMEOUT: int = 15          # seconds for one request to a platform
LOOKUP_DEADLINE: int = 45           # seconds a browser waits for a lookup before a clear error
RETRY_BASE: float = 0.6

VIDEO_EXT: set[str] = {"mp4", "webm", "mov"}
IMAGE_EXT: set[str] = {"jpg", "jpeg", "png", "webp", "heic"}

MAX_JOBS: int = 2

REHYDRATION_RE: re.Pattern[str] = re.compile(
    r'<script[^>]+id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
    re.DOTALL,
)

FILE_RE: re.Pattern[str] = re.compile(r"^([\w-]+)\.(\d+)\.(\w+)$")       # <post id>.<number>.<extension>


# What the rest of Satchel, its pages included, needs to know about each platform:
#   sites       its addresses; `home` begins the clean form of a link
#   user_re     finds the username in a link or after an @
#   paths       what follows the address in links Satchel can open, and `posts` in those to a single post
#   post, stories, row    addresses, with {user}, {id} and {type} ("photo" or "video")
#   sections    the parts of a profile; "highlights" is the round row under its info
#   word, count what its posts are called, and what "most ..." sorts by
#   media       hosts its files come from; `direct` are the kinds a page may load from there by itself
#   tag         where its pages of hashtags are; `tags` if Satchel can list their posts
#   session     the cookie that is there only after signing in; `open` if it works without, `without` what does
#   pace        seconds between two requests. Browsing is paced by the person doing it, so it only needs a short
#               pause; ZIP jobs ask for hundreds of things in a row and keep the careful one, `bulk_pace`
#   rest        how long to leave it alone after "too many requests"
PLATFORMS: dict[str, dict[str, Any]] = {
    "tiktok": {
        "name": "TikTok",
        "placeholder": "@username or TikTok link",
        "sites": ("tiktok.com",),
        "home": "https://www.tiktok.com",
        "user_re": r"tiktok\.com/@([\w.-]+)|@([\w.-]+)",
        "paths": r"/(?:@[\w.-]+(?:/(?:video|photo)/\d+)?|t/[\w-]+)",
        "posts": r"/(?:@[\w.-]+/(?:video|photo)/\d+|t/[\w-]+)",
        "post": "https://www.tiktok.com/@{user}/{type}/{id}",
        "tag": "/tag/",
        "tags": False,                  # its list comes back empty for anything but its own page
        "stories": "https://www.tiktok.com/@{user}/stories",
        "sections": ("posts", "stories"),
        "word": "Videos",
        "count": "views",
        "comments": True,
        "media": ("tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com", "tiktokv.com",
                  "tiktok.com", "byteoversea.com", "ibytedtos.com"),
        "direct": ("image",),           # videos and sounds often need cookies
        "session": "sessionid",
        "open": True,
        "without": "works without",
        "pace": (0.1, 0.4),
        "bulk_pace": (1, 2),
        "rest": 2 * 3600,
    },
    "instagram": {
        "name": "Instagram",
        "placeholder": "@username, #hashtag or link",
        "sites": ("instagram.com",),
        "home": "https://www.instagram.com",
        "user_re": r"instagram\.com/(?:stories/)?(?!(?:p|reel|reels|tv)/)([\w.]+)|@([\w.]+)",
        "paths": r"/(?:(?!(?:about|accounts|ar|developer|direct|directory|explore|legal|p|privacy|reel|reels|s|share|stories|tv|web)$)[\w.]+"
                 r"|(?:[\w.]+/)?(?:p|reel|reels|tv)/[\w-]+|stories/(?:highlights/\d+|(?!highlights$)[\w.]+(?:/\d+)?))",
        "posts": r"/(?:(?:[\w.]+/)?(?:p|reel|reels|tv)/[\w-]+|stories/[\w.]+/\d+)",
        "post": "https://www.instagram.com/p/{id}/",
        "tag": "/explore/tags/",
        "tags": True,
        "stories": "https://www.instagram.com/stories/{user}/",
        "row": "https://www.instagram.com/stories/highlights/{id}/",
        "sections": ("posts", "stories", "highlights"),
        "word": "Posts",
        "count": "likes",
        "comments": True,
        "media": ("cdninstagram.com", "fbcdn.net", "fbsbx.com", "instagram.com"),
        "direct": ("image", "video", "audio"),      # they answer a page without cookies
        "session": "sessionid",
        "open": False,
        "pace": (0.3, 0.8),
        "bulk_pace": (2, 4),
        "rest": 6 * 3600,
    },
}

COOKIES: dict[str, str] = {name: str(DATA_DIR / f"{name}_cookies.txt") for name in PLATFORMS}
PACE: dict[str, tuple[float, float]] = {name: p["pace"] for name, p in PLATFORMS.items()}
BULK_PACE: dict[str, tuple[float, float]] = {name: p["bulk_pace"] for name, p in PLATFORMS.items()}
MEDIA_HOSTS: tuple[str, ...] = tuple(host for p in PLATFORMS.values() for host in p["media"])
ANY_PLATFORM: str = f"any({', '.join(PLATFORMS)})"          # for the addresses of Satchel's own pages


def names(word: str = "or") -> str:
    """"TikTok or Instagram", for messages."""
    *first, last = (p["name"] for p in PLATFORMS.values())
    return f"{', '.join(first)} {word} {last}"


def site_re(platform: str) -> str:
    """Matches one of its addresses, but not one that only ends like it."""
    return rf"(?:^|[/.\s])(?:{'|'.join(map(re.escape, PLATFORMS[platform]['sites']))})/"


def platform_of(text: str) -> str | None:
    """The platform a text has a link to."""
    return next((name for name in PLATFORMS if re.search(site_re(name), text, re.IGNORECASE)), None)


def for_pages() -> dict[str, dict[str, Any]]:
    """The part of the table that the pages' scripts use."""
    keys = ("name", "sites", "home", "paths", "posts", "sections", "word", "count", "comments", "tag", "tags")
    return {name: {key: p[key] for key in keys} for name, p in PLATFORMS.items()}
