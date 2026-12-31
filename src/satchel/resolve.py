"""Resolve posts, sounds and avatars to CDN URLs."""

import time

from gallery_dl.extractor.message import Message

from . import platforms
from .gdl import gdl
from .items import _gdl_media_url, _item_from_gdl_url
from .links import safe_target_url, section_url
from .state import (
    AUDIO_META,
    AVATARS,
    DIRECT_AUDIO,
    DIRECT_MEDIA,
    POST_FACTS,
    remember,
    stripe,
)

_REFRESHED = {}              # cache key -> when the post was last read
_REFRESH_COOLDOWN = 15.0


def _page_url(platform, key, kind, pid, t, direct_url):
    override = safe_target_url(platform, direct_url)
    if override:
        return override
    return section_url(platform, key, kind, pid, t)


def _entry(platform, pid, before, url, meta):
    """One file of a post, after the ones in `before`; None if it isn't a photo or video."""
    entry = _item_from_gdl_url(pid, len(before) + 1, url, meta)
    if entry:
        if platform == "tiktok" and entry["kind"] == "video" and not before:
            entry["name"] = f"{pid}.{entry['ext']}"
        platforms.of(platform).finish(entry, meta)
    return entry


def _refresh(cache_key, t, direct_url, bulk=False):
    """Read one post from the platform and cache its media, sound and sound metadata."""
    platform, key, kind, pid = cache_key
    ex = gdl(platform, _page_url(platform, key, kind, pid, t, direct_url), bulk=lambda: bulk)
    reader = platforms.of(platform)
    reader.go_on(ex, key)
    items, audio, music = [], None, None
    others = {}                 # someone's stories all come at once; the rest is kept for when it is opened
    for msg in reader.messages(ex):
        if msg[0] not in (Message.Directory, Message.Url) or len(msg) < 2:
            continue
        meta = next((m for m in reversed(msg) if isinstance(m, dict)), {})
        own = str(reader.story_id(meta) or pid) if kind == "stories" else pid
        if own != pid:
            url = _gdl_media_url(msg[1], meta) if msg[0] == Message.Url and not reader.is_sound(meta) else None
            if url and (entry := _entry(platform, own, others.get(own, ()), url, meta)):
                others.setdefault(own, []).append(entry)
            continue
        if kind == "posts" and msg[0] == Message.Directory:
            remember(POST_FACTS, (platform, pid), reader.facts(pid, meta), 5000)
        if reader.is_sound(meta):
            found = reader.sound(pid, meta)
            audio, music = found[0] or audio, found[1] or music
            continue
        if audio is None:
            audio, music = reader.sound(pid, meta)
        if msg[0] != Message.Url:
            continue
        url = _gdl_media_url(msg[1], meta)
        if not url:
            continue
        if kind == "posts" and (facts := POST_FACTS.get((platform, pid))):
            facts["cover"] = facts["cover"] or reader.cover(url, meta)
        if reader.is_cover(meta):
            continue
        if entry := _entry(platform, pid, items, url, meta):
            items.append(entry)

    remember(_REFRESHED, cache_key, time.monotonic(), 5000)
    if items:
        remember(DIRECT_MEDIA, cache_key, (ex.session, items), 5000)
    for other, found in others.items():
        remember(DIRECT_MEDIA, (platform, key, kind, other), (ex.session, found), 5000)
    # Videos already contain their sound, so only photo posts keep a separate track.
    if audio and any(x["kind"] == "image" for x in items):
        remember(DIRECT_AUDIO, cache_key, (ex.session, *audio), 5000)
        remember(AUDIO_META, cache_key, music, 5000)
    else:
        DIRECT_AUDIO.pop(cache_key, None)
        remember(AUDIO_META, cache_key, None, 5000)
    return ex.session, items


def _just_refreshed(cache_key):
    return time.monotonic() - _REFRESHED.get(cache_key, float("-inf")) < _REFRESH_COOLDOWN


def resolve_media(platform, key, kind, pid, t=None, direct_url=None, force=False, bulk=False):
    """Return (session, items) for a post. `force` re-reads it, at most once per cooldown."""
    cache_key = (platform, key, kind, pid)
    hit = DIRECT_MEDIA.get(cache_key)
    if hit and hit[1] and not force:
        return hit
    with stripe("post", *cache_key):
        hit = DIRECT_MEDIA.get(cache_key)
        if hit and hit[1] and (not force or _just_refreshed(cache_key)):
            return hit
        return _refresh(cache_key, t, direct_url, bulk)


def resolve_audio(platform, key, kind, pid, t=None, direct_url=None, force=False):
    """Return (session, url, ext, filename) for a photo post's sound, or None."""
    cache_key = (platform, key, kind, pid)
    if not force:
        if cache_key in DIRECT_AUDIO:
            return DIRECT_AUDIO[cache_key]
        if cache_key in AUDIO_META and AUDIO_META[cache_key] is None:
            return None
    with stripe("post", *cache_key):
        if not _just_refreshed(cache_key):
            _refresh(cache_key, t, direct_url)
        return DIRECT_AUDIO.get(cache_key)


def get_audio_info(platform, key, kind, pid, t=None, direct_url=None):
    """Return {audio, music} for a post; "no sound" is remembered too."""
    if not resolve_audio(platform, key, kind, pid, t=t, direct_url=direct_url):
        return {"audio": None, "music": None}
    return {"audio": f"/audio/{platform}/{key}/{kind}/{pid}",
            "music": AUDIO_META.get((platform, key, kind, pid))}


def resolve_instagram_avatar_urls(key, force=False):
    """Extract original Instagram avatar URL(s) via gallery-dl without writing to disk."""
    if not force:
        hit = AVATARS.get(("instagram", key))
        if hit and hit[1]:
            return hit
    ex = gdl("instagram", f"https://www.instagram.com/{key}/avatar/")
    urls = []
    for msg in ex:
        if msg[0] == Message.Url and len(msg) >= 2 and isinstance(msg[1], str):
            if msg[1].startswith(("http://", "https://")) and msg[1] not in urls:
                urls.append(msg[1])
    if urls:
        remember(AVATARS, ("instagram", key), (ex.session, urls), 2000)
    return ex.session, urls
