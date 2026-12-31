"""Only the window that started this server may use it.

Other programs on the device can reach 127.0.0.1 too, and every lookup runs with the owner's own
TikTok and Instagram sessions. So each launch makes a new random key, and requests need a session
cookie signed with it. The app puts that cookie into its own window and nowhere else.
"""

from __future__ import annotations

import secrets

from flask import request, session

from .helpers import fail

COOKIE = "satchel"


def session_cookie(app) -> str:
    """The cookie that lets a window in, as a Set-Cookie value."""
    value = app.session_interface.get_signing_serializer(app).dumps({"window": True})
    return f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Lax"


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


def _csrf_ok(submitted: str | None) -> bool:
    expected = session.get("csrf")
    return bool(expected and submitted) and secrets.compare_digest(str(submitted).encode(), expected.encode())


def guard():
    if request.endpoint == "static":
        return None
    if session.get("window") is not True:
        return fail("signed_out", "Close Satchel and open it again to continue.", 401)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not _csrf_ok(request.headers.get("X-CSRF-Token")):
        return fail("bad_token", "This page is out of date. Open it again.", 403)
    return None


def init_app(app) -> None:
    app.secret_key = secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_NAME=COOKIE, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    app.jinja_env.globals.update(csrf_token=csrf_token)
    app.before_request(guard)
