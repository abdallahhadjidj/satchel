"""One download per video, however often its player asks for a piece of it.

A player asks for the same video several times with different ranges. Each used to be a new connection
to the platform. Here the video is downloaded once into a temporary file, and all of them read from that.
"""

import re
import tempfile
import threading
import time
from collections import OrderedDict

from .config import MEDIA_DIR
from .helpers import log, to_int

MOST_BYTES = 600 * 1024 ** 2        # of all videos together
MOST_FILE = 200 * 1024 ** 2         # a bigger one isn't kept
AHEAD = 8 * 1024 ** 2               # how far the download may be in front of the player
WARM = 1024 ** 2                    # what is loaded of a video before it is opened
FAR = 3 * 1024 ** 2                 # a jump further than this doesn't wait for the download
PATIENCE = 20                       # seconds without a new byte
RANGE_RE = re.compile(r"bytes=(\d+)-(\d*)")

_videos = OrderedDict()             # key -> Video, the one used last at the end
_lock = threading.Lock()


class Video:
    """A video that is being downloaded. `open_at(range header)` returns an open response, or None."""

    def __init__(self, open_at):
        self.open_at = open_at
        self.file = tempfile.TemporaryFile(dir=MEDIA_DIR)       # has no name, so nothing is left behind
        self.place = threading.Lock()           # held from moving to a place in the file until done there
        self.cond = threading.Condition()
        self.have, self.size, self.type = 0, None, "video/mp4"
        self.goal, self.readers = 0, 0          # download up to there
        self.running = self.unfit = False

    def want(self, upto):
        """Have the download go on up to there. Call with the condition held."""
        self.goal = max(self.goal, upto)
        self.cond.notify_all()
        if not self.running and not self.unfit and (self.size is None or self.have < min(self.goal, self.size)):
            self.running = True
            threading.Thread(target=self._download, name="satchel-video", daemon=True).start()

    def _download(self):
        upstream = None
        try:
            upstream = self.open_at(f"bytes={self.have}-" if self.have else None)
            if upstream is None or upstream.status_code != (206 if self.have else 200):
                raise OSError(f"status {upstream.status_code if upstream is not None else None}")
            with self.cond:
                if self.size is None:
                    size = to_int(upstream.headers.get("Content-Length"))
                    if not size or size > MOST_FILE or upstream.headers.get("Content-Encoding"):
                        self.unfit = True
                        return
                    self.size, self.type = size, upstream.headers.get("Content-Type") or self.type
                    self.cond.notify_all()
            for chunk in upstream.iter_content(32 * 1024):
                with self.place:
                    self.file.seek(self.have)
                    self.file.write(chunk)
                with self.cond:
                    self.have += len(chunk)
                    self.cond.notify_all()
                    if self.have >= self.size:
                        return
                    # Paused while the player has enough. After a while the connection is given up.
                    if self.have >= self.goal and not self.cond.wait_for(lambda: self.have < self.goal, 10):
                        return
        except Exception as exc:
            log.info("video download ended type=%s", type(exc).__name__)
            with self.cond:
                self.unfit = self.unfit or self.size is None
        finally:
            if upstream is not None:
                upstream.close()
            with self.cond:
                self.running = False
                self.cond.notify_all()

    def ready(self):
        """Wait until the size is known. False when the video has to be passed on without being kept."""
        with self.cond:
            self.want(WARM)
            self.cond.wait_for(lambda: self.size or self.unfit, PATIENCE)
            return self.size is not None

    def read(self, start, end):
        """The bytes from start to before end, as they arrive."""
        with self.cond:
            self.readers += 1
        try:
            tries = 0
            while start < end:
                with self.cond:
                    self.want(min(self.size, start + AHEAD))
                    self.cond.wait_for(lambda at=start: self.have > at or not self.running, PATIENCE)
                    there = min(self.have, end) - start
                if there <= 0:
                    tries += 1
                    if tries > 3:
                        raise OSError("the video stopped arriving")
                    time.sleep(0.3)
                    continue
                tries = 0
                with self.place:
                    self.file.seek(start)
                    piece = self.file.read(min(there, 256 * 1024))
                start += len(piece)
                yield piece
        finally:
            with self.cond:
                self.readers -= 1


def video(key, open_at):
    """The video for this key, new or known. Makes room by forgetting the ones that weren't used for longest."""
    with _lock:
        one = _videos.get(key)
        if one is None or one.unfit:
            one = _videos[key] = Video(open_at)
        _videos.move_to_end(key)
        total = sum(other.have for other in _videos.values())
        for old in list(_videos):
            if total <= MOST_BYTES and len(_videos) <= 200:
                break
            if old != key and not _videos[old].readers and not _videos[old].running:
                total -= _videos[old].have
                del _videos[old]                # its file goes with it, once nobody reads it
        return one


def warm(key, open_at):
    """Load the beginning of a video that is about to be watched."""
    one = video(key, open_at)
    with one.cond:
        one.want(WARM)


def answer(one, header):
    """(status, headers, body) for a request with this Range header; None if it has to be passed on."""
    if not one.ready():
        return None
    match = RANGE_RE.fullmatch(header or "")
    start = int(match[1]) if match else 0
    end = min(int(match[2]) + 1 if match and match[2] else one.size, one.size)
    if start >= end or start > one.have + FAR:
        return None
    headers = {"Content-Length": str(end - start), "Accept-Ranges": "bytes"}
    if match:
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{one.size}"
    return 206 if match else 200, headers, one.read(start, end)
