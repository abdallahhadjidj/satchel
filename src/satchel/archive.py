"""Profile and selection ZIP generation, plus cleanup of temporary data."""

import json
import os
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

from . import platforms
from .config import (
    CACHE_STALE,
    LISTER_IDLE,
    MAX_ARCHIVE_BYTES,
    MEDIA_DIR,
    MEDIA_TTL,
    PLATFORMS,
    ZIP_DIR,
    ZIP_MAX_POSTS,
    ZIP_TTL,
)
from .gdl import NotFound
from .helpers import log, paths_size, section_dir, timed, touch, user_dir
from .links import section_url
from .listing import all_metas
from .media import build_posts, ensure, open_media_stream
from .resolve import resolve_audio, resolve_instagram_avatar_urls
from .state import (
    AUDIO_META,
    AVATARS,
    DIRECT_AUDIO,
    HIGHLIGHTS_CACHE,
    JOBS,
    JOBS_LOCK,
    LISTERS,
    LISTERS_LOCK,
    POSTS_CACHE,
    PROFILE_CACHE,
    STORIES_CACHE,
    user_lock,
)


class ArchiveTooLarge(ValueError):
    """Raised when the selected media would exceed the configured ZIP ceiling."""


class ArchiveCancelled(Exception):
    """Raised between ZIP entries when the user cancels archive creation."""


def _check_archive_budget(paths):
    paths = [Path(path) for path in paths if Path(path).is_file()]
    # ZIP_STORED adds a local header and central directory record per file.
    estimated_bytes = paths_size(paths) + len(paths) * 2048
    if estimated_bytes > MAX_ARCHIVE_BYTES:
        raise ArchiveTooLarge(
            f"Archive exceeds the {MAX_ARCHIVE_BYTES // (1024 * 1024)} MiB size limit"
        )

def _fetch_avatar_bytes(platform, user):
    """Fetch original full-resolution avatar bytes in memory for embedding in a bulk ZIP."""
    src = AVATARS.get((platform, user))
    if not src:
        try:
            src = resolve_instagram_avatar_urls(user) if platform == "instagram" else platforms.of(platform).avatar(user)
        except Exception:
            return None
    if not src:
        return None
    session, urls = src
    for u in urls or ():
        if not u:
            continue
        upstream = open_media_stream(session, u)
        if upstream is None:
            continue
        try:
            if upstream.status_code >= 400:
                continue
            chunks = []
            size = 0
            for chunk in upstream.iter_content(64 * 1024):
                if not chunk:
                    continue
                size += len(chunk)
                if size > 10 * 1024 * 1024:
                    return None
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            upstream.close()
    return None


def _fetch_audio_bytes(platform, user, kind, pid, url=None, max_bytes=25 * 1024 * 1024):
    """Fetch background audio bytes in memory for a photo/carousel post inside a bulk ZIP."""
    cache_key = (platform, user, kind, pid)
    entry = DIRECT_AUDIO.get(cache_key)
    if entry is None and not (cache_key in AUDIO_META and AUDIO_META[cache_key] is None):
        try:
            entry = resolve_audio(platform, user, kind, pid, direct_url=url)
        except Exception:
            return None, None
    if not entry:
        return None, None
    for attempt in range(2):
        session, audio_url, ext, _name = entry
        upstream = open_media_stream(session, audio_url)
        if upstream is None:
            return None, None
        try:
            if upstream.status_code in (403, 410) and attempt == 0:
                upstream.close()
                try:
                    entry = resolve_audio(platform, user, kind, pid, direct_url=url, force=True)
                except Exception:
                    return None, None
                if not entry:
                    return None, None
                continue
            if upstream.status_code >= 400:
                return None, None
            chunks = []
            size = 0
            for chunk in upstream.iter_content(64 * 1024):
                if not chunk:
                    continue
                size += len(chunk)
                if size > max_bytes:
                    return None, None
                chunks.append(chunk)
            return b"".join(chunks), ext
        finally:
            upstream.close()
    return None, None


