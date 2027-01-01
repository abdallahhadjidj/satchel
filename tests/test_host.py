"""The part every app uses, run in its own process."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]

SCRIPT = """
import sys, requests
from satchel import host
url, cookie = host.start(sys.argv[1])
assert host.start(sys.argv[1]) == [url, cookie]
assert requests.get(url + "/instagram", timeout=5).status_code == 401
signed_in = {"Cookie": cookie.split(";")[0]}
assert 'data-platform="instagram"' in requests.get(url + "/instagram", headers=signed_in, timeout=5).text
accounts = lambda: requests.get(url + "/accounts", headers=signed_in, timeout=5).text
assert accounts().count("Sign out") == 0
assert host.import_cookies("hello") == ""
line = ".{}.com\\tTRUE\\t/\\tTRUE\\t0\\tname\\tvalue"
assert host.import_cookies(line.format("instagram.com.evil")) == ""
assert host.import_cookies(line.format("instagram") + "\\n#HttpOnly_" + line.format("www.tiktok")) == "TikTok, Instagram"
assert accounts().count("Sign out") == 2
host.sign_out("tiktok")
host.save_session("instagram", "sessionid=abc=1; csrftoken=x")
assert accounts().count("Sign out") == 1
from gallery_dl.util import cookiestxt_load
from satchel.config import COOKIES
assert [(c.name, c.value, c.domain) for c in cookiestxt_load(open(COOKIES["instagram"], encoding="utf-8"))] == [
    ("sessionid", "abc=1", ".instagram.com"), ("csrftoken", "x", ".instagram.com")]
from satchel.media import _http_session
assert isinstance(_http_session(), requests.Session)
"""


def test_only_the_apps_own_web_view_is_signed_in(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(tmp_path)], capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr


BROKEN_UPDATE = """
import sys
from pathlib import Path
from satchel import host
updates = Path(sys.argv[1]) / "gallery-dl"
(updates / "999.0" / "gallery_dl").mkdir(parents=True)
(updates / "999.0" / "gallery_dl" / "__init__.py").write_text("raise RuntimeError('broken')")
host.start(sys.argv[1])
import gallery_dl.version
assert "999.0" not in gallery_dl.version.__file__
assert not (updates / "999.0").exists()
"""


def test_a_broken_downloader_update_is_dropped(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", BROKEN_UPDATE, str(tmp_path)], capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr


OLD_LIBRARY = """
import sys
from pathlib import Path
data = Path(sys.argv[1]) / "data"
data.mkdir()
from satchel import host
host.prepare(sys.argv[1])
from satchel import store
with store.db() as con:
    con.execute("INSERT INTO bookmarks (platform, pid, url, username, state) VALUES ('tiktok', '1', 'https://x.test/1', 'nora', 'ready')")
store.DATABASE.rename(data / "people.db")
host.start(sys.argv[1], device=sys.argv[2])
from satchel import library
print(library.overview()["posts"], (data / "people.db").exists())
"""


@pytest.mark.parametrize(("device", "found"), [("phone", "1 False"), ("computer", "0 True")])
def test_the_library_of_the_version_before_is_kept_on_phones(tmp_path, device, found):
    result = subprocess.run(
        [sys.executable, "-c", OLD_LIBRARY, str(tmp_path), device], capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.stdout.strip() == found, result.stderr


NEWER_APP = """
import json, sys
import requests
from satchel import host
device, host.APP_FILE = sys.argv[2:]
address, cookie = host.start(sys.argv[1], device, "1.15")

class Answer:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body
    def json(self):
        return self.body
    def raise_for_status(self):
        assert self.status_code < 400, self.status_code

def release(tag, url=host.DOWNLOADS + "v9/" + host.APP_FILE):
    return Answer(200, {"tag_name": tag, "assets": [{"name": "satchel.rpm", "browser_download_url": "x"},
                                                    {"name": host.APP_FILE, "browser_download_url": url}]})

def page():
    from satchel.app import app
    with app.test_client() as client:
        client.set_cookie(*cookie.split(";")[0].split("=", 1), domain="127.0.0.1")
        return client.get("/accounts", base_url=address).get_data(as_text=True)

host.update_downloader = lambda: "downloader checked"
for answer, newer in ((release("v1.16"), True), (release("v1.15"), False), (release("v1.9"), False), (release("v1.100"), True),
                      (release("v2.0", "https://example.test/satchel.apk"), False), (release("nightly"), False), (Answer(404), False)):
    requests.get = lambda *_, **__: answer
    message = host.check_updates()
    assert "downloader checked" in message and ("newest Satchel" in message) != newer, message
    assert (" is out" in page()) == newer, page()
    assert ("installUpdate" in page()) == (newer and device == "computer"), page()
assert "Satchel 1.15" in page()

def offline(*_, **__):
    raise requests.ConnectionError
requests.get = offline
assert host.check_updates() == "Couldn't check for a newer Satchel. downloader checked"
host.update_downloader = offline
try:
    host.check_updates()
except ConnectionError:
    print("ok")
"""


@pytest.mark.parametrize("device, file", [("phone", "satchel.apk"), ("computer", "satchel-setup.exe")])
def test_the_app_says_when_there_is_a_newer_one(tmp_path, device, file):
    result = subprocess.run(
        [sys.executable, "-c", NEWER_APP, str(tmp_path), device, file], capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.stdout.strip() == "ok", result.stderr


class Download:
    """What requests.get() gives for the installer."""

    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, _size):
        return iter([self.body[:3], self.body[3:]])


def test_an_update_is_only_kept_when_it_is_the_listed_file(tmp_path, monkeypatch):
    import requests

    from satchel import host
    from satchel.app import app
    monkeypatch.setattr(requests, "get", lambda *_, **__: Download(b"installer"))
    newer = {"version": "9.0", "url": "https://example.test/x", "digest": f"sha256:{hashlib.sha256(b'installer').hexdigest()}"}
    monkeypatch.setitem(app.config, "NEWER", newer)
    folder = tmp_path / "update"
    assert host.fetch_newer_app(folder).read_bytes() == b"installer"
    for digest in ("", "md5:x", f"sha256:{'0' * 64}"):
        monkeypatch.setitem(app.config, "NEWER", {**newer, "digest": digest})
        with pytest.raises(ValueError, match="damaged|nothing to check"):
            host.fetch_newer_app(folder)
    assert not list(folder.iterdir())
    monkeypatch.setitem(app.config, "NEWER", newer)
    monkeypatch.setattr(host, "MAX_APP", 5)
    with pytest.raises(ValueError, match="too large"):
        host.fetch_newer_app(folder)
