"""One download for all the pieces a player asks for."""

import threading
import time
from types import SimpleNamespace

import pytest

from satchel import state, videos

BODY = bytes(range(256)) * 20_000          # 5 MB


class Source:
    """A pretend media server. `cut` ends the first answers after that many bytes."""

    def __init__(self, body=BODY, cut=()):
        self.body, self.cut, self.asked = body, list(cut), []

    def open(self, header):
        self.asked.append(header)
        start = int(header[6:-1]) if header else 0
        end = start + self.cut.pop(0) if self.cut else len(self.body)

        def pieces(size):
            for at in range(start, min(end, len(self.body)), size):
                yield self.body[at:min(at + size, end)]
        return SimpleNamespace(status_code=206 if header else 200, iter_content=pieces, close=lambda: None,
                               headers={"Content-Length": str(len(self.body) - start), "Content-Type": "video/mp4"})


@pytest.fixture(autouse=True)
def none_kept():
    videos._videos.clear()


def get(source, header=None, key="a"):
    status, headers, body = videos.answer(videos.video(key, source.open), header)
    return status, headers, b"".join(body)


def test_all_pieces_come_from_one_download():
    source = Source()
    status, headers, body = get(source)
    assert (status, body == BODY, headers["Content-Length"]) == (200, True, str(len(BODY)))
    status, headers, body = get(source, "bytes=1000-1999")
    assert status == 206 and body == BODY[1000:2000] and headers["Content-Range"] == f"bytes 1000-1999/{len(BODY)}"
    assert get(source, "bytes=4000000-")[2] == BODY[4_000_000:]
    assert source.asked == [None]


def test_several_readers_at_once():
    source, results = Source(), []
    threads = [threading.Thread(target=lambda n=n: results.append(get(source, f"bytes={n}-")[2] == BODY[n:])) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == [True] * 6 and source.asked == [None]


def test_a_broken_connection_goes_on_where_it_stopped():
    source = Source(cut=[1_000_000, 500_000])
    assert get(source)[2] == BODY
    assert source.asked == [None, "bytes=1000000-", "bytes=1500000-"]


def test_only_the_beginning_is_loaded_before_someone_watches(monkeypatch):
    source = Source()
    videos.warm("a", source.open)
    one = videos.video("a", source.open)
    time.sleep(0.3)
    assert videos.WARM <= one.have < videos.WARM + 64 * 1024
    assert get(source)[2] == BODY and source.asked == [None]


def test_what_is_not_kept_is_passed_on(monkeypatch):
    far = Source(cut=[100_000])
    one = videos.video("far", far.open)
    monkeypatch.setattr(videos, "FAR", 1_000_000)
    monkeypatch.setattr(videos, "WARM", 50_000)
    assert videos.answer(one, "bytes=4000000-") is None
    monkeypatch.setattr(videos, "MOST_FILE", 1000)
    assert videos.answer(videos.video("big", Source().open), None) is None
    assert videos.answer(videos.video("none", lambda _header: None), None) is None


def test_old_videos_make_room(monkeypatch):
    monkeypatch.setattr(videos, "MOST_BYTES", len(BODY) * 2)
    for key in "abc":
        get(Source(), key=key)
        time.sleep(0.05)
    get(Source(), key="d")
    assert "a" not in videos._videos and "d" in videos._videos


def test_the_computer_keeps_tiktok_videos_and_the_phone_does_not(client, monkeypatch):
    from satchel import delivery
    from satchel.app import app
    source = Source()
    items = [{"kind": "video", "url": "https://v16.tiktokcdn.com/1.mp4", "ext": "mp4", "name": "1.mp4"}]
    monkeypatch.setitem(state.DIRECT_MEDIA, ("tiktok", "sara", "posts", "1"), (None, items))
    monkeypatch.setattr(delivery, "open_media_stream", lambda _s, _u, range_header=None: source.open(range_header))
    monkeypatch.setitem(app.config, "DEVICE", "computer")
    for header in (None, "bytes=100-", "bytes=0-"):
        assert client.get("/stream/tiktok/sara/posts/1/0", headers={"Range": header} if header else {}).data
    saved = client.get("/stream/tiktok/sara/posts/1/0?dl=1", headers={"Range": "bytes=5-"})
    assert saved.data == BODY and saved.status_code == 200 and "1.mp4" in saved.headers["Content-Disposition"]
    assert len(source.asked) == 1
    monkeypatch.setitem(app.config, "DEVICE", "phone")
    for _ in range(2):
        client.get("/stream/tiktok/sara/posts/1/0")
    assert len(source.asked) == 3
