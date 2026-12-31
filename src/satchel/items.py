"""Turn platform metadata into media-item dicts."""

import re
from datetime import UTC, datetime

from .config import IMAGE_EXT, VIDEO_EXT
from .helpers import to_int


def _safe_http_url(val):
    if not isinstance(val, str):
        return None
    u = val.strip()
    if u.startswith(("https://", "http://")):
        return u
    return None


def bio_urls(*values):
    """The links of a profile, each once. People often leave out the https://."""
    out = []
    for value in values:
        url = value.strip() if isinstance(value, str) else ""
        if re.match(r"[\w-]+(\.[\w-]+)+(?:[/?#]|$)", url):
            url = f"https://{url}"
        if _safe_http_url(url) and url.rstrip("/") not in [u.rstrip("/") for u in out]:
            out.append(url)
    return out


def _pick_url(val):
    if isinstance(val, str) and val.startswith(("http://", "https://")):
        return val
    if isinstance(val, dict):
        for k in ("UrlList", "urlList", "url_list"):
            lst = val.get(k)
            if isinstance(lst, list):
                for u in lst:
                    if isinstance(u, str) and u.startswith(("http://", "https://")):
                        return u
    return None


def _guess_ext(url, default):
    path = url.split("?", 1)[0].lower()
    for ext in ("mp4", "webm", "mov", "jpg", "jpeg", "png", "webp", "heic"):
        if path.endswith("." + ext):
            return "jpg" if ext == "jpeg" else ext
    return default


def _audio_slug(title, pid, ext):
    slug = re.sub(r"[^\w.-]+", "_", (title or "sound").strip()).strip("_")[:40] or "sound"
    return f"{slug}_{pid}.{ext}"


def _gdl_media_url(url, meta):
    """Return a direct HTTP(S) media URL from a gallery-dl Message.Url tuple.

    Instagram videos often yield 'ytdl:https://...' in msg[1] while the real
    direct CDN MP4 URL sits in meta['video_url'].
    """
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        return url
    if isinstance(meta, dict):
        for key in ("video_url", "url"):
            candidate = meta.get(key)
            if isinstance(candidate, str) and candidate.startswith(("http://", "https://")):
                return candidate
    return None


def _item_from_gdl_url(pid, idx, url, meta, default_ext="mp4"):
    ext = (meta.get("extension") or _guess_ext(url, default_ext)).lower()
    if ext == "jpeg":
        ext = "jpg"
    if ext in VIDEO_EXT:
        mkind = "video"
    elif ext in IMAGE_EXT:
        mkind = "image"
    else:
        return None
    name = f"{pid}_{idx:02d}.{ext}"
    item = {"kind": mkind, "url": url, "ext": ext, "name": name}
    if meta.get("media_id"):
        item["id"] = str(meta["media_id"])          # the same story has it in a highlight, too
        if isinstance(meta.get("date"), datetime) and meta["date"].year > 1970:       # an unknown date is the year 1
            item["date"] = meta["date"].replace(tzinfo=UTC).isoformat()
    return item


def _format_ts(ts):
    val = to_int(ts)
    if not val:
        return None
    try:
        return datetime.fromtimestamp(val, tz=UTC).isoformat()
    except (OverflowError, OSError, ValueError):
        return None
