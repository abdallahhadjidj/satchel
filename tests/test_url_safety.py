import unittest

from satchel.links import safe_target_url


class UrlSafetyTests(unittest.TestCase):
    def test_only_https_links_on_the_platform_are_accepted(self):
        good = "https://www.instagram.com/p/ABC/"
        self.assertEqual(safe_target_url("instagram", good), good)
        for bad in (
            "--exec=touch /tmp/pwned", "-c", "http://www.instagram.com/p/ABC/",
            "https://evil.test/.instagram.com/p/ABC/", "https://instagram.com.evil.test/p/ABC/",
            "https://evil.test@www.instagram.com/p/A/", "https://www.instagram.com:8443/p/A/",
            "https://evil.test\\.instagram.com/", "https://www.tiktok.com/@a/video/1", None, 7,
        ):
            self.assertIsNone(safe_target_url("instagram", bad), msg=repr(bad))
