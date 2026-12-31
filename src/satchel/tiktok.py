"""TikTok profile, listing, media and comment extraction."""

import json
import os
import time

from .avatars import register_avatar
from .base import Platform
from .config import COOKIES, REHYDRATION_RE
from .gdl import ListingAborted, NotFound, PostGone, PrivateProfile, ScrapeError, gdl
from .helpers import date_from_id, log, to_int
from .items import _audio_slug, _guess_ext, _pick_url, _safe_http_url, bio_urls
from .state import DIRECT_AUDIO, DIRECT_MEDIA, TIKTOK_PAGES, remember

PAGE_REUSE = 900             # seconds a profile page also serves the posts listing


def get_profile(user):
    key = user.lower()
    url = f"https://www.tiktok.com/@{user}"
    ex = gdl("tiktok", f"{url}/posts")

    try:
        fetch = getattr(ex, "_extract_rehydration_data", None)
        if fetch:
            scope = fetch(url)          # solves TikTok's JS challenge
        else:
            m = REHYDRATION_RE.search(ex.request(url).text)
            if not m:
                raise ValueError("could not extract rehydration data")
            scope = json.loads(m.group(1))["__DEFAULT_SCOPE__"]
    except Exception as exc:
        if "private" in str(exc).lower():
            raise PrivateProfile() from exc
        raise

    detail = scope.get("webapp.user-detail", scope)

    code = detail.get("statusCode")
    msg = (detail.get("statusMsg") or "").lower()
    is_private = code == 10222 or "private" in msg

    if code and not is_private:
        if code == 10202 or "couldn't find" in msg or "not exist" in msg:
            raise NotFound
        raise ValueError(detail.get("statusMsg") or f"status {code}")

    if "userInfo" not in detail:
        if is_private:
            raise PrivateProfile()
        raise ValueError("unexpected profile data")

    if scope.get("webapp.app-context"):
        remember(TIKTOK_PAGES, key, (time.monotonic(), ex.session, detail, scope["webapp.app-context"]), 500)

    info = detail["userInfo"]
    a = info["user"]
    s = info.get("stats") or info.get("statsV2") or {}

    link = a.get("bioLink")

    return {
        "id": str(a.get("id") or "") or None,
        "username": a.get("uniqueId", user),
        "nickname": a.get("nickname"),
        "bio": a.get("signature", ""),
        # Visitors who aren't signed in never get a private account's bio.
        "bio_hidden": is_private and not a.get("signature") and not os.path.exists(COOKIES["tiktok"]),
        "bio_links": bio_urls(link.get("link") if isinstance(link, dict) else None),
        "avatar": register_avatar(ex.session, "tiktok", key,
                                  a.get("avatarLarger"), a.get("avatarMedium")),
        "verified": bool(a.get("verified")),
        "private": bool(a.get("privateAccount")) or is_private,
        "followers": to_int(s.get("followerCount")),
        "following": to_int(s.get("followingCount")),
        "likes": to_int(s.get("heartCount")),
        "videos": to_int(s.get("videoCount")),
    }


def tiktok_meta(user, pid, it):
    st = {**(it.get("statsV2") or {}), **(it.get("stats") or {})}
    images = (it.get("imagePost") or {}).get("images") or []
    photo = bool(images)
    v = it.get("video") or {}
    cover = None
    if photo:
        cover = _pick_url(images[0].get("imageURL")) if isinstance(images[0], dict) else None
    else:
        cover = v.get("cover") or v.get("originCover")
    poi = it.get("poi") if isinstance(it.get("poi"), dict) else {}
    location = (poi.get("name") or "").strip() or None
    return {
        "cover": cover,
        "pinned": bool(it.get("isPinnedItem") or it.get("pinned")),
        "total": len(images) if photo else 1,
        "id": pid,
        "date": date_from_id(pid),
        "views": to_int(st.get("playCount")),
        "duration": None if photo else to_int(v.get("duration")),
        "width": None if photo else to_int(v.get("width")),
        "height": None if photo else to_int(v.get("height")),
        "music": _tiktok_music(it) if photo else None,
        "hashtags": _tiktok_hashtags(it),
        "location": location,
        "description": it.get("desc") or "",
        "hint": "photo" if photo else "video",
        "url": f"https://www.tiktok.com/@{user}/{'photo' if photo else 'video'}/{pid}",
        "stats": {
            "plays": to_int(st.get("playCount")),
            "likes": to_int(st.get("diggCount")),
            "comments": to_int(st.get("commentCount")),
            "shares": to_int(st.get("shareCount")),
            "saved": to_int(st.get("collectCount")),
        },
    }


def _tiktok_music(it):
    m = it.get("music")
    if not isinstance(m, dict):
        return None
    title = (m.get("title") or "").strip()
    if not title:
        return None
    return {
        "title": title,
        "author": (m.get("authorName") or "").strip() or None,
        "original": bool(m.get("original")),
        "duration": to_int(m.get("duration")),
    }


def extract_tiktok_audio(pid, it):
    """Extract (url, ext, filename) for a TikTok item's sound without downloading."""
    m = it.get("music")
    if not isinstance(m, dict):
        return None
    url = _safe_http_url(m.get("playUrl"))
    if not url:
        return None
    path = url.split("?", 1)[0].lower()
    ext = "m4a" if path.endswith(".m4a") else "mp3"
    return url, ext, _audio_slug(m.get("title"), pid, ext)


def _tiktok_hashtags(it):
    tags = []
    for ch in it.get("challenges") or ():
        if isinstance(ch, dict) and ch.get("title"):
            tags.append(str(ch["title"]))
    return tags or None


