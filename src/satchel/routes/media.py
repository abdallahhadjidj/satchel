"""Media preview, streaming and sounds."""

import re
import secrets

from flask import Blueprint, Response, abort, jsonify, request

from .. import platforms
from ..config import PLATFORMS, SECTIONS
from ..delivery import (
    _can_redirect_cdn,
    _proxy_stream_response,
    _redirect_cdn,
    _stream_item,
    _try_stream_avatar,
    warm_video,
)
from ..gdl import ScrapeError
from ..helpers import clean_user, fail, log, timed
from ..media import open_media_stream, stream_media_list
from ..resolve import (
    get_audio_info,
    resolve_audio,
    resolve_instagram_avatar_urls,
    resolve_media,
)
from ..state import (
    AUDIO_META,
    AVATARS,
    COVERS,
    DIRECT_AUDIO,
    POST_FACTS,
    SCREENSHOTS,
    remember,
)

MOST_SCREENSHOT = 64 * 1024 ** 2     # bytes; a PNG in 4K stays below
bp = Blueprint("media", __name__)


@bp.route("/stream/<platform>/<user>/<kind>/<pid>/<int:idx>")
def stream_media(platform, user, kind, pid, idx):
    if platform not in PLATFORMS or kind not in SECTIONS or not re.fullmatch(r"[\w-]+", pid):
        abort(404)
    key = clean_user(user)
    dl = bool(request.args.get("dl"))
    return _stream_item(
        platform, key, kind, pid, idx,
        t=request.args.get("t"),
        direct_url=request.args.get("url"),
        as_attachment=dl,
    )


@bp.route("/audio-info/<platform>/<user>/<kind>/<pid>")
def audio_info(platform, user, kind, pid):
    """Lazily resolve background audio metadata for an Instagram carousel opened in the popup."""
    if platform not in PLATFORMS or kind not in SECTIONS or not re.fullmatch(r"[\w-]+", pid):
        abort(404)
    key = clean_user(user)
    try:
        info = get_audio_info(
            platform, key, kind, pid,
            t=request.args.get("t"),
            direct_url=request.args.get("url"),
        )
    except Exception as exc:
        log.info("audio-info failed %s:%s:%s: %s", platform, key, pid, exc)
        return jsonify(success=True, audio=None, music=None)
    return jsonify(success=True, **info)


