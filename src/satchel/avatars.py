"""Remember avatar CDN URLs in memory."""

import time

from .state import AVATARS, remember


def register_avatar(session, platform, key, *urls):
    """Store avatar CDN URLs in memory for zero-disk full-resolution streaming."""
    urls = [u for u in urls if u]
    if urls:
        remember(AVATARS, (platform, key), (session, urls), 2000)
        return f"/files/{platform}/{key}/avatar.jpg?v={int(time.time() // 3600)}"
    return None