def h264_url(video):
    """Smallest H.264 rendition, for browsers that cannot play TikTok's default H.265 file.

    H.265 is normally half the size, so it stays the default and this is a fallback.
    """
    infos = [i for i in (video or {}).get("bitrateInfo") or () if isinstance(i, dict)]
    if not any("h265" in str(i.get("CodecType")) for i in infos):
        return None
    options = [(to_int(i.get("Bitrate")) or 0, _pick_url(i.get("PlayAddr")))
               for i in infos if i.get("CodecType") == "h264"]
    return min(((rate, url) for rate, url in options if url), default=(0, None))[1]


def extract_tiktok_photo_items(pid, it):
    """Slides of a photo post, straight from listing data.

    Videos are left out on purpose: their listing URLs are always refused with 403,
    so they are resolved from the post page when they are opened.
    """
    out = []
    for idx, img in enumerate((it.get("imagePost") or {}).get("images") or (), 1):
        url = _pick_url(img.get("imageURL")) if isinstance(img, dict) else None
        if url:
            ext = _guess_ext(url, "jpg")
            out.append({"kind": "image", "url": url, "ext": ext, "name": f"{pid}_{idx:02d}.{ext}"})
    return out


def reuse_profile_page(ex, user):
    """Continue the session that just read this profile.

    TikTok has already let it through, and the listing needn't download the page again.
    """
    read_at, session, detail, context = TIKTOK_PAGES.get(user.lower(), (float("-inf"), None, None, None))
    if time.monotonic() - read_at < PAGE_REUSE and hasattr(ex, "rehydration_data_cache"):
        ex.session, ex.cookies = session, session.cookies
        ex.rehydration_data_cache = {f"{ex.root}/@{user}": detail}
        ex.rehydration_data_app_context_cache = context


def tiktok_open(user, kind, lister):
    """
    gallery-dl's TikTok listing walks EVERY page before it returns a single URL,
    so we never wait for it. Each page response is turned into posts as it arrives
    (spy), and before each next page request the thread pauses while the listing is
    already far enough ahead of what was asked for (lister.wait_turn).
    """
    ex = gdl("tiktok", f"https://www.tiktok.com/@{user}/{kind}", bulk=lambda: lister.bulk)
    reuse_profile_page(ex, user)
    lister.session = ex.session
    seen = set()
    orig = ex.request
    key = user.lower()
    cut_off = ScrapeError("cut_off", "TikTok stopped before the end of the list", 502)
    if kind == "posts":
        lister.problem = cut_off    # until a page says it is the last one

    def spy(url, *a, **kw):
        listing = "item_list" in str(url) or "/story" in str(url)
        if listing:
            lister.wait_turn()
        try:
            r = orig(url, *a, **kw)
        except Exception as exc:    # gallery-dl only logs it and ends the list
            if listing:
                lister.problem = exc
            raise
        if listing:
            lister.problem = cut_off if kind == "posts" else None
            try:
                page = r.json()
                for it in (page.get("itemList") or []):
                    pid = str(it["id"])
                    if pid not in seen:
                        seen.add(pid)
                        items = extract_tiktok_photo_items(pid, it)
                        if items:
                            remember(DIRECT_MEDIA, ("tiktok", key, kind, pid),
                                     (ex.session, items), 5000)
                        if (it.get("imagePost") or {}).get("images"):
                            audio = extract_tiktok_audio(pid, it)
                            if audio:
                                remember(DIRECT_AUDIO, ("tiktok", key, kind, pid),
                                         (ex.session, *audio), 5000)
                        lister.emit(tiktok_meta(user, pid, it))
                if page.get("hasMorePrevious") or page.get("hasMore"):
                    lister.settle()
                elif page.get("itemList") or seen or page.get("statusCode") == 0:
                    lister.problem = None
            except ListingAborted:
                raise
            except Exception as exc:
                log.info("unreadable listing page type=%s", type(exc).__name__)
        return r

    ex.request = spy
    for _ in ex.posts():            # drives the pagination; metadata comes from spy()
        pass


class TikTok(Platform):
    def profile(self, user):
        return get_profile(user)

    def listing(self, user, kind, lister):
        tiktok_open(user, kind, lister)

    def comments(self, user, kind, pid, cursor, count):
        from .comments import tiktok_comments
        return tiktok_comments(user, pid, cursor, count)

    def go_on(self, extractor, user):
        reuse_profile_page(extractor, user)

    def messages(self, extractor):
        status, check = [], getattr(extractor, "_check_status_code", None)

        def spy(detail, *args):
            status.append(detail.get("statusCode"))
            return check(detail, *args)
        if check:
            extractor._check_status_code = spy
        yield from extractor
        if status and status[-1] == 10204:
            raise PostGone
        if status and status[-1] == 10222:
            raise PrivateProfile

    def facts(self, pid, meta):
        poi = meta.get("poi")
        return {"id": pid, "user": str(meta.get("user") or "").lower(), "date": date_from_id(pid),
                "description": meta.get("desc") or "", "music": _tiktok_music(meta),
                "location": poi.get("name") if isinstance(poi, dict) else None,
                "cover": tiktok_meta(meta.get("user"), pid, meta)["cover"]}

    def story_id(self, meta):
        return meta.get("id")

    def sound(self, pid, meta):
        if not isinstance(meta.get("music"), dict):
            return None, None
        return extract_tiktok_audio(pid, meta), _tiktok_music(meta)

    def finish(self, item, meta):
        if item["kind"] == "video" and (fallback := h264_url(meta.get("video"))):
            item["h264_url"] = fallback
