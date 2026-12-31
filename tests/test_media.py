import unittest
from datetime import datetime
from unittest.mock import patch

from gallery_dl import extractor
from gallery_dl.extractor.message import Message

from satchel import archive, media, resolve
from satchel.items import _item_from_gdl_url
from satchel.state import AVATARS


class InstagramMediaTests(unittest.TestCase):
    def setUp(self):
        AVATARS.clear()

    def tearDown(self):
        AVATARS.clear()

    def test_gallery_dl_recognizes_the_profile_avatar_endpoint(self):
        found = extractor.find("https://www.instagram.com/creator/avatar/")
        self.assertEqual(found.__class__.__name__, "InstagramAvatarExtractor")

    def test_resolve_instagram_avatar_urls_uses_in_process_extractor_without_disk(self):
        class FakeAvatarEx:
            session = None

            def __iter__(self):
                yield (Message.Url, "https://scontent.cdninstagram.com/full.jpg", {})

        with patch("satchel.resolve.gdl", return_value=FakeAvatarEx()):
            _sess, urls = resolve.resolve_instagram_avatar_urls("creator")

        self.assertEqual(urls, ["https://scontent.cdninstagram.com/full.jpg"])
        self.assertEqual(AVATARS[("instagram", "creator")][1], urls)


class _Upstream:
    def __init__(self, status=200, body=b"file"):
        self.status_code, self.body = status, body
        self.headers = {"Content-Length": str(len(body))}

    def iter_content(self, _size):
        yield self.body

    def close(self):
        pass


def _run(tmp_path, metas, open_stream, **kw):
    def resolve_media(_platform, _key, _kind, pid, force=False, **_kw):
        suffix = "fresh" if force else "listed"
        return None, [{"url": f"https://cdn/{pid}/{n}/{suffix}", "ext": "jpg"} for n in (1, 2)]

    with patch.object(media, "section_dir", lambda *_a: tmp_path / "creator" / "posts"), \
         patch.object(media, "resolve_media", resolve_media), \
         patch.object(media, "open_media_stream", open_stream):
        return media.ensure("instagram", "creator", "posts", metas, **kw)


METAS = [{"id": "A-1", "url": "https://www.instagram.com/p/A-1/"}, {"id": "B_2", "url": "https://www.instagram.com/p/B_2/"}]


def test_zip_job_downloads_every_slide_and_reports_progress(tmp_path):
    seen = []
    have = _run(tmp_path, METAS, lambda _s, _u: _Upstream(), progress=seen.append)
    assert have == {pid: [(1, f"{pid}.01.jpg", "image"), (2, f"{pid}.02.jpg", "image")] for pid in ("A-1", "B_2")}
    assert seen == [1, 2]
    again = _run(tmp_path, METAS, lambda *_a: (_ for _ in ()).throw(AssertionError("already on disk")))
    assert again == have


def test_expired_links_are_looked_up_again(tmp_path):
    have = _run(tmp_path, METAS[:1], lambda _s, u: _Upstream(200 if u.endswith("fresh") else 403))
    assert len(have["A-1"]) == 2


def test_incomplete_files_are_not_kept(tmp_path):
    def cut_short(_session, _url):
        upstream = _Upstream()
        upstream.headers["Content-Length"] = "999"
        return upstream
    assert _run(tmp_path, METAS[:1], cut_short) == {}
    assert not list((tmp_path / "creator" / "posts").iterdir())


def test_zip_job_stops_when_cancelled_or_out_of_storage(tmp_path):
    assert _run(tmp_path, METAS, lambda *_a: _Upstream(), cancel_check=lambda: True) == {}
    with patch.object(media, "MAX_USER_MEDIA_BYTES", 5):
        have = _run(tmp_path, METAS, lambda *_a: _Upstream())
    assert sum(len(files) for files in have.values()) <= 1


def test_each_story_of_a_highlight_has_its_own_date():
    items = [_item_from_gdl_url("h1", n, f"https://x.cdninstagram.com/{n}.jpg", {"media_id": n, "extension": "jpg", "date": date})
             for n, date in enumerate((datetime(2024, 1, 2, 3), datetime(2025, 6, 7), datetime(1, 1, 1)), 1)]
    dates = ["2024-01-02T03:00:00+00:00", "2025-06-07T00:00:00+00:00", None]
    assert [one["date"] for one in media.stream_media_list("instagram", "sara", "highlights", "h1", items)[0]] == dates
    assert "date" not in media.stream_media_list("instagram", "sara", "posts", "p1", items)[0][0]      # a post has one


def test_one_reading_of_the_stories_is_kept_for_all_of_them(monkeypatch):
    """TikTok's stories come together, so opening the second one asks nothing."""
    from gallery_dl.extractor.message import Message

    from satchel import resolve
    reads = []

    class Stories:
        session = object()

        def __iter__(self):
            reads.append(1)
            for pid in ("7000000000000000001", "7000000000000000002"):
                meta = {"id": pid, "user": "someone", "extension": "mp4", "music": {"playUrl": f"https://example.com/{pid}.mp3"}}
                yield Message.Directory, "", meta
                yield Message.Url, f"https://v16.tiktokcdn.com/{pid}.mp4", meta

    monkeypatch.setattr(resolve, "gdl", lambda *_a, **_k: Stories())
    first = resolve.resolve_media("tiktok", "someone", "stories", "7000000000000000001")[1]
    second = resolve.resolve_media("tiktok", "someone", "stories", "7000000000000000002")[1]
    assert [item["name"] for item in first + second] == ["7000000000000000001.mp4", "7000000000000000002.mp4"]
    assert "0002.mp4" in second[0]["url"] and len(reads) == 1


def test_a_zip_leaves_the_files_that_another_one_needs(monkeypatch):
    folder = archive.user_dir("tiktok", "twozips")
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setitem(archive.JOBS, "a", {"state": "running", "key": "tiktok:twozips:profile"})
    monkeypatch.setitem(archive.JOBS, "b", {"state": "running", "key": "tiktok:twozips:selection:b"})
    archive._forget_files("a", "tiktok", "twozips")
    assert folder.is_dir()
    archive.JOBS["a"]["state"] = "done"
    archive._forget_files("b", "tiktok", "twozips")
    assert not folder.exists()
