"""Instagram profile, listing, audio and comment extraction."""

import re
import xml.etree.ElementTree as ET
from datetime import UTC
from urllib.parse import quote

from gallery_dl.extractor.message import Message

from .avatars import register_avatar
from .base import Platform, iso, read_tags
from .config import VIDEO_EXT
from .gdl import NotFound, PostGone, ScrapeError, follow_cursor, gdl
from .helpers import log, to_int
from .items import (
    _audio_slug,
    _gdl_media_url,
    _item_from_gdl_url,
    _safe_http_url,
    bio_urls,
)
from .state import DIRECT_AUDIO, DIRECT_MEDIA, IG_MEDIA_IDS, remember


def _ig_avatar_urls(owner, nested):
    urls = []
    hd_info = owner.get("hd_profile_pic_url_info") or nested.get("hd_profile_pic_url_info")
    if isinstance(hd_info, dict) and hd_info.get("url"):
        urls.append(hd_info["url"])
    for obj in (owner, nested):
        for field in ("profile_pic_url_hd", "profile_pic_url"):
            u = obj.get(field)
            if isinstance(u, str) and u.startswith(("http://", "https://")) and u not in urls:
                urls.append(u)
    return urls


def ig_profile(user):
    key = user.lower()
    # Profile information has its own gallery-dl extractor. Reading it from a
    # posts listing only works when Instagram returns at least one post, and
    # recent gallery-dl versions put the user fields directly in the directory
    # metadata rather than under a nested "user" key.
    ex = gdl("instagram", f"https://www.instagram.com/{user}/info/")
    try:
        msg = next(iter(ex), None)
        owner = (next((m for m in reversed(msg) if isinstance(m, dict)), {})
                 if msg and msg[0] == Message.Directory else {})
    except Exception as exc:
        name = type(exc).__name__.lower()
        if "notfound" in name or "not found" in str(exc).lower():
            raise NotFound from exc
        raise

    if not owner:
        raise ValueError("Instagram returned no profile metadata")
    if not any(owner.get(field) is not None for field in
               ("full_name", "biography", "follower_count", "media_count")):
        raise ScrapeError(
            "limited_access",
            "Instagram sent no details of this profile. Try again in a few minutes.",
            502,
        )

    nested = owner.get("user") if isinstance(owner.get("user"), dict) else {}
    avatar_urls = _ig_avatar_urls(owner, nested)
    if avatar_urls:
        register_avatar(getattr(ex, "session", None), "instagram", key, *avatar_urls)

    more_links = owner.get("bio_links") or nested.get("bio_links") or ()
    bio_links = bio_urls(owner.get("external_url") or nested.get("external_url"),
                         *(entry.get("url") for entry in more_links if isinstance(entry, dict)))

    return {
        "id": str(owner.get("id") or owner.get("pk") or nested.get("id") or "") or None,
        "username": owner.get("username") or nested.get("username") or user,
        "nickname": owner.get("full_name") or nested.get("full_name") or user,
        "bio": owner.get("biography") or nested.get("biography") or "",
        "bio_links": bio_links,
        "avatar": f"/files/instagram/{key}/avatar.jpg",
        "verified": bool(owner.get("is_verified") or nested.get("is_verified")),
        "private": bool(owner.get("is_private") or nested.get("is_private")),
        "followers": to_int(owner.get("follower_count") if owner.get("follower_count") is not None else nested.get("follower_count")),
        "following": to_int(owner.get("following_count") if owner.get("following_count") is not None else nested.get("following_count")),
        "likes": None,
        "videos": to_int(owner.get("media_count") if owner.get("media_count") is not None else nested.get("media_count")),
    }


def _ig_music(meta):
    if not isinstance(meta, dict):
        return None
    title = (meta.get("audio_title") or "").strip()
    if not title:
        return None
    author = (meta.get("audio_artist") or "").strip()
    if not author:
        au = meta.get("audio_user")
        if isinstance(au, dict):
            author = (au.get("username") or au.get("full_name") or "").strip()
    dur = meta.get("audio_duration")
    duration = None
    if dur is not None:
        try:
            duration = max(0, round(float(dur)))
        except (TypeError, ValueError):
            duration = None
    return {
        "title": title,
        "author": author or None,
        "original": title.lower() in ("original audio", "original sound"),
        "duration": duration,
    }


