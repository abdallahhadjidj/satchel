"""The part every app uses, run in its own process."""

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
assert [(c.name, c.value, c.domain) for c in cookiestxt_load(open(COOKIES["instagram"]))] == [
    ("sessionid", "abc=1", ".instagram.com"), ("csrftoken", "x", ".instagram.com")]
from satchel.media import _http_session
assert isinstance(_http_session(), requests.Session)
"""


def test_only_the_apps_own_web_view_is_signed_in(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(tmp_path)], capture_output=True, text=True, timeout=60, check=False,
        env={"PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr


BROKEN_UPDATE = """
import sys
from pathlib import Path

import pytest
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
        env={"PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr


OLD_LIBRARY = """
import sys
from pathlib import Path

import pytest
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
        env={"PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path)})
    assert result.stdout.strip() == found, result.stderr
