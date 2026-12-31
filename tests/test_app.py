import unittest
from unittest.mock import patch

from satchel.app import app
from satchel.state import AVATARS


class _FakeUpstream:
    def __init__(self, status_code=200, body=b"image bytes", content_type="image/jpeg"):
        self.status_code = status_code
        self._body = body
        self.headers = {"Content-Type": content_type, "Content-Length": str(len(body))}
        self.closed = False

    def iter_content(self, chunk_size=65536):
        yield self._body

    def close(self):
        self.closed = True


class AvatarRouteTests(unittest.TestCase):
    def setUp(self):
        AVATARS.clear()

    def tearDown(self):
        AVATARS.clear()

    def test_avatar_route_redirects_by_default_and_proxies_on_fallback(self):
        fake = _FakeUpstream(200, b"ig-raw-avatar", "image/webp")
        with app.test_client() as client, \
             patch("satchel.routes.media.resolve_instagram_avatar_urls",
                   return_value=(None, ["https://scontent.cdninstagram.com/avatar.webp"])), \
             patch("satchel.delivery.open_media_stream", return_value=fake):
            redir = client.get("/files/instagram/creator/avatar.jpg")
            self.assertEqual(redir.status_code, 302)
            self.assertEqual(redir.headers["Location"], "https://scontent.cdninstagram.com/avatar.webp")

            response = client.get("/files/instagram/creator/avatar.jpg?proxy=1")
            response_data = response.data
            response.close()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/webp")
        self.assertEqual(response_data, b"ig-raw-avatar")
        self.assertTrue(fake.closed)

    def test_avatar_download_is_served_as_an_attachment(self):
        fake = _FakeUpstream(200, b"raw-avatar", "image/jpeg")
        with app.test_client() as client, \
             patch("satchel.routes.media.resolve_instagram_avatar_urls",
                   return_value=(None, ["https://scontent.cdninstagram.com/avatar.jpg"])), \
             patch("satchel.delivery.open_media_stream", return_value=fake):
            response = client.get("/files/instagram/creator/avatar.jpg?dl=1")
            data = response.get_data()
            response.close()
        self.assertEqual(data, b"raw-avatar")
        self.assertIn('filename="creator_avatar.jpg"', response.headers["Content-Disposition"])

    def test_avatar_failure_returns_avatar_failed_error(self):
        with app.test_client() as client, \
             patch("satchel.routes.media.resolve_instagram_avatar_urls", return_value=(None, [])):
            response = client.get("/files/instagram/creator/avatar.jpg")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.get_json()["reason"], "avatar_failed")
