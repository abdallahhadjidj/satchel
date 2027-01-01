import mimetypes
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from satchel import archive
from satchel.app import create_app


def test_profile_address_serves_the_app(client):
    page = client.get("/instagram/nat.geo")
    assert page.status_code == 200
    assert b'data-platform="instagram"' in page.data


@pytest.mark.parametrize("path", ["/myspace/tom", "/instagram/-bad", "/instagram/a%20b"])
def test_bad_profile_addresses_are_not_found(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize(("params", "platform", "query"), [
    ({"text": "Look at this! https://vm.tiktok.com/ZM123/ wow"}, "tiktok", "https://vm.tiktok.com/ZM123/"),
    ({"url": "https://www.instagram.com/reel/Abc_1/?igsh=x"}, "instagram", "https://www.instagram.com/reel/Abc_1/?igsh=x"),
    ({"text": "https://instagram.com.evil.example/p/1"}, "tiktok", "https://instagram.com.evil.example/p/1"),
])
def test_shared_links_open_on_their_platform(client, params, platform, query):
    target = urlsplit(client.get("/share", query_string=params).headers["Location"])
    assert target.path == f"/{platform}"
    assert parse_qs(target.query)["q"] == [query]


def test_empty_share_opens_the_start_page(client):
    assert client.get("/share").headers["Location"] == "/tiktok"


def test_start_page_opens_the_platform_used_last(client):
    assert client.get("/").headers["Location"] == "/tiktok"
    client.set_cookie("platform", "instagram")
    assert client.get("/").headers["Location"] == "/instagram"
    client.set_cookie("platform", "elsewhere")
    assert client.get("/").headers["Location"] == "/tiktok"


@pytest.mark.parametrize("platform", ["tiktok", "instagram"])
def test_a_profile_is_one_page(client, platform):
    """Picture and info above the posts, highlights where the platform has them, and no tabs."""
    page = client.get(f"/{platform}").text
    body = page.index('id="viewer-body"')
    assert body < page.index('id="v-avatar-link"') < page.index('id="vgrid"')
    assert ('id="hgrid"' in page) == (platform == "instagram")
    assert "tab-btn" not in page and "js/stories.js" in page
    for name in ("v-name", "v-bio", "v-stats", "sb-profile", "viewer-back"):
        assert page.count(f'id="{name}"') == 1


def test_the_platform_menu_and_the_scripts_know_every_platform(client):
    import html
    import json
    import re

    from satchel.config import PLATFORMS
    for page in ("/tiktok", "/library"):
        text = client.get(page).text
        sites = json.loads(html.unescape(re.search(r'data-sites="([^"]*)"', text)[1]))
        assert list(sites) == list(PLATFORMS) and 'id="plat-menu"' in text


def test_a_hashtag_on_instagram(client, monkeypatch):
    from types import SimpleNamespace

    from gallery_dl.extractor.message import Message

    from satchel import instagram, state

    class Extractor:
        session = None

        def __init__(self):
            self.api = SimpleNamespace(_pagination_sections=lambda _endpoint, params: tabs.append(params["tab"]))

        def __iter__(self):
            self.api._pagination_sections("", {"tab": "recent"})
            for n, name in enumerate(("Ana", "Ben")):
                yield Message.Url, f"https://scontent.cdninstagram.com/{n}.jpg", {
                    "post_shortcode": f"C{n}", "post_id": str(n), "username": name, "count": 1, "extension": "jpg",
                    "display_url": f"https://scontent.cdninstagram.com/{n}.jpg", "description": "#sky" + " #Sea" * n}

        request = None
    asked, tabs = [], []
    monkeypatch.setattr(instagram, "gdl", lambda _platform, url, **_k: asked.append(url) or Extractor())
    state.POSTS_CACHE.clear()
    found = client.get("/tag/instagram?tag=%23sky").json
    assert asked == ["https://www.instagram.com/explore/tags/sky/"]
    assert [(p["user"], p["thumb"]) for p in found["posts"]] == [("ana", "/files/instagram/ana/thumbs/C0.jpg"), ("ben", "/files/instagram/ben/thumbs/C1.jpg")]
    both = client.get("/tag/instagram?tag=%23sky%20%23sea&order=latest").json
    assert [p["user"] for p in both["posts"]] == ["ben"] and tabs == ["top", "recent"] and asked[1] == asked[0]


def test_scripts_are_sent_as_scripts_whatever_the_system_thinks(client):
    mimetypes.add_type("text/plain", ".js")             # as some programs do to Windows
    try:
        create_app()
        assert client.get("/static/js/app.js").mimetype == "text/javascript"
    finally:
        mimetypes.add_type("text/javascript", ".js")


def test_a_file_in_use_does_not_stop_the_cleanup(monkeypatch):
    old = [archive.ZIP_DIR / f"old{n}.zip" for n in range(2)]
    for path in old:
        path.write_bytes(b"x")
        os.utime(path, (1, 1))
    unlink = Path.unlink

    def busy(path, missing_ok=False):
        if path == old[0]:
            raise PermissionError("in use")
        unlink(path, missing_ok)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", busy)
        archive.prune()
    assert old[0].exists() and not old[1].exists()
    archive.prune()
    assert not old[0].exists()
