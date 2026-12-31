"""HTML pages."""

import re

from flask import Blueprint, abort, redirect, render_template, request, url_for

from ..config import ANY_PLATFORM, APP_NAME, PLATFORMS, TAG_OK, USER_OK, platform_of

bp = Blueprint("pages", __name__)

LINK_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)


@bp.route("/")
def index():
    """Opens the platform used last."""
    last = request.cookies.get("platform")
    return redirect(url_for(".platform_page", platform=last if last in PLATFORMS else "tiktok"))


@bp.route("/<platform>")
def platform_page(platform):
    p = PLATFORMS.get(platform)
    if p is None:
        abort(404)
    return render_template("index.html", app_name=APP_NAME, platform=platform, p=p, platforms=PLATFORMS)


@bp.route(f"/<{ANY_PLATFORM}:platform>/<user>")
def profile_page(platform, user):
    """The address of a profile or a hashtag; the page looks the profile up once it has loaded."""
    if not (USER_OK.fullmatch(user) or TAG_OK.fullmatch(user)):
        abort(404)
    return render_template("index.html", app_name=APP_NAME, platform=platform, p=PLATFORMS[platform],
                           platforms=PLATFORMS, user=user)


@bp.route("/share")
def share():
    """Receives links shared from other apps and opens them on the right page."""
    shared = " ".join(request.args.get(field, "") for field in ("url", "text", "title"))[:2000]
    link = next((url for url in LINK_RE.findall(shared) if platform_of(url)), None)
    query = link or shared.strip()[:200]
    platform = platform_of(link) if link else "tiktok"
    return redirect(url_for(".platform_page", platform=platform, q=query or None))
