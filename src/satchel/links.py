"""Recognise, validate and build TikTok/Instagram links."""

import re
from urllib.parse import urlsplit

import requests

from .config import PLATFORMS, USER_OK, site_re
from .helpers import log


def safe_target_url(platform, url):
    """Return url only when it is an https link on the platform's own site."""
    if not isinstance(url, str) or re.search(r"[\s\x00-\x1f\\]", url):
        return None
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
            return None
    except ValueError:
        return None
    return url if any(host == site or host.endswith("." + site) for site in PLATFORMS[platform]["sites"]) else None


def section_url(platform, user, kind, pid, t=None):
    """Where a post is; for a story, where all stories of that person are."""
    address = PLATFORMS[platform][{"posts": "post", "stories": "stories", "highlights": "row"}[kind]]
    return address.format(user=user, id=pid, type="photo" if t == "photo" else "video")


def post_url(platform, user, pid, t=None):
    return section_url(platform, user, "posts", pid, t)


SHORT_TT_RE = re.compile(r"https?://(?:v[mt]\.tiktok\.com|(?:www\.)?tiktok\.com/t)/[\w-]+/?", re.IGNORECASE)
DIRECT_TT_RE = re.compile(
    r"https?://(?:www\.|m\.)?tiktok\.com/@([\w.-]+)/(video|photo)/(\d+)", re.IGNORECASE
)
DIRECT_IG_POST_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(p|reel|reels|tv)/([\w-]+)", re.IGNORECASE
)
DIRECT_IG_STORY_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/stories/([\w.]+)/(\d+)", re.IGNORECASE
)
DIRECT_IG_HIGHLIGHT_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/stories/highlights/(\d+)", re.IGNORECASE
)


def resolve_tiktok_short_url(url, timeout=8):
    """Follow redirects for vm.tiktok.com / vt.tiktok.com short links safely."""
    try:
        r = requests.head(
            url, allow_redirects=True, timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        final_url = r.url or ""
        if "tiktok.com/@" not in final_url.lower():
            r = requests.get(
                url, allow_redirects=True, timeout=timeout, stream=True,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            final_url = r.url or ""
            r.close()
        if "tiktok.com" in final_url.lower():
            return final_url
    except Exception as exc:
        log.info("short url resolve failed %s: %s", url, exc)
    return None


def expand_short_url(raw):
    """What a pasted short link leads to; other text as it is, and None if the link leads nowhere."""
    short = SHORT_TT_RE.search(raw)
    return resolve_tiktok_short_url(short.group(0)) if short else raw


def detect_cross_platform(active_platform, raw):
    """Detect if a pasted profile URL belongs to a different supported platform."""
    s = (raw or "").strip()
    low = s.lower()
    if not s or "http" not in low:
        return None
    for plat, cfg in PLATFORMS.items():
        if plat == active_platform:
            continue
        if not re.search(site_re(plat), low):
            continue
        m = re.search(cfg["user_re"], s)
        if m:
            user = m.group(1) or m.group(2)
            if user and USER_OK.fullmatch(user):
                return {"platform": plat, "user": user.lower()}
    return None


def parse_direct_url(raw):
    """If `raw` is a direct post/reel/story/highlight URL (including TikTok short links),
    return a normalized descriptor dict.
    """
    s = (raw or "").strip()
    if not s or "http" not in s.lower():
        return None

    sm = SHORT_TT_RE.search(s)
    if sm:
        resolved = resolve_tiktok_short_url(sm.group(0))
        if resolved:
            s = resolved

    m = DIRECT_TT_RE.search(s)
    if m:
        user, media_type, pid = m.group(1), m.group(2).lower(), m.group(3)
        return {
            "platform": "tiktok",
            "user": user.lower(),
            "kind": "posts",
            "id": pid,
            "type": "photo" if media_type == "photo" else "video",
            "url": f"https://www.tiktok.com/@{user}/{media_type}/{pid}",
            "has_profile": True,
        }

    m = DIRECT_IG_STORY_RE.search(s)
    if m:
        user, pid = m.group(1), m.group(2)
        if user.lower() != "highlights":
            return {
                "platform": "instagram",
                "user": user.lower(),
                "kind": "stories",
                "id": pid,
                "type": "video",
                "url": f"https://www.instagram.com/stories/{user}/{pid}/",
                "has_profile": True,
            }

    m = DIRECT_IG_HIGHLIGHT_RE.search(s)
    if m:
        pid = m.group(1)
        return {
            "platform": "instagram",
            "user": "_direct",
            "kind": "highlights",
            "id": pid,
            "type": "video",
            "url": f"https://www.instagram.com/stories/highlights/{pid}/",
            "has_profile": False,
        }

    m = DIRECT_IG_POST_RE.search(s)
    if m:
        segment, code = m.group(1).lower(), m.group(2)
        return {
            "platform": "instagram",
            "user": "_direct",
            "kind": "posts",
            "id": code,
            "type": "video" if segment in ("reel", "reels", "tv") else "photo",
            "url": f"https://www.instagram.com/p/{code}/",
            "has_profile": False,
        }

    return None
