import unittest
from unittest.mock import patch

from gallery_dl.extractor.message import Message

from satchel.instagram import ig_profile
from satchel.links import parse_direct_url


class ExtractorTests(unittest.TestCase):
    def test_parse_instagram_direct_reel(self):
        result = parse_direct_url("https://www.instagram.com/reel/ABC123/")

        self.assertEqual(result["platform"], "instagram")
        self.assertEqual(result["kind"], "posts")
        self.assertEqual(result["id"], "ABC123")
        self.assertEqual(result["type"], "video")

    def test_parse_tiktok_direct_photo(self):
        result = parse_direct_url("https://www.tiktok.com/@creator/photo/123456")

        self.assertEqual(result["platform"], "tiktok")
        self.assertEqual(result["user"], "creator")
        self.assertEqual(result["type"], "photo")

    def test_instagram_profile_uses_stable_local_avatar_route(self):
        class FakeExtractor:
            def __iter__(self):
                yield (Message.Directory, "profile", {
                    "id": "123",
                    "username": "creator",
                    "full_name": "Creator",
                    "profile_pic_url": "https://scontent.cdninstagram.com/expired-signature.jpg",
                })

        with patch("satchel.instagram.gdl", return_value=FakeExtractor()):
            profile = ig_profile("creator")

        self.assertEqual(profile["avatar"], "/files/instagram/creator/avatar.jpg")
        self.assertNotIn("avatar_fallbacks", profile)
        self.assertNotIn("scontent.cdninstagram.com", str(profile))

    def test_tiktok_profile_registers_avatar_without_unexpected_kwargs(self):
        from satchel.tiktok import get_profile

        class FakeTTExtractor:
            session = None

            def _extract_rehydration_data(self, url):
                return {
                    "webapp.user-detail": {
                        "statusCode": 0,
                        "userInfo": {
                            "user": {
                                "uniqueId": "creator",
                                "nickname": "Creator",
                                "signature": "hi",
                                "avatarLarger": "https://p16.tiktokcdn.com/avatar.jpg",
                            },
                            "stats": {"followerCount": 10},
                        },
                    }
                }

        with patch("satchel.tiktok.gdl", return_value=FakeTTExtractor()):
            profile = get_profile("creator")

        self.assertEqual(profile["username"], "creator")
        self.assertTrue(profile["avatar"].startswith("/files/tiktok/creator/avatar.jpg"))


def test_links_of_a_profile_are_all_kept_and_need_no_https():
    from satchel.items import bio_urls
    assert bio_urls("instagram.com/nora", None, "https://instagram.com/nora/", "https://www.tiktok.com/@nora", "javascript:alert(1)", "hello") \
        == ["https://instagram.com/nora", "https://www.tiktok.com/@nora"]


def test_a_short_link_to_a_profile_opens_it(client, monkeypatch):
    from satchel import links
    from satchel.routes import profiles
    monkeypatch.setattr(links, "resolve_tiktok_short_url", lambda _url: "https://www.tiktok.com/@nora?_t=abc&_r=1")
    monkeypatch.setattr(profiles, "compute_profile", lambda _platform, user: {"username": user, "private": False})
    for short in ("https://vm.tiktok.com/ZMabc/", "https://www.tiktok.com/t/ZTabc/"):
        assert client.post("/profile/tiktok", data={"url": short}).json["profile"]["username"] == "nora"
        assert client.post("/profile/instagram", data={"url": short}).json == {"success": True, "mode": "switch", "platform": "tiktok", "user": "nora"}
    monkeypatch.setattr(links, "resolve_tiktok_short_url", lambda _url: None)
    assert client.post("/profile/tiktok", data={"url": "https://vm.tiktok.com/ZMgone/"}).status_code == 404


def test_a_private_bio_is_only_called_hidden_without_a_sign_in(monkeypatch, tmp_path):
    from satchel import tiktok

    class Page:
        session = None

        def _extract_rehydration_data(self, _url):
            return {"webapp.user-detail": {"statusCode": 10222, "userInfo": {"user": {"uniqueId": "nora", "privateAccount": True, "signature": ""}}}}

    cookies = tmp_path / "cookies.txt"
    monkeypatch.setattr(tiktok, "gdl", lambda *_a: Page())
    monkeypatch.setitem(tiktok.COOKIES, "tiktok", str(cookies))
    assert tiktok.get_profile("nora")["bio_hidden"] is True
    cookies.write_text("")
    assert tiktok.get_profile("nora")["bio_hidden"] is False
