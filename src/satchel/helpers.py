"""Shared helper utilities."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from flask import abort, g, has_request_context, jsonify

from .config import MEDIA_DIR, USER_OK

log = logging.getLogger("satchel.app")


@contextmanager
def timed(label: str) -> Iterator[None]:
    """Log how long a stage took (grep the log for 'timing')."""
    t0 = time.perf_counter()
    try:
        yield
    finally:
        dt = time.perf_counter() - t0
        if dt >= 0.05:
            request_id = getattr(g, "request_id", "-") if has_request_context() else "-"
            log.info("timing request_id=%s operation=%s duration_ms=%d", request_id, label, round(dt * 1000))


def fail(reason: str, error: str, status: int) -> Any:
    return jsonify(success=False, reason=reason, error=error), status


def directory_size(root: str | Path) -> int:
    """Return the bytes in regular files below root without following symlinks."""
    root = Path(root)
    if not root.is_dir():
        return 0
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        dirs[:] = [name for name in dirs if not (current_path / name).is_symlink()]
        for name in files:
            path = current_path / name
            try:
                if not path.is_symlink():
                    total += path.stat().st_size
            except OSError:
                continue
    return total


def paths_size(paths: Iterable[str | Path]) -> int:
    """Return the combined size of existing regular files in paths."""
    total = 0
    for path in paths:
        try:
            path = Path(path)
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def date_from_id(pid: str) -> str:
    """TikTok post IDs embed the upload time (unix seconds) in the top bits."""
    return datetime.fromtimestamp(int(pid) >> 32, tz=UTC).isoformat()


def to_int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def clean_user(user: str) -> str:
    if not USER_OK.fullmatch(user or ""):
        abort(400)
    return user.lower()


def user_dir(platform: str, key: str) -> Path:
    return MEDIA_DIR / platform / key


def section_dir(platform: str, key: str, section: str) -> Path:
    return user_dir(platform, key) / section


def discard(path):
    """Delete a file if it is there. Windows refuses while it is being read; cleaning up finds it later."""
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        log.info("still in use name=%s", path.name)


def touch(platform: str, key: str) -> None:
    d = MEDIA_DIR / platform / key
    d.mkdir(parents=True, exist_ok=True)
    os.utime(d, None)