@bp.route("/audio/<platform>/<user>/<kind>/<pid>")
def stream_audio(platform, user, kind, pid):
    """Stream or download a TikTok/Instagram post's sound directly without writing to disk."""
    if platform not in PLATFORMS or kind not in SECTIONS or not re.fullmatch(r"[\w-]+", pid):
        abort(404)
    key = clean_user(user)
    dl = bool(request.args.get("dl"))
    t = request.args.get("t")
    direct_url = request.args.get("url")
    try:
        found = resolve_audio(platform, key, kind, pid, t=t, direct_url=direct_url)
    except Exception as exc:
        log.warning("audio resolve failed %s:%s:%s: %s", platform, key, pid, exc)
        return fail("audio_failed", "Couldn't resolve this sound", 502)
    if not found:
        return fail("not_found", "No sound found for this post", 404)

    session, url, ext, fname = found
    if _can_redirect_cdn(platform, "audio", is_audio=True, as_attachment=dl):
        return _redirect_cdn(url, max_age=3600)
    range_header = None if dl else request.headers.get("Range")
    upstream = open_media_stream(session, url, range_header=range_header)
    if upstream is not None and upstream.status_code in (403, 410):
        upstream.close()
        try:
            found = resolve_audio(platform, key, kind, pid, t=t,
                                  direct_url=direct_url, force=True)
            if found:
                session, url, ext, fname = found
                upstream = open_media_stream(session, url, range_header=range_header)
        except Exception as exc:
            log.warning("audio re-resolve failed %s:%s:%s: %s", platform, key, pid, exc)
            upstream = None
    if upstream is None or upstream.status_code >= 400:
        if upstream is not None:
            upstream.close()
        return fail("stream_failed", "Couldn't stream this sound", 502)

    default_mt = "audio/mp4" if ext == "m4a" else "audio/mpeg"
    upstream_ct = (upstream.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
    force_mt = "audio/mp4" if (ext == "m4a" or upstream_ct == "video/mp4") else None
    return _proxy_stream_response(
        upstream,
        default_mimetype=default_mt,
        filename=fname,
        as_attachment=dl,
        cache_control="private, max-age=86400, immutable" if not dl else None,
        force_mimetype=force_mt,
    )


@bp.route("/prepare/<platform>/<user>/<kind>/<pid>", methods=["POST"])
def prepare(platform, user, kind, pid):
    """Resolve direct CDN URLs in memory and serve via /stream/ with zero disk writes."""
    if platform not in PLATFORMS or kind not in SECTIONS or not re.fullmatch(r"[\w-]+", pid):
        abort(404)
    key = clean_user(user)
    direct_url = request.args.get("url") or (request.form.get("url") if request.form else None)
    with timed(f"resolve {platform}:{key}:{kind}"):
        try:
            session, items = resolve_media(
                platform, key, kind, pid, t=request.args.get("t"), direct_url=direct_url
            )
        except Exception as exc:
            log.warning("%s resolve failed %s:%s:%s: %s", platform, key, kind, pid, exc)
            if isinstance(exc, ScrapeError):
                return fail(exc.reason, exc.message, exc.status)
            return fail("not_downloaded", "Couldn't resolve this post", 502)
    if not items:
        return fail("not_downloaded", "Couldn't find media for this post", 502)
    media, ptype = stream_media_list(platform, key, kind, pid, items)
    if request.args.get("codec"):
        warm_video((session, items), platform, key, kind, pid, request.args["codec"], request.args.get("t"), direct_url)
    cache_key = (platform, key, kind, pid)
    has_audio = ptype != "video" and cache_key in DIRECT_AUDIO
    audio = f"/audio/{platform}/{key}/{kind}/{pid}" if has_audio else None
    music = AUDIO_META.get(cache_key) if has_audio else None
    # What was found out about it, for posts that were opened without their list
    facts = POST_FACTS.get((platform, pid)) if kind == "posts" else None
    about = {name: facts[name] for name in ("user", "date", "description")} if facts else None
    return jsonify(success=True, media=media, type=ptype, audio=audio, music=music, complete=True, about=about)


@bp.route("/files/<platform>/<user>/<name>")
def avatar_file(platform, user, name):
    if platform not in PLATFORMS or name != "avatar.jpg":
        abort(404)
    key = clean_user(user)
    use_thumb = request.args.get("size") == "thumb"
    as_attachment = request.args.get("dl") == "1"
    direct = not (as_attachment or request.args.get("proxy"))
    src = AVATARS.get((platform, key))
    if not src:
        try:
            src = platforms.of(platform).avatar(key)
        except Exception as exc:
            log.warning("no picture of %s:%s type=%s", platform, key, type(exc).__name__)
    if src and src[1]:
        urls = [u for u in src[1] if u]
        chosen_urls = list(reversed(urls)) if (use_thumb and len(urls) > 1) else urls
        if direct and chosen_urls:
            return _redirect_cdn(chosen_urls[0], max_age=86400)
        upstream = _try_stream_avatar(src[0], chosen_urls)
        if upstream is not None:
            return _proxy_stream_response(
                upstream, default_mimetype="image/jpeg",
                filename=f"{key}_avatar.jpg", as_attachment=as_attachment,
                cache_control="private, max-age=86400",
            )
    if platform == "instagram":
        try:
            session, urls = resolve_instagram_avatar_urls(key, force=bool(src))
        except Exception as exc:
            log.warning("instagram avatar resolve failed %s: %s", key, exc)
            return fail("avatar_failed", "Couldn't resolve this avatar", 502)
        if urls and direct:
            return _redirect_cdn(urls[0], max_age=86400)
        upstream = _try_stream_avatar(session, urls)
        if upstream is not None:
            return _proxy_stream_response(
                upstream, default_mimetype="image/jpeg",
                filename=f"{key}_avatar.jpg", as_attachment=as_attachment,
                cache_control="private, max-age=86400",
            )
    return fail("avatar_failed", "Couldn't stream this avatar", 502)


@bp.route("/screenshot", methods=["POST"])
def new_screenshot():
    """Hold a picture the page took of a video, until the app around it has saved it."""
    request.max_content_length = MOST_SCREENSHOT
    data = request.get_data()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return fail("not_a_picture", "Couldn't take a screenshot.", 400)
    token = secrets.token_urlsafe(12)
    remember(SCREENSHOTS, token, data, 3)
    return jsonify(success=True, path=f"/screenshot/{token}")


@bp.route("/screenshot/<token>")
def screenshot(token):
    if token not in SCREENSHOTS:
        abort(404)
    return Response(SCREENSHOTS[token], mimetype="image/png", headers={"Cache-Control": "no-store"})


@bp.route("/files/<platform>/<user>/<section>/<name>")
def media_file(platform, user, section, name):
    if platform not in PLATFORMS or section != "thumbs":
        abort(404)
    key = clean_user(user)
    pid = name.rsplit(".", 1)[0]
    if re.fullmatch(r"[\w-]+", pid):
        src = COVERS.get((platform, key, pid))
        if src:
            if not request.args.get("proxy"):
                return _redirect_cdn(src[0], max_age=604800)
            upstream = open_media_stream(src[1], src[0])
            if upstream is not None and upstream.status_code < 400:
                return _proxy_stream_response(
                    upstream, default_mimetype="image/jpeg",
                    cache_control="public, max-age=604800, immutable",
                )
            if upstream is not None:
                upstream.close()
    abort(404)
