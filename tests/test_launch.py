import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from satchel import archive, helpers
from satchel.app import app


class RequestTests(unittest.TestCase):
    def test_removed_features_are_gone(self):
        with app.test_client() as client:
            for path in ("/section/tiktok/creator/reposts", "/section/instagram/creator/tagged",
                         "/users/instagram/creator/followers", "/admin", "/login", "/health",
                         "/download/post/tiktok/creator/posts/1"):
                self.assertEqual(client.get(path).status_code, 404, msg=path)

    def test_security_headers_are_added(self):
        with app.test_client() as client:
            response = client.get("/tiktok")

        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Referrer-Policy"], "same-origin")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])

    def test_large_request_body_uses_the_documented_413_response(self):
        original_limit = app.config["MAX_CONTENT_LENGTH"]
        try:
            app.config["MAX_CONTENT_LENGTH"] = 10
            with app.test_client() as client:
                response = client.post(
                    "/start-archive/instagram/creator",
                    data=b"x" * 11,
                    content_type="application/json",
                )
        finally:
            app.config["MAX_CONTENT_LENGTH"] = original_limit

        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.get_json()["reason"], "request_too_large")


class StorageLimitTests(unittest.TestCase):
    def test_directory_size_does_not_follow_symlink(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "root"
            outside = Path(temp_dir) / "outside.bin"
            root.mkdir()
            (root / "inside.bin").write_bytes(b"1234")
            outside.write_bytes(b"x" * 100)
            try:
                (root / "link.bin").symlink_to(outside)
            except OSError:
                self.skipTest("symlinks are not available")

            self.assertEqual(helpers.directory_size(root), 4)

    def test_archive_size_ceiling_rejects_oversized_sources(self):
        with TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "media.jpg"
            source.write_bytes(b"x" * 100)
            with patch.object(archive, "MAX_ARCHIVE_BYTES", 100):
                with self.assertRaises(archive.ArchiveTooLarge):
                    archive._check_archive_budget([source])

    def test_archive_size_ceiling_allows_small_sources(self):
        with TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "media.jpg"
            source.write_bytes(b"x" * 100)
            with patch.object(archive, "MAX_ARCHIVE_BYTES", 10_000):
                archive._check_archive_budget([source])


if __name__ == "__main__":
    unittest.main()
