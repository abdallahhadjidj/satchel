"""Search, listing and comment endpoints."""

import re

from flask import Blueprint, abort, jsonify, request

from ..base import LATEST
from ..comments import fetch_comments
from ..config import (
    MAX_POST_OFFSET,
    MAX_SECTION_ITEMS,
    PAGE,
    PLATFORMS,
    SECTIONS,
    TAG_OK,
    USER_OK,
)
from ..gdl import ScrapeError
from ..helpers import clean_user, fail, log, timed, to_int, touch
from ..links import detect_cross_platform, expand_short_url, parse_direct_url
from ..lookup import cached, compute_posts, compute_profile
from ..media import page_posts
from ..state import HIGHLIGHTS_CACHE, POSTS_CACHE, PROFILE_CACHE, STORIES_CACHE

bp = Blueprint("profiles", __name__)


def request_user(platform, raw=None):
    """The username from the posted form (a name, @name or profile link) or from `raw`, or None."""
    cfg = PLATFORMS.get(platform)
    if cfg is None:
        abort(404)
    raw = raw or request.form.get("url", "").strip()
    m = re.search(cfg["user_re"], raw)
    user = (m.group(1) or m.group(2)) if m else None
    if not user:
        fm = re.fullmatch(r"@?([\w.-]+)", raw)
        user = fm.group(1) if fm else None
    return user if user and USER_OK.fullmatch(user) else None


@bp.route("/profile/<platform>", methods=["POST"])
def profile_route(platform):
    """Step 1 of a search: detect direct post URLs immediately, or return the profile card."""
    if platform not in PLATFORMS:
        abort(404)
    raw = expand_short_url(request.form.get("url", "").strip())
    if raw is None:
        return fail("not_found", "This short link couldn't be opened. It may have expired.", 404)
    direct = parse_direct_url(raw)
    if direct:
        return jsonify(success=True, mode="direct", direct=direct)
    cross = detect_cross_platform(platform, raw)
    if cross:
        return jsonify(success=True, mode="switch", platform=cross["platform"], user=cross["user"])
    user = request_user(platform, raw)
    if not user:
        return fail("invalid_input", "Enter a username, profile link, or post URL", 400)
    try:
        profile = cached(PROFILE_CACHE, f"{platform}:{user.lower()}",
                         lambda: compute_profile(platform, user))
    except ScrapeError as e:
        return fail(e.reason, e.message, e.status)
    touch(platform, user.lower())
    return jsonify(success=True, mode="profile", profile=profile, private=profile["private"])


@bp.route("/posts/<platform>", methods=["POST"])
def posts_route(platform):
    """Step 2 of a search: the first page of posts (never cached when empty)."""
    if platform not in PLATFORMS:
        abort(404)
    raw = request.form.get("url", "").strip()
    if parse_direct_url(raw):
        return jsonify(success=True, mode="direct", posts=[], has_more=False)
    user = request_user(platform)
    if not user:
        return fail("invalid_input", "Enter a username, profile link, or post URL", 400)
    try:
        profile = cached(PROFILE_CACHE, f"{platform}:{user.lower()}",
                         lambda: compute_profile(platform, user))
    except ScrapeError as e:
        return fail(e.reason, e.message, e.status)
    if profile["private"]:
        return jsonify(success=True, posts=[], has_more=False)
    try:
        posts, more = cached(POSTS_CACHE, f"{platform}:{user.lower()}",
                             lambda: compute_posts(platform, user),
                             keep=lambda v: bool(v[0]))
    except ScrapeError as e:
        return fail(e.reason, e.message, e.status)
    return jsonify(success=True, posts=posts, has_more=more)


