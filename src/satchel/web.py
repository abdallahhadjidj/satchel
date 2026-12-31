"""Request lifecycle: ids, security headers and logging."""

import hashlib
import json
import secrets
import time
from pathlib import Path

from flask import g, render_template, request, url_for

from .config import APP_NAME, MEDIA_HOSTS, PLATFORMS, for_pages, names
from .helpers import fail, log


def _begin_request_log():
    g.request_id = secrets.token_hex(4)
    g.request_started = time.perf_counter()


_CDN_CSP_HOSTS = " ".join(f"https://*.{host}" for host in MEDIA_HOSTS)


def _finish_request_log(response):
    request_id = getattr(g, "request_id", "-")
    started = getattr(g, "request_started", time.perf_counter())
    duration_ms = round((time.perf_counter() - started) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Instagram redirects video/audio requests that carry a foreign Referer to a dead
    # host, which used to push every play through this server. Never send one.
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        f"img-src 'self' data: blob: {_CDN_CSP_HOSTS}; "
        f"media-src 'self' blob: {_CDN_CSP_HOSTS}; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    if request.endpoint == "static" and (request.args.get("v") or request.path.endswith(".woff2")):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif response.mimetype == "text/html":
        response.headers["Cache-Control"] = "private, no-cache"

    quiet_asset = request.path.startswith(("/static/", "/files/"))
    if not quiet_asset or response.status_code >= 400:
        message = (
            "request id=%s method=%s path=%s endpoint=%s status=%d duration_ms=%d"
        )
        args = (request_id, request.method, request.path,
                (request.endpoint or "unmatched").rsplit(".", 1)[-1], response.status_code, duration_ms)
        if response.status_code >= 500:
            log.error(message, *args)
        elif response.status_code >= 400:
            log.warning(message, *args)
        else:
            log.info(message, *args)

    return response


def request_too_large(_error):
    return fail("request_too_large", "Request body is larger than the 1 MB limit", 413)


def internal_server_error(error):
    original = getattr(error, "original_exception", None)
    if original is not None:
        log.error("unhandled request error request_id=%s", getattr(g, "request_id", "-"),
                         exc_info=(type(original), original, original.__traceback__))
    else:
        log.error("internal server error request_id=%s", getattr(g, "request_id", "-"))
    if request.path.startswith(("/profile/", "/posts/", "/more/", "/section/", "/prepare/", "/download/", "/start-archive/", "/start-download")):
        return fail("internal_error", "An unexpected server error occurred", 500)
    return render_template("error.html", app_name=APP_NAME, request_id=getattr(g, "request_id", "-")), 500


def init_app(app):
    versions = {}

    def asset(filename):
        """URL of a static file, versioned by content so browsers can cache it for good."""
        path = Path(app.static_folder) / filename
        stamp = path.stat().st_mtime_ns
        if versions.get(filename, (None,))[0] != stamp:
            versions[filename] = (stamp, hashlib.blake2b(path.read_bytes(), digest_size=6).hexdigest())
        return url_for("static", filename=filename, v=versions[filename][1])

    app.jinja_env.globals.update(asset=asset, platforms=PLATFORMS, sites=json.dumps(for_pages()), platform_names=names)
    app.before_request(_begin_request_log)
    app.after_request(_finish_request_log)
    app.register_error_handler(413, request_too_large)
    app.register_error_handler(500, internal_server_error)
