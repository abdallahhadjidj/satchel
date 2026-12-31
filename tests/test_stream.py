import unittest
from unittest.mock import patch

from satchel.app import app
from satchel.instagram import extract_ig_audio
from satchel.state import AVATARS, DIRECT_AUDIO, DIRECT_MEDIA
from satchel.tiktok import extract_tiktok_audio, extract_tiktok_photo_items, h264_url


class _FakeUpstream:
    def __init__(self, status_code=200, body=b"video-bytes", headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {
            "Content-Type": "video/mp4",
            "Content-Length": str(len(body)),
        }
        self.closed = False

    def iter_content(self, chunk_size=65536):
        yield self._body

    def close(self):
        self.closed = True


class ZeroDiskStreamTests(unittest.TestCase):
    def setUp(self):
        DIRECT_MEDIA.clear()
        DIRECT_AUDIO.clear()
        AVATARS.clear()

    def tearDown(self):
        DIRECT_MEDIA.clear()
        DIRECT_AUDIO.clear()
        AVATARS.clear()

    def test_listing_keeps_photo_slides_but_not_video_urls(self):
        self.assertEqual(extract_tiktok_photo_items("123", {
            "video": {"playAddr": "https://v16.tiktokcdn.com/abc/video.mp4"}}), [])
        items = extract_tiktok_photo_items("456", {"imagePost": {"images": [
            {"imageURL": {"urlList": ["https://p16.tiktokcdn.com/1.webp"]}},
            {"imageURL": {"urlList": ["https://p16.tiktokcdn.com/2.jpg"]}},
        ]}})
        self.assertEqual([i["name"] for i in items], ["456_01.webp", "456_02.jpg"])

    def test_h264_fallback_is_the_smallest_and_only_offered_next_to_h265(self):
        def info(codec, rate):
            return {"CodecType": codec, "Bitrate": rate, "PlayAddr": {"UrlList": [f"https://v16.tiktokcdn.com/{codec}{rate}"]}}
        h264 = [info("h264", 900), info("h264", 500)]
        self.assertIsNone(h264_url({"bitrateInfo": h264}))
        self.assertIsNone(h264_url(None))
        self.assertEqual(h264_url({"bitrateInfo": [*h264, info("h265_hvc1", 300)]}), "https://v16.tiktokcdn.com/h264500")

    def test_prepare_returns_stream_urls_for_both_platforms(self):
        for platform, pid, url in (
            ("tiktok", "999", "https://v16.tiktokcdn.com/999.mp4"),
            ("instagram", "ABC123", "https://scontent.cdninstagram.com/reel.mp4"),
        ):
            DIRECT_MEDIA[(platform, "creator", "posts", pid)] = (
                None,
                [{"kind": "video", "url": url, "ext": "mp4", "name": f"{pid}.mp4"}],
            )
            with app.test_client() as client:
                resp = client.post(f"/prepare/{platform}/creator/posts/{pid}")
                data = resp.get_json()

            self.assertEqual(resp.status_code, 200)
            self.assertTrue(data["success"])
            self.assertTrue(data["complete"])
            self.assertEqual(data["media"][0]["src"], f"/stream/{platform}/creator/posts/{pid}/0")

    def test_stream_route_proxies_bytes_and_handles_download_header(self):
        for platform, pid, url in (
            ("tiktok", "999", "https://v16.tiktokcdn.com/999.mp4"),
            ("instagram", "ABC123", "https://scontent.cdninstagram.com/reel.mp4"),
        ):
            DIRECT_MEDIA[(platform, "creator", "posts", pid)] = (
                None,
                [{"kind": "video", "url": url, "ext": "mp4", "name": f"{pid}.mp4"}],
            )
            fake = _FakeUpstream(200, b"streamed-mp4")
            with app.test_client() as client, \
                 patch("satchel.delivery.open_media_stream", return_value=fake):
                resp = client.get(f"/stream/{platform}/creator/posts/{pid}/0?dl=1")
                body = resp.data
                resp.close()

            self.assertEqual(resp.status_code, 200)
            self.assertEqual(body, b"streamed-mp4")
            self.assertIn(f'attachment; filename="{pid}.mp4"', resp.headers.get("Content-Disposition", ""))
            self.assertTrue(fake.closed)

    def test_stream_route_refreshes_once_on_403(self):
        expired = _FakeUpstream(403, b"forbidden")
        fresh = _FakeUpstream(200, b"fresh-video")
        resolve_calls = []

        def fake_resolve(platform, key, kind, pid, t=None, direct_url=None, force=False):
            resolve_calls.append((platform, force))
            return None, [{"kind": "video", "url": "https://scontent.cdninstagram.com/fresh.mp4", "ext": "mp4", "name": "ABC.mp4"}]

        with app.test_client() as client, \
             patch("satchel.delivery.resolve_media", side_effect=fake_resolve), \
             patch("satchel.delivery.open_media_stream", side_effect=[expired, fresh]):
            resp = client.get("/stream/instagram/creator/posts/ABC/0?proxy=1")
            body = resp.data
            resp.close()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(body, b"fresh-video")
        self.assertEqual(resolve_calls, [("instagram", False), ("instagram", True)])
        self.assertTrue(expired.closed)
        self.assertTrue(fresh.closed)

    def test_tiktok_avatar_redirects_and_proxies_without_resize(self):
        AVATARS[("tiktok", "creator")] = (None, [
            "https://p16.tiktokcdn.com/avatar_large.webp",
            "https://p16.tiktokcdn.com/avatar_med.webp",
        ])
        raw = b"raw-full-res-avatar-bytes"
        fake = _FakeUpstream(200, raw, headers={"Content-Type": "image/webp", "Content-Length": str(len(raw))})
        with app.test_client() as client, \
             patch("satchel.delivery.open_media_stream", return_value=fake):
            thumb = client.get("/files/tiktok/creator/avatar.jpg?size=thumb")
            self.assertEqual(thumb.status_code, 302)
            self.assertEqual(thumb.headers["Location"], "https://p16.tiktokcdn.com/avatar_med.webp")

            resp = client.get("/files/tiktok/creator/avatar.jpg?proxy=1")
            body = resp.data
            resp.close()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "image/webp")
        self.assertEqual(body, raw)
        self.assertTrue(fake.closed)

    def test_resolve_media_uses_video_url_when_gdl_returns_ytdl_prefix(self):
        from gallery_dl.extractor.message import Message

        from satchel.resolve import resolve_media

        class FakeIGVideoEx:
            session = None

            def __iter__(self):
                yield (
                    Message.Url,
                    "ytdl:https://www.instagram.com/p/VID1/1.mp4",
                    {
                        "extension": "mp4",
                        "video_url": "https://instagram.fblj1-2.fna.fbcdn.net/o1/video.mp4",
                    },
                )

        with patch("satchel.resolve.gdl", return_value=FakeIGVideoEx()):
            _sess, items = resolve_media("instagram", "creator", "posts", "VID1")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "video")
        self.assertEqual(items[0]["url"], "https://instagram.fblj1-2.fna.fbcdn.net/o1/video.mp4")

    def test_extract_and_stream_tiktok_audio(self):
        found = extract_tiktok_audio("777", {
            "music": {
                "title": "Cool Sound!",
                "playUrl": "https://v16-webapp-prime.tiktok.com/music/track.mp3",
            }
        })
        self.assertEqual(found, (
            "https://v16-webapp-prime.tiktok.com/music/track.mp3",
            "mp3",
            "Cool_Sound_777.mp3",
        ))
        DIRECT_AUDIO[("tiktok", "creator", "posts", "777")] = (None, *found)
        fake = _FakeUpstream(200, b"mp3-bytes", headers={"Content-Type": "audio/mpeg", "Content-Length": "9"})
        with app.test_client() as client, \
             patch("satchel.routes.media.open_media_stream", return_value=fake):
            resp = client.get("/audio/tiktok/creator/posts/777?dl=1")
            body = resp.data
            resp.close()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "audio/mpeg")
        self.assertEqual(body, b"mp3-bytes")
        self.assertIn('attachment; filename="Cool_Sound_777.mp3"', resp.headers.get("Content-Disposition", ""))
        self.assertTrue(fake.closed)

    def test_audio_route_refreshes_once_on_403(self):
        expired = _FakeUpstream(403, b"forbidden", headers={"Content-Type": "text/plain"})
        fresh = _FakeUpstream(200, b"fresh-mp3", headers={"Content-Type": "audio/mpeg", "Content-Length": "9"})
        calls = []

        def fake_resolve(platform, key, kind, pid, t=None, direct_url=None, force=False):
            calls.append(force)
            return None, "https://v16-webapp-prime.tiktok.com/fresh.mp3", "mp3", "sound_777.mp3"

        with app.test_client() as client, \
             patch("satchel.routes.media.resolve_audio", side_effect=fake_resolve), \
             patch("satchel.routes.media.open_media_stream", side_effect=[expired, fresh]):
            resp = client.get("/audio/tiktok/creator/posts/777")
            body = resp.data
            resp.close()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(body, b"fresh-mp3")
        self.assertEqual(calls, [False, True])
        self.assertTrue(expired.closed)
        self.assertTrue(fresh.closed)

    def test_extract_and_stream_instagram_dash_audio(self):
        manifest = (
            '<MPD><Period>'
            '<AdaptationSet mimeType="video/mp4"><Representation><BaseURL>https://scontent.cdninstagram.com/v.mp4</BaseURL></Representation></AdaptationSet>'
            '<AdaptationSet mimeType="audio/mp4"><Representation><BaseURL>https://scontent.cdninstagram.com/a.m4a</BaseURL></Representation></AdaptationSet>'
            '</Period></MPD>'
        )
        found = extract_ig_audio("IG1", {"audio_title": "Original audio", "_ytdl_manifest_data": manifest})
        self.assertEqual(found, (
            "https://scontent.cdninstagram.com/a.m4a",
            "m4a",
            "Original_audio_IG1.m4a",
        ))
        DIRECT_AUDIO[("instagram", "creator", "posts", "IG1")] = (None, *found)
        fake = _FakeUpstream(200, b"m4a-bytes", headers={"Content-Type": "video/mp4", "Content-Length": "9"})
        with app.test_client() as client, \
             patch("satchel.routes.media.open_media_stream", return_value=fake):
            resp = client.get("/audio/instagram/creator/posts/IG1?dl=1")
            body = resp.data
            resp.close()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "audio/mp4")
        self.assertEqual(body, b"m4a-bytes")
        self.assertIn('attachment; filename="Original_audio_IG1.m4a"', resp.headers.get("Content-Disposition", ""))
        self.assertTrue(fake.closed)

    def test_video_prepare_omits_audio_while_carousel_includes_audio(self):
        DIRECT_MEDIA[("tiktok", "creator", "posts", "V1")] = (
            None,
            [{"kind": "video", "url": "https://v16.tiktokcdn.com/v1.mp4", "ext": "mp4", "name": "V1.mp4"}],
        )
        DIRECT_AUDIO[("tiktok", "creator", "posts", "V1")] = (
            None, "https://v16-webapp-prime.tiktok.com/m1.mp3", "mp3", "m1.mp3",
        )
        DIRECT_MEDIA[("instagram", "creator", "posts", "C1")] = (
            None,
            [
                {"kind": "image", "url": "https://scontent.cdninstagram.com/1.jpg", "ext": "jpg", "name": "C1_01.jpg"},
                {"kind": "image", "url": "https://scontent.cdninstagram.com/2.jpg", "ext": "jpg", "name": "C1_02.jpg"},
            ],
        )
        DIRECT_AUDIO[("instagram", "creator", "posts", "C1")] = (
            None, "https://instagram.fblj1-2.fna.fbcdn.net/o1/song.m4a", "m4a", "Zina_C1.m4a",
        )
        with app.test_client() as client:
            vr = client.post("/prepare/tiktok/creator/posts/V1").get_json()
            cr = client.post("/prepare/instagram/creator/posts/C1").get_json()

        self.assertIsNone(vr["audio"])
        self.assertEqual(cr["audio"], "/audio/instagram/creator/posts/C1")

    def test_audio_info_returns_music_and_url(self):
        from satchel.state import AUDIO_META
        DIRECT_AUDIO[("instagram", "creator", "posts", "C2")] = (
            None, "https://instagram.fblj1-2.fna.fbcdn.net/o1/song.m4a", "m4a", "Zina_C2.m4a",
        )
        AUDIO_META[("instagram", "creator", "posts", "C2")] = {
            "title": "Zina", "author": "Raïna Raï", "original": False, "duration": 180,
        }
        try:
            with app.test_client() as client:
                data = client.get("/audio-info/instagram/creator/posts/C2").get_json()
        finally:
            AUDIO_META.clear()

        self.assertTrue(data["success"])
        self.assertEqual(data["audio"], "/audio/instagram/creator/posts/C2")
        self.assertEqual(data["music"]["title"], "Zina")

    def test_audio_download_header_is_latin1_safe_for_unicode_titles(self):
        found = extract_ig_audio("AR1", {
            "audio_title": "ربنا فاغفر لنا ذنوبنا",
            "audio_url": "https://instagram.fblj1-2.fna.fbcdn.net/o1/song.m4a",
        })
        DIRECT_AUDIO[("instagram", "creator", "posts", "AR1")] = (None, *found)
        fake = _FakeUpstream(200, b"m4a-bytes", headers={"Content-Type": "video/mp4", "Content-Length": "9"})
        with app.test_client() as client, \
             patch("satchel.routes.media.open_media_stream", return_value=fake):
            resp = client.get("/audio/instagram/creator/posts/AR1?dl=1")
            _ = resp.data
            resp.close()

        disp = resp.headers.get("Content-Disposition", "")
        disp.encode("latin-1")  # Must not raise UnicodeEncodeError in WSGI/Werkzeug
        self.assertIn("attachment; filename=", disp)
        self.assertIn("filename*=UTF-8''", disp)
        self.assertTrue(fake.closed)

    def test_bulk_write_zip_includes_carousel_audio(self):
        import zipfile
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from satchel.archive import write_zip

        DIRECT_AUDIO[("tiktok", "creator", "posts", "P1")] = (
            None, "https://v16-webapp-prime.tiktok.com/song.mp3", "mp3", "song_P1.mp3",
        )
        fake_audio = _FakeUpstream(200, b"mp3-audio", headers={"Content-Type": "audio/mpeg"})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            posts_dir = root / "tiktok" / "creator" / "posts"
            posts_dir.mkdir(parents=True)
            (posts_dir / "P1_01.jpg").write_bytes(b"slide-1")
            zpath = root / "out.zip"
            posts = [{
                "id": "P1", "date": "2026-12-28T00:00:00+00:00", "type": "photo",
                "description": "hi", "stats": {}, "url": "https://www.tiktok.com/@creator/photo/P1",
                "media": [{"name": "P1_01.jpg", "kind": "image"}],
            }]
            with patch("satchel.archive.MEDIA_DIR", root), \
                 patch("satchel.archive._fetch_avatar_bytes", return_value=None), \
                 patch("satchel.archive.open_media_stream", return_value=fake_audio):
                write_zip(zpath, "tiktok", "creator", {"username": "creator"}, posts, [], structure="organized")

            with zipfile.ZipFile(zpath, "r") as zf:
                names = zf.namelist()
                self.assertIn("tiktok_creator/posts/2026-12-28_P1/audio.mp3", names)
                self.assertEqual(zf.read("tiktok_creator/posts/2026-12-28_P1/audio.mp3"), b"mp3-audio")
                self.assertIn('"audio": "posts/2026-12-28_P1/audio.mp3"', zf.read("tiktok_creator/manifest.json").decode())

    def test_comments_route(self):
        fake_comments = {"comments": [{"id": "1", "user": "bob", "avatar": None, "text": "nice", "likes": 3,
                                       "replies": 0, "date": None}], "cursor": "c2", "has_more": True}
        with app.test_client() as client, patch("satchel.routes.profiles.fetch_comments", return_value=fake_comments):
            data = client.get("/comments/instagram/creator/posts/ABC123").get_json()
        self.assertEqual(data["comments"][0]["text"], "nice")
        self.assertTrue(data["has_more"])


def test_a_screenshot_is_held_until_it_is_saved(client):
    picture = b"\x89PNG\r\n\x1a\n" + b"x" * 3_000_000            # more than other requests may have
    path = client.post("/screenshot", data=picture, content_type="image/png").json["path"]
    answer = client.get(f"{path}?dl=1")
    assert answer.data == picture and answer.mimetype == "image/png"
    assert client.post("/screenshot", data=b"<html>").status_code == 400
    assert client.get("/screenshot/other").status_code == 404
    for _ in range(3):
        client.post("/screenshot", data=picture)
    assert client.get(path).status_code == 404


def test_a_stream_that_nobody_reads_frees_its_place():
    from types import SimpleNamespace

    from satchel import delivery
    closed = []
    for method in ("GET", "HEAD"):
        before = delivery.STREAM_SLOTS._value
        upstream = SimpleNamespace(headers={"Content-Type": "video/mp4"}, status_code=200, iter_content=lambda _size: iter([b"abc"]), close=lambda: closed.append(1))
        with app.test_request_context(method=method):
            response = delivery._proxy_stream_response(upstream)
            response.close()
        assert delivery.STREAM_SLOTS._value == before and closed
        closed.clear()