@bp.route("/tag/<platform>")
def tag_route(platform):
    """A page of the posts with a hashtag, or with all of several, whoever posted them."""
    if platform not in PLATFORMS:
        abort(404)
    tag = request.args.get("tag", "").lower()
    offset = min(max(to_int(request.args.get("offset")) or 0, 0), MAX_POST_OFFSET)
    if not TAG_OK.fullmatch(tag):
        return fail("invalid_input", "A hashtag has only letters, numbers and underscores.", 400)
    if request.args.get("order") == "latest":
        tag += LATEST
    if not PLATFORMS[platform]["tags"]:
        return fail("no_tags", f"{PLATFORMS[platform]['name']} doesn't show Satchel the posts of a hashtag.", 404)
    try:
        if offset:
            posts, more = page_posts(platform, tag, "posts", offset, PAGE)
        else:
            posts, more = cached(POSTS_CACHE, f"{platform}:{tag}", lambda: compute_posts(platform, tag), keep=lambda v: bool(v[0]))
    except ScrapeError as e:
        return fail(e.reason, e.message, e.status)
    except Exception as exc:
        log.warning("more failed %s:%s: %s", platform, tag, exc)
        return fail("listing_failed", "Couldn't load more posts", 502)
    return jsonify(success=True, posts=posts, has_more=more and offset + len(posts) < MAX_POST_OFFSET)


@bp.route("/more/<platform>")
def more(platform):
    if platform not in PLATFORMS:
        abort(404)
    user = clean_user(request.args.get("user", "").strip())
    offset = min(max(to_int(request.args.get("offset")) or 0, 0), MAX_POST_OFFSET)
    if offset >= MAX_POST_OFFSET:
        return jsonify(success=True, posts=[], has_more=False)

    touch(platform, user)
    try:
        posts, has_more = page_posts(platform, user, "posts", offset, PAGE)
    except Exception as exc:
        log.warning("more failed %s:%s: %s", platform, user, exc)
        return fail("listing_failed", "Couldn't load more posts", 502)
    has_more = has_more and offset + len(posts) < MAX_POST_OFFSET
    return jsonify(success=True, posts=posts, has_more=has_more)


@bp.route("/section/<platform>/<user>/<kind>")
def section(platform, user, kind):
    """Stories (all at once) or highlights (?offset=&limit=)."""
    if platform not in PLATFORMS or kind not in ("stories", "highlights"):
        abort(404)
    if kind not in PLATFORMS[platform]["sections"]:
        return jsonify(success=True, items=[], has_more=False)
    user = clean_user(user)

    if kind == "stories":
        store, offset, limit = STORIES_CACHE, 0, MAX_SECTION_ITEMS
    else:
        store = HIGHLIGHTS_CACHE
        offset = max(to_int(request.args.get("offset")) or 0, 0)
        limit = min(max(to_int(request.args.get("limit")) or 12, 1), 50)
    try:
        items, has_more = cached(
            store, f"{platform}:{user}:{offset}:{limit}",
            lambda: page_posts(platform, user, kind, offset, limit, fresh=offset == 0),
            keep=lambda v: kind == "stories" or bool(v[0]),
        )
    except ScrapeError as e:
        return fail(e.reason, e.message, e.status)
    except Exception as exc:
        log.warning("%s listing failed %s:%s: %s", kind, platform, user, exc)
        return fail(f"{kind}_failed", f"Couldn't load {kind}", 502)
    return jsonify(success=True, items=items, has_more=has_more)


@bp.route("/comments/<platform>/<user>/<kind>/<pid>")
def post_comments(platform, user, kind, pid):
    """Lazy paginated comments for a post."""
    if platform not in PLATFORMS or kind not in SECTIONS or not re.fullmatch(r"[\w-]+", pid):
        abort(404)
    key = clean_user(user)
    cursor = request.args.get("cursor") or None
    count = min(max(to_int(request.args.get("count")) or 20, 1), 50)
    try:
        with timed(f"comments {platform}:{key}:{pid}"):
            data = fetch_comments(platform, key, kind, pid, cursor=cursor, count=count)
    except Exception as exc:
        log.warning("comments %s:%s:%s failed: %s", platform, key, pid, exc)
        return fail("comments_failed", "Couldn't load comments right now.", 502)
    return jsonify(success=True, **data)