def write_zip(path, platform, user, profile, posts, stories_, highlights_=(),
              structure="organized", cancel_check=None):
    root = re.sub(r"[^\w.-]", "_", f"{platform}_{profile.get('username') or user}")
    errors, manifest = [], {"posts": [], "stories": [], "highlights": []}
    tmp_path = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")

    inputs = []
    for section, items in (("posts", posts), ("stories", stories_), ("highlights", highlights_)):
        inputs.extend(section_dir(platform, user, section) / m["name"]
                      for post in items for m in post.get("media", []))
    _check_archive_budget(inputs)
    avatar_bytes = _fetch_avatar_bytes(platform, user)

    try:
        if cancel_check and cancel_check():
            raise ArchiveCancelled
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_STORED) as zf:
            zf.writestr(f"{root}/profile.json",
                        json.dumps({**profile, "avatar": None}, ensure_ascii=False, indent=2))
            if avatar_bytes:
                avatar_arc = "media/avatar.jpg" if structure == "flat" else "avatar.jpg"
                zf.writestr(f"{root}/{avatar_arc}", avatar_bytes)

            for section, items in (("posts", posts), ("stories", stories_), ("highlights", highlights_)):
                for p in items:
                    if cancel_check and cancel_check():
                        raise ArchiveCancelled
                    if section == "highlights":
                        label = re.sub(r"[^\w.-]+", "_", p.get("description") or "highlight")[:40]
                        folder = f"{section}/{label}_{p['id']}"
                    else:
                        folder = f"{section}/{(p.get('date') or 'undated')[:10]}_{p['id']}"
                    files = []
                    if not p["media"]:
                        errors.append(f"{section}/{p['id']}: no media downloaded ({p['url']})")
                    elif (p.get("total") or 0) > len(p["media"]):
                        errors.append(f"{section}/{p['id']}: only {len(p['media'])} of {p['total']} files"
                                      f" downloaded ({p['url']})")
                    for i, m in enumerate(p["media"], 1):
                        if cancel_check and cancel_check():
                            raise ArchiveCancelled
                        src = section_dir(platform, user, section) / m["name"]
                        ext = m["name"].rsplit(".", 1)[-1]
                        if structure == "flat":
                            arc = f"media/{section}_{p['id']}_{i:02d}.{ext}"
                        else:
                            arc = f"{folder}/{i:02d}.{ext}"
                        try:
                            zf.write(src, f"{root}/{arc}")
                            files.append(arc)
                        except OSError as exc:
                            errors.append(f"{arc}: {exc}")
                    audio_arc = None
                    if p.get("type") != "video" and p["media"]:
                        if cancel_check and cancel_check():
                            raise ArchiveCancelled
                        audio_bytes, audio_ext = _fetch_audio_bytes(
                            platform, user, section, p["id"], p.get("url")
                        )
                        if audio_bytes and audio_ext:
                            if structure == "flat":
                                audio_arc = f"media/{section}_{p['id']}_audio.{audio_ext}"
                            else:
                                audio_arc = f"{folder}/audio.{audio_ext}"
                            zf.writestr(f"{root}/{audio_arc}", audio_bytes)
                    stats = ", ".join(f"{k}: {v}" for k, v in (p.get("stats") or {}).items() if v is not None)
                    zf.writestr(f"{root}/{folder}/info.txt",
                                f"url: {p['url']}\ndate: {p.get('date')}\n{stats}\n\n{p.get('description') or ''}\n")
                    entry_manifest = {
                        **{k: p.get(k) for k in ("id", "date", "type", "description", "stats", "url")},
                        "files": files,
                    }
                    if audio_arc:
                        entry_manifest["audio"] = audio_arc
                    manifest[section].append(entry_manifest)

            zf.writestr(f"{root}/manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            if errors:
                zf.writestr(f"{root}/_errors.txt", "\n".join(errors) + "\n")
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return root


def _profile_archive_plan(platform, user, sections, limit, cancel_check):
    hit = PROFILE_CACHE.get(f"{platform}:{user}")
    profile = hit[1] if hit else platforms.of(platform).profile(user)
    if profile["private"]:
        raise RuntimeError("This account is private")

    metas_by_section = {"posts": [], "stories": [], "highlights": []}
    wanted = set(sections or ())
    limit = max(1, min(int(limit or ZIP_MAX_POSTS), ZIP_MAX_POSTS))
    with timed(f"zip listing {platform}:{user}"):
        for section in ("posts", "stories", "highlights"):
            if section not in wanted or section not in PLATFORMS[platform]["sections"]:
                continue
            if cancel_check():
                raise ArchiveCancelled
            try:
                metas_by_section[section] = all_metas(
                    platform, user, section, limit if section == "posts" else None
                )
            except Exception:
                if section == "posts":
                    raise
                metas_by_section[section] = []
    return profile, metas_by_section


def _selection_archive_plan(platform, user, items):
    metas_by_section = {"posts": [], "stories": [], "highlights": []}
    for item in items:
        kind = item["kind"]
        pid = item["id"]
        url = item.get("url") or section_url(platform, user, kind, pid, item.get("type"))
        metas_by_section[kind].append({
            "id": pid, "url": url, "date": item.get("date"),
            "views": item.get("views"), "description": item.get("description") or "",
            "stats": item.get("stats") or {},
            "hint": "photo" if item.get("type") == "photo" else "video",
            "total": item.get("total"), "pinned": bool(item.get("pinned")),
        })
    return {"username": user, "selected_count": len(items)}, metas_by_section


def _forget_files(jid, platform, user):
    """Delete what a ZIP was made of, unless another ZIP of the same profile is being made from it, too."""
    with user_lock(platform, user):
        with JOBS_LOCK:
            shared = any(job["state"] == "running" and job["key"].startswith(f"{platform}:{user}:")
                         for other, job in JOBS.items() if other != jid)
        if not shared:                  # otherwise the last one does it, or prune()
            shutil.rmtree(user_dir(platform, user), ignore_errors=True)


def run_archive_job(jid, platform, user, scope, structure="organized", sections=None,
                    limit=ZIP_MAX_POSTS, items=None):
    """Prepare media and build one profile or selection archive job."""
    def upd(**kw):
        with JOBS_LOCK:
            if jid in JOBS:
                JOBS[jid].update(kw)

    def is_cancelled():
        with JOBS_LOCK:
            return bool(JOBS.get(jid, {}).get("cancelled"))

    try:
        touch(platform, user)
        if scope == "profile":
            upd(phase="listing")
            profile, metas_by_section = _profile_archive_plan(
                platform, user, sections, limit, is_cancelled
            )
        elif scope == "selection":
            profile, metas_by_section = _selection_archive_plan(platform, user, items or [])
        else:
            raise ValueError("Unknown archive scope")

        total = sum(len(entries) for entries in metas_by_section.values())
        upd(total=total, done=0, phase="downloading")
        built_sections = {"posts": [], "stories": [], "highlights": []}
        offset = 0
        for section in ("posts", "stories", "highlights"):
            metas = metas_by_section[section]
            if not metas:
                continue
            if is_cancelled():
                upd(state="cancelled", phase="cancelled", error="Download cancelled")
                return
            upd(phase="downloading", section=section)
            have = ensure(
                platform, user, section, metas,
                lambda n, base=offset: upd(done=base + n), cancel_check=is_cancelled,
            )
            if is_cancelled():
                upd(state="cancelled", phase="cancelled", error="Download cancelled")
                return
            built_sections[section] = build_posts(platform, user, section, metas, have)
            offset += len(metas)
            upd(done=offset, section=section)

        if is_cancelled():
            upd(state="cancelled", phase="cancelled", error="Download cancelled")
            return

        upd(phase="packing")
        zpath = ZIP_DIR / f"{jid}.zip"
        with timed(f"job={jid} zip {scope} {platform}:{user}"):
            root = write_zip(
                zpath, platform, user, profile,
                built_sections["posts"], built_sections["stories"], built_sections["highlights"],
                structure=structure, cancel_check=is_cancelled,
            )
        _forget_files(jid, platform, user)
        suffix = f"_selected_{total}" if scope == "selection" else ""
        upd(state="done", phase="done", path=str(zpath), name=f"{root}{suffix}.zip")

    except ArchiveCancelled:
        upd(state="cancelled", phase="cancelled", error="Download cancelled")
    except NotFound:
        upd(state="error", phase="error", error="This account does not exist")
    except ArchiveTooLarge as exc:
        upd(state="error", phase="error", error=str(exc))
    except Exception as exc:
        log.warning("archive job failed id=%s scope=%s %s:%s: %s", jid, scope, platform, user, exc)
        upd(state="error", phase="error", error=str(exc)[:200] or "Download failed")


def prune():
    now = time.time()
    if MEDIA_DIR.is_dir():
        for plat in MEDIA_DIR.iterdir():
            if not plat.is_dir():
                continue
            for ud in plat.iterdir():
                if (now - ud.stat().st_mtime > MEDIA_TTL
                        and not user_lock(plat.name, ud.name).locked()):
                    shutil.rmtree(ud, ignore_errors=True)
    for z in ZIP_DIR.glob("*.zip"):
        if now - z.stat().st_mtime > ZIP_TTL:
            z.unlink(missing_ok=True)
    with JOBS_LOCK:
        for jid in [i for i, j in JOBS.items()
                    if j["state"] != "running" and now - j["created"] > ZIP_TTL]:
            del JOBS[jid]
    with LISTERS_LOCK:
        for k in [k for k, l in LISTERS.items() if now - l.last > LISTER_IDLE]:
            LISTERS.pop(k).cancel()
    for d in (PROFILE_CACHE, POSTS_CACHE, STORIES_CACHE, HIGHLIGHTS_CACHE):
        for k in [k for k, v in d.items() if now - v[0] > CACHE_STALE]:
            d.pop(k, None)


def prune_loop():
    while True:
        try:
            prune()
        except Exception as exc:
            log.warning("prune failed: %s", exc)
        time.sleep(600)
