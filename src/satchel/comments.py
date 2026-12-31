"""One page of comments for a post."""

from gallery_dl.extractor.message import Message

from . import platforms
from .gdl import gdl
from .helpers import to_int
from .items import _format_ts, _pick_url, _safe_http_url
from .links import post_url
from .state import IG_MEDIA_IDS, remember


def fetch_comments(platform, user, kind, pid, cursor=None, count=20):
    """Fetch one page of comments for a post (never cached to disk)."""
    return platforms.of(platform).comments(user, kind, pid, cursor, max(1, min(int(count or 20), 50)))


def tiktok_comments(user, pid, cursor, count):
    ex = gdl("tiktok", f"https://www.tiktok.com/@{user}/posts")
    cur = str(cursor or "0")
    r = ex.request(
        "https://www.tiktok.com/api/comment/list/",
        params={"aweme_id": pid, "count": count, "cursor": cur, "aid": "1988"},
        headers={"Referer": post_url("tiktok", user, pid)},
    )
    data = r.json()
    raw_list = data.get("comments") or []
    comments = []
    for c in raw_list:
        if not isinstance(c, dict):
            continue
        u = c.get("user") if isinstance(c.get("user"), dict) else {}
        av = _pick_url(u.get("avatar_thumb")) or _pick_url(u.get("avatar_medium"))
        comments.append({
            "id": str(c.get("cid") or ""),
            "user": u.get("unique_id") or u.get("nickname") or "user",
            "avatar": av,
            "text": c.get("text") or "",
            "likes": to_int(c.get("digg_count")),
            "replies": to_int(c.get("reply_comment_total")),
            "date": _format_ts(c.get("create_time")),
        })
    has_more = bool(data.get("has_more"))
    next_cursor = str(data.get("cursor")) if has_more and data.get("cursor") is not None else None
    return {"comments": comments, "cursor": next_cursor, "has_more": has_more}


def instagram_comments(user, pid, cursor, count):
    key = user.lower()
    # Instagram comments API needs the numeric media_id.
    media_id = IG_MEDIA_IDS.get((key, pid))
    if not media_id and pid.isdigit():
        media_id = pid
    ex = gdl("instagram", post_url("instagram", user, pid))
    if not media_id:
        for msg in ex:
            if msg[0] in (Message.Directory, Message.Url) and len(msg) >= 2:
                meta = next((m for m in reversed(msg) if isinstance(m, dict)), {})
                mid = meta.get("post_id") or meta.get("media_id")
                if mid and str(mid).isdigit():
                    media_id = str(mid)
                    remember(IG_MEDIA_IDS, (key, pid), media_id, 10000)
                    break
    if not media_id:
        raise LookupError("Couldn't find Instagram media ID for comments")

    params = {"can_support_threading": "true", "permalink_enabled": "false"}
    if cursor:
        params["min_id"] = str(cursor)
    r = ex.session.get(
        f"https://www.instagram.com/api/v1/media/{media_id}/comments/",
        params=params,
        headers={
            "Referer": post_url("instagram", user, pid),
            "X-IG-App-ID": "936619743392459",
            "X-Requested-With": "XMLHttpRequest",
        },
        timeout=20,
    )
    if r.status_code >= 400:
        raise ValueError(f"Instagram returned HTTP {r.status_code}")
    data = r.json()
    raw_list = data.get("comments") or []
    comments = []
    for c in raw_list:
        if not isinstance(c, dict):
            continue
        u = c.get("user") if isinstance(c.get("user"), dict) else {}
        comments.append({
            "id": str(c.get("pk") or c.get("id") or ""),
            "user": u.get("username") or "user",
            "avatar": _safe_http_url(u.get("profile_pic_url")),
            "text": c.get("text") or "",
            "likes": to_int(c.get("comment_like_count")),
            "replies": to_int(c.get("child_comment_count")),
            "date": _format_ts(c.get("created_at_utc") or c.get("created_at")),
        })
    next_cursor = data.get("next_min_id")
    has_more = bool(data.get("has_more_comments") and next_cursor)
    return {"comments": comments, "cursor": next_cursor, "has_more": has_more}
