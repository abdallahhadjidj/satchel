"""Send media to the page: redirect to the CDN when possible, proxy otherwise."""

import re
from urllib.parse import quote

from flask import Response, current_app, redirect, request

from . import videos
from .config import PLATFORMS
from .helpers import fail, log
from .media import open_media_stream
from .resolve import resolve_media
from .state import STREAM_SLOTS


def _can_redirect_cdn(platform, item_kind, is_audio=False, as_attachment=False):
    """True when the browser can load the signed CDN URL directly without server upload."""
    if as_attachment or request.args.get("proxy"):
        return False
    return ("audio" if is_audio else item_kind) in PLATFORMS[platform]["direct"]


def _redirect_cdn(url, max_age=3600):
    resp = redirect(url, code=302)
    resp.headers["Cache-Control"] = f"private, max-age={max_age}"
    return resp


def _proxy_stream_response(upstream, default_mimetype="application/octet-stream",
                           filename=None, as_attachment=False, cache_control=None,
                           force_mimetype=None):
    """Stream an open upstream HTTP response straight to the client and close it cleanly."""
    if not STREAM_SLOTS.acquire(timeout=15):
        upstream.close()
        return fail("busy", "Too many active streams. Please retry shortly.", 429)
    content_type = force_mimetype or upstream.headers.get("Content-Type") or default_mimetype
    headers = {}
    for h in ("Content-Length", "Content-Range", "Accept-Ranges"):
        val = upstream.headers.get(h)
        if val:
            headers[h] = val
    if as_attachment and filename:
        cleaned = re.sub(r'[^\w.-]+', "_", filename).strip("_") or "download"
        ascii_name = re.sub(r'[^A-Za-z0-9._-]+', "_", cleaned).strip("._-")
        if not ascii_name or ascii_name.startswith(".") or "." not in ascii_name:
            ext = cleaned.rsplit(".", 1)[-1] if "." in cleaned else "bin"
            ext = re.sub(r'[^A-Za-z0-9]+', "", ext) or "bin"
            ascii_name = f"audio.{ext}" if force_mimetype and force_mimetype.startswith("audio/") else f"download.{ext}"
        if cleaned == ascii_name:
            headers["Content-Disposition"] = f'attachment; filename="{ascii_name}"'
        else:
            headers["Content-Disposition"] = (
                f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(cleaned, safe="")}'
            )
    if cache_control:
        headers["Cache-Control"] = cache_control

    def finish():
        upstream.close()
        STREAM_SLOTS.release()

    response = Response(
        () if request.method == "HEAD" else upstream.iter_content(256 * 1024),
        status=upstream.status_code,
        mimetype=content_type.split(";", 1)[0].strip() or default_mimetype,
        headers=headers,
    )
    if request.method == "HEAD":        # its body is never asked for, and neither is its end announced
        finish()
    else:
        response.call_on_close(finish)  # also when the page left before the first piece was sent
    return response


def _keeps_videos(item):
    """Only on a computer. Instagram's are loaded by the page itself, except for a screenshot."""
    return current_app.config["DEVICE"] == "computer" and item["kind"] == "video"


def _opener(found, platform, key, kind, pid, idx, wanted, t, direct_url):
    """Returns a function that opens one file of a post that was `found`, and reads the post again if its link has expired."""
    def open_at(range_header):
        session, items = found
        item = items[idx]
        upstream = open_media_stream(session, item.get(wanted) or item["url"], range_header=range_header)
        if upstream is None or upstream.status_code not in (403, 410):
            return upstream
        upstream.close()
        try:
            session, items = resolve_media(platform, key, kind, pid, t=t, direct_url=direct_url, force=True)
            return open_media_stream(session, items[idx].get(wanted) or items[idx]["url"], range_header=range_header) \
                if idx < len(items) else None
        except Exception as exc:
            log.warning("%s re-resolve failed %s:%s:%s: %s", platform, key, kind, pid, exc)
            return None
    return open_at


def warm_video(found, platform, key, kind, pid, codec, t=None, direct_url=None):
    """Begin to load the video of a post that is being opened, in the codec its page plays."""
    if platform == "tiktok" and found[1] and _keeps_videos(found[1][0]):
        wanted = "h264_url" if codec == "h264" else "url"
        videos.warm((platform, key, kind, pid, 0, wanted), _opener(found, platform, key, kind, pid, 0, wanted, t, direct_url))


def _stream_item(platform, key, kind, pid, idx, t=None, direct_url=None,
                 as_attachment=False):
    """Redirect or stream one media item from the platform's CDN without writing to disk."""
    try:
        session, items = resolve_media(platform, key, kind, pid, t=t, direct_url=direct_url)
    except Exception as exc:
        log.warning("%s resolve failed %s:%s:%s: %s", platform, key, kind, pid, exc)
        return fail("not_downloaded", "Couldn't resolve this post", 502)
    if not items or idx < 0 or idx >= len(items):
        return fail("not_found", "Media item not found", 404)

    item = items[idx]
    wanted = "h264_url" if request.args.get("codec") == "h264" else "url"
    target_url = item.get(wanted) or item["url"]

    if _can_redirect_cdn(platform, item["kind"], as_attachment=as_attachment):
        return _redirect_cdn(target_url, max_age=3600)

    open_at = _opener((session, items), platform, key, kind, pid, idx, wanted, t, direct_url)
    if _keeps_videos(item):
        found = videos.answer(videos.video((platform, key, kind, pid, idx, wanted), open_at),
                              None if as_attachment else request.headers.get("Range"))
        if found:
            status, headers, body = found
            if as_attachment:
                headers["Content-Disposition"] = f'attachment; filename="{item["name"]}"'
            return Response(body, status=status, mimetype="video/mp4",
                            headers={**headers, "Cache-Control": "private, max-age=86400, immutable"})
    upstream = open_at(None if as_attachment else request.headers.get("Range"))
    if upstream is None or upstream.status_code >= 400:
        if upstream is not None:
            upstream.close()
        return fail("stream_failed", "Couldn't stream media from source", 502)

    default_mt = "video/mp4" if item["kind"] == "video" else "image/jpeg"
    return _proxy_stream_response(
        upstream,
        default_mimetype=default_mt,
        filename=item["name"],
        as_attachment=as_attachment,
        cache_control="private, max-age=86400, immutable" if not as_attachment else None,
    )


def _try_stream_avatar(session, urls):
    for u in urls or ():
        if not u:
            continue
        upstream = open_media_stream(session, u)
        if upstream is not None and upstream.status_code < 400:
            return upstream
        if upstream is not None:
            upstream.close()
    return None