def extract_ig_audio(pid, meta):
    """Extract (url, ext, filename) for an Instagram carousel/post background audio track."""
    if not isinstance(meta, dict):
        return None
    prog_url = _safe_http_url(meta.get("audio_url"))
    if prog_url:
        path = prog_url.split("?", 1)[0].lower()
        ext = "mp3" if path.endswith(".mp3") else "m4a"
        return prog_url, ext, _audio_slug(meta.get("audio_title"), pid, ext)
    manifest = meta.get("_ytdl_manifest_data")
    if not isinstance(manifest, str) or "<AdaptationSet" not in manifest:
        return None
    try:
        root = ET.fromstring(manifest)
    except ET.ParseError:
        return None
    for aset in root.iter():
        if not aset.tag.endswith("AdaptationSet"):
            continue
        kind_hint = (aset.attrib.get("mimeType", "") + " " + aset.attrib.get("contentType", "")).lower()
        if "audio" not in kind_hint:
            continue
        for node in aset.iter():
            if node.tag.endswith("BaseURL") and node.text:
                url = _safe_http_url(node.text.strip())
                if url:
                    return url, "m4a", _audio_slug(meta.get("audio_title"), pid, "m4a")
    return None


def ig_meta(user, kind, pid, d, msg):
    dt = d.get("date")
    if hasattr(dt, "replace"):
        dt = dt.replace(tzinfo=UTC).isoformat()
    n = to_int(d.get("count"))
    is_video = (d.get("extension") or "").lower() in VIDEO_EXT
    url = {
        "posts": f"https://www.instagram.com/p/{pid}/",
        "stories": f"https://www.instagram.com/stories/{user}/{pid}/",
        "highlights": f"https://www.instagram.com/stories/highlights/{pid}/",
    }[kind]
    raw_loc = d.get("location")
    location = None
    if isinstance(raw_loc, dict):
        location = (raw_loc.get("name") or "").strip() or None
    elif isinstance(raw_loc, str):
        location = raw_loc.strip() or None

    raw_dur = d.get("video_duration")
    duration = None
    if raw_dur is not None:
        try:
            duration = max(0, round(float(raw_dur)))
        except (TypeError, ValueError):
            duration = None

    raw_tags = d.get("tags") or []
    hashtags = [str(t).lstrip("#") for t in raw_tags if t] or None

    tagged_users = []
    for tu in d.get("tagged_users") or ():
        uname = tu.get("username") if isinstance(tu, dict) else (tu if isinstance(tu, str) else None)
        if uname and str(uname) not in tagged_users:
            tagged_users.append(str(uname))

    return {
        "cover": d.get("display_url") or (None if is_video else msg[1]),
        "total": n if kind != "stories" and n else None,
        "pinned": kind == "posts" and bool(d.get("pinned")),   # list of user ids that pinned it
        "id": pid,
        "date": dt or None,
        "views": None,
        "duration": duration,
        "width": to_int(d.get("width")),
        "height": to_int(d.get("height")),
        "music": None if is_video else _ig_music(d),
        "hashtags": hashtags,
        "tagged_users": tagged_users or None,
        "location": location,
        # a highlight's title is shown as its caption
        "description": (d.get("highlight_title") if kind == "highlights" else d.get("description")) or "",
        "hint": "video" if is_video else "photo",
        "url": url,
        "stats": {
            "likes": to_int(d.get("likes")),
            "comments": to_int(d.get("comments") if d.get("comments") is not None else d.get("comment_count")),
            "slides": n if n and n > 1 else None,
            "tags": len(raw_tags) or None,
        } if kind == "posts" else {},
    }


def ig_walk(ex):
    """Messages of an extractor; older gallery-dl versions queue one URL per highlight reel."""
    for msg in ex:
        if msg[0] == Message.Queue and len(msg) > 1 and isinstance(msg[1], str):
            try:
                sub = gdl("instagram", msg[1])
            except Exception as exc:
                log.info("skipped a highlight reel type=%s", type(exc).__name__)
                continue
            yield from ig_walk(sub)
        else:
            yield msg


MOST_PASSED = 200           # posts in a row that lack one of several hashtags, before the list ends


def show_popular(ex):
    """gallery-dl asks for the newest posts of a hashtag; Instagram has a list of the popular ones, too."""
    ask = ex.api._pagination_sections
    ex.api._pagination_sections = lambda endpoint, params: ask(endpoint, {**params, "tab": "top"})


