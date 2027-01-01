"""Saves files from Satchel's server into the Downloads folder."""

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


class Refused(Exception):
    """The server's own explanation of why it has no file."""


def free_path(folder: Path, name: str) -> Path:
    """`name` in `folder`, numbered if that file exists already."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).lstrip(".").rstrip(". ") or "file"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.IGNORECASE):       # devices, on Windows
        name = f"_{name}"
    path, count = folder / name, 0
    while path.exists():
        count += 1
        path = folder / f"{Path(name).stem} ({count}){Path(name).suffix}"
    return path


class Saver:
    def __init__(self, address: str, cookie: str, folder: Path):
        self.address, self.folder = address, folder
        self.cookie = cookie.split(";")[0]
        for part in folder.glob(".*.part"):         # of a save that was cut off when Satchel closed
            part.unlink(missing_ok=True)

    def _open(self, path):
        if not path.startswith("/"):
            raise ValueError("not a path on Satchel's server")
        request = urllib.request.Request(self.address + path, headers={"Cookie": self.cookie})
        try:
            return urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            try:
                message = json.load(error)["error"]
            except (ValueError, KeyError):
                message = "The file isn't available any more."
            raise Refused(message) from error

    def save(self, path: str, name: str | None = None) -> Path:
        """Save into the Downloads folder."""
        with self._open(path) as answer:
            name = name or answer.headers.get_filename() or "satchel"
            target = free_path(self.folder, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(f".{target.name}.part")
            size = 0
            try:
                with part.open("wb") as out:
                    while chunk := answer.read(256 * 1024):
                        out.write(chunk)
                        size += len(chunk)
                expected = answer.headers.get("Content-Length")
                if not size or (expected and int(expected) != size):
                    raise OSError(f"got {size} of {expected} bytes")
                part.replace(target)
            finally:
                part.unlink(missing_ok=True)
        return target

    def save_zip(self, job: str) -> Path | None:
        """Wait for a ZIP job and save its file. Returns None when the job was cancelled."""
        while True:
            with self._open(f"/download/status/{job}") as answer:
                status = json.load(answer)
            if status["state"] == "done":
                return self.save(f"/download/file/{job}")
            if status["state"] == "cancelled":
                return None
            if status["state"] != "running":
                raise Refused(status.get("error") or "The ZIP failed.")
            time.sleep(1)
