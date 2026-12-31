"""ZIP archive jobs."""

import re
import secrets
import threading
import time
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file

from ..archive import run_archive_job
from ..config import MAX_JOBS, PLATFORMS, SECTIONS, ZIP_MAX_POSTS
from ..helpers import clean_user, fail, log, to_int
from ..links import safe_target_url
from ..state import JOBS, JOBS_LOCK

bp = Blueprint("archives", __name__)


def _start_archive(platform, user, body, forced_scope=None):
    if platform not in PLATFORMS:
        abort(404)
    if not isinstance(body, dict):
        body = {}
    user = clean_user(user)
    scope = forced_scope or body.get("scope", "profile")
    if scope not in ("profile", "selection"):
        return fail("invalid_input", "Choose a valid archive scope", 400)
    structure = body.get("structure", "organized")
    if structure not in ("organized", "flat"):
        return fail("invalid_input", "Choose a valid ZIP layout", 400)

    sections = []
    items = []
    limit = ZIP_MAX_POSTS
    if scope == "profile":
        raw_sections = body.get("sections")
        sections = list(dict.fromkeys(
            s for s in raw_sections if isinstance(s, str) and s in SECTIONS
        )) if isinstance(raw_sections, list) else list(SECTIONS)
        if not sections:
            return fail("invalid_input", "Select at least one section to download", 400)
        limit = min(max(to_int(body.get("limit")) or ZIP_MAX_POSTS, 1), ZIP_MAX_POSTS)
        key = f"{platform}:{user}:profile:{','.join(sorted(set(sections)))}:{limit}:{structure}"
    else:
        raw_items = body.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            return fail("invalid_input", "Select at least one item to download", 400)
        if len(raw_items) > 100:
            return fail("invalid_input", "Select at most 100 items at once", 400)
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "")
            kind = str(item.get("kind") or "posts")
            if not re.fullmatch(r"[\w-]+", pid) or kind not in SECTIONS:
                continue
            items.append({
                "id": pid, "kind": kind,
                "url": safe_target_url(platform, item.get("url")),
                "type": item.get("type") if isinstance(item.get("type"), str) else None,
                "date": item.get("date") if isinstance(item.get("date"), str) else None,
                "views": to_int(item.get("views")),
                "description": str(item.get("description") or "")[:500],
                "stats": item.get("stats") if isinstance(item.get("stats"), dict) else {},
                "total": to_int(item.get("total")), "pinned": bool(item.get("pinned")),
            })
        if not items:
            return fail("invalid_input", "No valid items selected", 400)
        key = None

    with JOBS_LOCK:
        running = [(j_id, j) for j_id, j in JOBS.items() if j["state"] == "running"]
        if key is not None:
            for j_id, j in running:
                if j["key"] == key:
                    return jsonify(success=True, job=j_id)
        if len(running) >= MAX_JOBS:
            return fail("busy", "Too many downloads running, try again in a minute", 429)
        jid = secrets.token_urlsafe(8)
        JOBS[jid] = {"key": key or f"{platform}:{user}:selection:{jid}",
                     "state": "running", "phase": "listing" if scope == "profile" else "downloading",
                     "done": 0, "total": len(items) if scope == "selection" else 0, "cancelled": False,
                     "error": None, "path": None, "name": None, "created": time.time()}

    threading.Thread(
        target=run_archive_job,
        args=(jid, platform, user, scope, structure, sections, limit, items), daemon=True,
    ).start()
    log.info("archive job started id=%s scope=%s platform=%s user=%s items=%d",
                    jid, scope, platform, user, len(items))
    return jsonify(success=True, job=jid)


@bp.route("/start-archive/<platform>/<user>", methods=["POST"])
def archive_start(platform, user):
    return _start_archive(platform, user, request.get_json(silent=True) or {})


@bp.route("/download/status/<jid>")
def download_status(jid):
    with JOBS_LOCK:
        j = JOBS.get(jid)
        if j is None:
            abort(404)
        return jsonify(state=j["state"], phase=j.get("phase", ""), done=j["done"],
                       total=j["total"], section=j.get("section"), error=j["error"])


@bp.route("/download/cancel/<jid>", methods=["POST"])
def download_cancel(jid):
    with JOBS_LOCK:
        j = JOBS.get(jid)
        if j is None:
            abort(404)
        j["cancelled"] = True
        if j["state"] == "running":
            j["phase"] = "cancelling"
    return jsonify(success=True)


@bp.route("/download/file/<jid>")
def download_file(jid):
    with JOBS_LOCK:
        j = JOBS.get(jid)
        if j is None or j["state"] != "done" or not j.get("path"):
            abort(404)
        path, name = j["path"], j["name"]
    if not Path(path).exists():
        abort(404)
    return send_file(path, as_attachment=True, download_name=name,
                     mimetype="application/zip")