def ig_open(user, kind, lister):
    by_tag = user.startswith("#")
    tags, latest = read_tags(user)
    urls = {
        "posts": f"https://www.instagram.com/explore/tags/{quote(tags[0])}/" if by_tag else f"https://www.instagram.com/{user}/posts/",
        "stories": f"https://www.instagram.com/stories/{user}/",
        "highlights": f"https://www.instagram.com/{user}/highlights/",
    }
    # gallery-dl treats a whole story set / highlight as ONE post (shared post_id) whose
    # items have their own media_id. Stories are shown one per tile, so they use media_id;
    # a highlight stays one group, identified by its post_id.
    id_key = {
        "posts": "post_shortcode",
        "stories": "media_id",
        "highlights": "post_id",
    }[kind]
    user_key = user.lower()

    ex = gdl("instagram", urls[kind], bulk=lambda: lister.bulk)
    lister.session = ex.session
    follow_cursor(ex, lister)
    if by_tag and not latest:
        show_popular(ex)

    seen = {}       # pid -> list of media items (appended in place as carousel slides arrive)
    metas = {}      # pid -> emitted meta dict (so trailing audio tracks update total/music)
    passed = set()  # posts in a row without the other hashtags
    emitted_pid = None
    for msg in ig_walk(ex):
        if msg[0] != Message.Url or len(msg) < 2:
            continue
        url = msg[1]
        d = next((m for m in reversed(msg) if isinstance(m, dict)), {})
        pid = d.get(id_key) or (d.get("shortcode") if kind == "posts" else None)
        if not pid:
            continue
        pid = str(pid)
        if by_tag:
            if not d.get("username"):
                continue
            said = {tag.lower() for tag in re.findall(r"#(\w+)", d.get("description") or "")}
            if not said.issuperset(tag.lower() for tag in tags[1:]):    # Instagram lists only one hashtag at a time
                passed.add(pid)
                if len(passed) >= MOST_PASSED:
                    break
                continue
            passed.clear()
            user_key = user = d["username"].lower()
        post_mid = d.get("post_id") or d.get("media_id")
        if post_mid and str(post_mid).isdigit():
            remember(IG_MEDIA_IDS, (user_key, pid), str(post_mid), 10000)
        items = seen.get(pid)
        is_new = items is None
        if is_new:
            items = seen[pid] = []
            remember(DIRECT_MEDIA, ("instagram", user_key, kind, pid), (ex.session, items), 5000)
        audio_key = ("instagram", user_key, kind, pid)
        if d.get("audio_url"):
            # Separate background audio attached to an Instagram carousel/post:
            # keep it in DIRECT_AUDIO and do not treat it as a carousel slide.
            if any(x["kind"] == "image" for x in items) or not items:
                audio = extract_ig_audio(pid, d)
                if audio:
                    remember(DIRECT_AUDIO, audio_key, (ex.session, *audio), 5000)
            em = metas.get(pid)
            if em is not None:
                if em.get("total") and em["total"] > len(items):
                    em["total"] = len(items)
                if em.get("stats", {}).get("slides") and em["stats"]["slides"] > len(items):
                    em["stats"]["slides"] = len(items) if len(items) > 1 else None
                if not em.get("music") and any(x["kind"] == "image" for x in items):
                    em["music"] = _ig_music(d)
            continue
        media_url = _gdl_media_url(url, d)
        if media_url:
            entry = _item_from_gdl_url(pid, len(items) + 1, media_url, d)
            if entry is not None:
                items.append(entry)
        if is_new:
            # Pause before starting the NEXT post so all slides (and audio) of the previous carousel are collected.
            if emitted_pid is not None:
                lister.wait_turn()
            emitted_pid = pid
            meta_obj = ig_meta(user, kind, pid, d, msg)
            if by_tag:
                meta_obj["user"] = user_key
            metas[pid] = meta_obj
            lister.emit(meta_obj)


class Instagram(Platform):
    def profile(self, user):
        return ig_profile(user)

    def listing(self, user, kind, lister):
        ig_open(user, kind, lister)

    def comments(self, user, kind, pid, cursor, count):
        from .comments import instagram_comments
        return instagram_comments(user, pid, cursor, count)

    def messages(self, extractor):
        try:
            yield from ig_walk(extractor)
        except Exception as exc:
            response = getattr(exc, "response", None)
            if response is not None and (response.status_code == 404 or "media not found" in response.text[:500].lower()):
                raise PostGone from exc
            raise

    def facts(self, pid, meta):
        place = meta.get("location")
        return {"id": pid, "user": str(meta.get("username") or "").lower(), "date": iso(meta.get("date")),
                "description": meta.get("description") or "", "music": _ig_music(meta),
                "location": place.get("name") if isinstance(place, dict) else place, "cover": None}

    def story_id(self, meta):
        return meta.get("media_id")

    def is_sound(self, meta):
        return bool(meta.get("audio_url"))      # a carousel's sound arrives as its own message

    def sound(self, pid, meta):
        audio = extract_ig_audio(pid, meta)
        return audio, _ig_music(meta) if audio else None
