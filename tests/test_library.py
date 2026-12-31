"""The library of links."""

import json
import threading
import time
import zipfile
from types import SimpleNamespace

import pytest

from satchel import exports, library, reader, resolve, state, store, tiktok
from satchel.gdl import PostGone, PrivateProfile

LIKE = "https://www.tiktokv.com/share/video/7244387931941571867/"
SAVED = "https://www.instagram.com/reel/C_x-9_aBcD1/"


@pytest.fixture
def world(monkeypatch, client):
    """An empty library, and single posts that can be read, deleted or private."""
    for name in ("", "-wal", "-shm"):
        store.DATABASE.with_name(store.DATABASE.name + name).unlink(missing_ok=True)
    world = SimpleNamespace(gone=set(), by={}, private=set(), woken=0)

    def resolve_media(name, _key, _kind, pid, **_options):
        if pid in world.gone:
            raise PostGone
        if pid in world.private:
            raise PrivateProfile
        state.POST_FACTS[name, pid] = {"id": pid, "user": world.by.get(pid, "nora"), "date": "2026-01-02T10:00:00+00:00",
                                       "description": f"post {pid}", "music": {"title": "Song", "author": None}}
        return None, [{"kind": "video", "url": f"https://x.test/{pid}.mp4", "ext": "mp4", "name": f"{pid}.mp4"}]
    monkeypatch.setattr(reader, "resolve_media", resolve_media)
    monkeypatch.setattr(reader, "BULK_PACE", {"tiktok": (0, 0), "instagram": (0, 0)})
    monkeypatch.setattr(library, "_save", lambda _session, url, path, _check: path.write_bytes(url.encode()) and 200)
    monkeypatch.setattr(library, "_pool", SimpleNamespace(submit=lambda work, *args: work(*args)))

    def check():
        one = reader.Reader()
        one.asked = one.running = True
        one._run()

    def wake():
        world.woken += 1
    world.check, world.wake = check, wake
    world.links = lambda: {p["id"]: p for p in library.posts()}
    monkeypatch.setitem(client.application.config, "READER", world)
    return world


def bring_in(text, collection=None):
    return library.add_links(exports.links_in(text)[0], collection)


def test_gallery_dl_says_when_a_post_is_deleted(monkeypatch):
    class Extractor:
        session = None

        def __init__(self, status):
            self.status = status

        def _check_status_code(self, detail, *_args):
            return False

        def __iter__(self):
            self._check_status_code({"statusCode": self.status}, "", "post")
            return iter(())
    monkeypatch.setattr(tiktok, "reuse_profile_page", lambda *_a: None)
    for status, error in ((10204, PostGone), (10222, PrivateProfile)):
        monkeypatch.setattr(resolve, "gdl", lambda *_a, s=status, **_k: Extractor(s))
        with pytest.raises(error):
            resolve.resolve_media("tiktok", "x", "posts", "1", force=True)
    monkeypatch.setattr(resolve, "gdl", lambda *_a, **_k: Extractor(10231))        # not shown in this country
    assert resolve.resolve_media("tiktok", "y", "posts", "2")[1] == []


def test_links_are_found_in_any_text():
    links, others = exports.links_in(f"look {LIKE} and {SAVED}?igsh=1, https://vm.tiktok.com/ZM1/ {LIKE} https://www.tiktok.com/@sara")
    assert [link[:2] for link in links] == [("tiktok", "7244387931941571867"), ("instagram", "C_x-9_aBcD1"), ("tiktok", "~ZM1")]
    assert others == 1
    assert exports.links_in("https://tiktok.com.evil.test/@a/video/7244387931941571867")[0] == []


def test_a_link_is_read_but_its_files_stay_online(world):
    world.by = {"C_x-9_aBcD1": "a_b"}
    assert bring_in(f"{LIKE} {SAVED}") == 2
    world.check()
    found = world.links()
    assert list(found) == ["7244387931941571867", "C_x-9_aBcD1"]           # in the order they were given
    one = found["C_x-9_aBcD1"]
    assert (one["user"], one["sound"], one["type"], one["url"]) == ("a_b", "Song", "video", "https://www.instagram.com/p/C_x-9_aBcD1/")
    assert found["7244387931941571867"]["url"] == "https://www.tiktok.com/@nora/video/7244387931941571867"
    assert bring_in(LIKE) == 0


def test_what_cannot_be_read_says_why(world, monkeypatch):
    world.gone, world.private = {"7244387931941571867"}, {"7244387931941571860"}
    bring_in(" ".join(LIKE.replace("867", end) for end in ("867", "860")))
    world.check()
    seen = library.overview()
    assert {one["url"][-3:]: one["reason"] for one in seen["links"]["problems"]} == {"867": "It was deleted.", "860": "This account is private."}
    assert seen["posts"] == 0 and seen["links"]["failed"] == 2
    world.private = set()
    library.retry_failed()
    world.check()
    assert library.overview()["posts"] == 1
    library.forget_failed()
    assert library.overview()["links"]["failed"] == 0 and library.overview()["posts"] == 1


def test_too_many_requests_pauses_the_reading(world, monkeypatch):
    monkeypatch.setattr(reader, "resolve_media", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("429 Too Many Requests")))
    bring_in(LIKE)
    world.check()
    seen = library.overview()["links"]
    assert seen["waiting"] == 1 and seen["rest"]["until"] > time.time() and library.next_link() is None


def test_short_links_lead_to_their_post(world, monkeypatch):
    monkeypatch.setattr(library, "parse_direct_url", lambda url: {"url": "https://www.tiktok.com/@nora/video/7244387931941571867"}
                        if "good" in url else None)
    target = library.add_collection("Mine")
    bring_in("https://vm.tiktok.com/good/ https://vm.tiktok.com/good2/ https://vm.tiktok.com/bad/", target)
    world.check()
    assert world.links()["7244387931941571867"]["collections"] == [target]
    assert library.overview()["posts"] == 1 and library.overview()["links"]["failed"] == 1


def test_stopping_leaves_what_was_read(world):
    target = library.add_collection("Mine")
    bring_in(LIKE, target)
    world.check()
    bring_in(SAVED, target)
    library.stop_reading()
    assert list(world.links()) == ["7244387931941571867"] and library.overview()["collections"][0]["count"] == 1


def test_posts_are_looked_up_again_after_a_while(world):
    bring_in(LIKE)
    world.check()
    with store.db() as con:
        con.execute("UPDATE bookmarks SET looked = 1")
    world.gone = {"7244387931941571867"}
    world.check()
    assert world.links()["7244387931941571867"]["gone"]


def test_a_tiktok_export(tmp_path):
    path = tmp_path / "TikTok_Data.zip"
    data = {"Likes and Favorites": {"Favorite Videos": {"FavoriteVideoList": [{"Date": "x", "Link": LIKE}]},
                                    "Like List": {"ItemFavoriteList": [{"date": "x", "link": LIKE.replace("867", "001")}, {"link": LIKE}]}},
            "Your Activity": {"Watch History": {"VideoList": [{"Link": LIKE.replace("867", "002")}]}},
            "Direct Message": {"Direct Messages": {"ChatHistory": {"a": [{"Content": LIKE.replace("867", "003")}]}}}}
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("user_data_tiktok.json", json.dumps(data))
    found = [(one["name"], one["on"], len(one["links"])) for one in exports.read_export([path])]
    assert found == [("Favorite videos", True, 1), ("Liked posts", True, 2), ("Links in messages", False, 1), ("Watch history", False, 1)]


def test_an_instagram_export_keeps_its_collections(tmp_path):
    path = tmp_path / "instagram.zip"
    base = "your_instagram_activity/"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(base + "saved/saved_posts.json", json.dumps(
            {"saved_saved_media": [{"title": "a", "string_map_data": {"Saved on": {"href": SAVED, "timestamp": 1}}}]}))
        archive.writestr(base + "saved/saved_collections.json", json.dumps({"saved_saved_collections": [
            {"title": "Collection", "string_map_data": {"Name": {"value": "G\u00c3\u00a2teaux"}}},
            {"string_map_data": {"Name": {"href": SAVED, "value": "a"}}}]}))
        archive.writestr(base + "likes/liked_posts.html", f'<a href="{SAVED}?x=1&amp;y=2">x</a>')
        archive.writestr("media/posts/a.jpg", b"\0")
    found = {(one["name"], one["collection"]): len(one["links"]) for one in exports.read_export([path])}
    assert found == {("Saved posts", None): 1, ("In collections", "Gâteaux"): 1, ("Liked posts", None): 1}


def test_files_that_are_no_export_are_refused(tmp_path, monkeypatch):
    (tmp_path / "a.png").write_bytes(b"\x89PNG\0\0")
    (tmp_path / "b.txt").write_text("nothing")
    with pytest.raises(exports.Unreadable):
        exports.stage([tmp_path / "a.png"])
    with pytest.raises(exports.Unreadable):
        exports.stage([tmp_path / "b.txt"])
    monkeypatch.setattr(exports, "MOST_BYTES", 1000)
    with zipfile.ZipFile(tmp_path / "bomb.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("a.json", " " * 100_000)
    with pytest.raises(exports.Unreadable, match="too big"):
        exports.stage([tmp_path / "bomb.zip"])


def test_adding_links_from_the_page(client, world, tmp_path):
    (tmp_path / "liked_posts.txt").write_text(LIKE)
    staged = exports.stage([tmp_path / "liked_posts.txt"])
    done = client.post("/library/links", json={"text": SAVED, "token": staged["token"], "lists": [0], "collection": "Recipes"}).json
    assert (done["added"], world.woken) == (2, 1)
    world.check()
    seen = client.get("/library/state").json["library"]
    assert seen["posts"] == 2 and [(one["name"], one["count"]) for one in seen["collections"]] == [("Recipes", 2)]
    assert client.post("/library/links", json={"text": "https://www.tiktok.com/@sara"}).status_code == 400
    assert client.post("/library/links", json={"token": "old", "lists": [0]}).json["error"] == "Choose the file again, please."


def test_saving_a_post_that_is_on_the_screen(client, world, monkeypatch):
    monkeypatch.setitem(state.COVERS, ("tiktok", "nora", "77777777777"), ("https://p16.tiktokcdn.com/a.jpg", None))
    made = client.post("/library/collections", json={"name": " Best  of "}).json["id"]
    assert client.post("/library/collections", json={"name": "best of"}).status_code == 400
    one = {"platform": "tiktok", "id": "77777777777", "user": "Nora", "description": "Pâtes", "type": "photo", "total": 3, "date": "2026-01-02"}
    assert client.post("/library/save", json={"posts": [one, {**one, "id": "../x"}, {**one, "platform": "other"}]}).json["added"] == 1
    assert client.post("/library/save", json={"posts": [one], "collection": made}).json["added"] == 0
    kept = client.get("/library/posts").json["posts"]
    assert [(p["user"], p["description"], p["total"], p["collections"], p["url"]) for p in kept] == \
        [("nora", "Pâtes", 3, [made], "https://www.tiktok.com/@nora/photo/77777777777")]
    assert client.get(kept[0]["thumb"]).data == b"https://p16.tiktokcdn.com/a.jpg" and not world.woken
    seen = client.post("/library/where", json={"posts": [one, {**one, "id": "8"}]}).json
    assert seen["posts"] == {"tiktok:77777777777": [made]} and seen["collections"][0]["count"] == 1
    client.post(f"/library/collections/{made}/posts", json={"posts": [one], "on": False})
    assert client.get("/library/posts").json["posts"][0]["collections"] == []
    assert client.post("/library/collections/99/posts", json={"posts": [one]}).status_code == 400
    client.post("/library/remove", json={"posts": [one]})
    assert client.get("/library/posts").json["posts"] == [] and client.get(kept[0]["thumb"]).status_code == 404
    for path in ("/library", f"/library/collection/{made}"):
        assert client.get(path).status_code == 200


def test_a_post_without_a_picture_is_read_later(client, world):
    client.post("/library/save", json={"posts": [{"platform": "tiktok", "id": "77777777777", "user": "nora", "description": "Mine"}]})
    assert world.woken == 1 and library.next_link()["pid"] == "77777777777"
    assert "77777777777" in world.links() and library.overview()["links"]["waiting"] == 0       # it is there meanwhile
    world.gone = {"77777777777"}
    world.check()
    assert world.links()["77777777777"]["gone"] and world.links()["77777777777"]["description"] == "Mine"


def test_links_are_read_in_the_background(client, world, monkeypatch):
    phone = reader.Reader()
    monkeypatch.setitem(client.application.config, "READER", phone)
    assert client.get("/library").status_code == 200
    client.post("/library/links", json={"text": f"{LIKE} {SAVED}"})
    for thread in threading.enumerate():
        if thread.name == "satchel-reader":
            thread.join(10)
    seen = client.get("/library/state").json
    assert seen["library"]["posts"] == 2 and seen["run"] is None and not phone.running


def test_what_is_left_of_a_platform_that_was_removed_does_no_harm(client):
    """It stays in the database, out of sight."""
    before, shown = library.overview(), len(library.posts())
    with store.db() as con:
        which = con.execute("INSERT INTO collections (name, created) VALUES ('Old', 1)").lastrowid
        con.execute("INSERT INTO bookmarks (platform, pid, url, username, state, added) VALUES ('oldsite', '1', 'https://old.example/1', 'nora', 'ready', 1)")
        con.execute("INSERT INTO bookmarks (platform, pid, url, state, added) VALUES ('oldsite', '2', 'https://old.example/2', 'waiting', 1)")
        con.execute("INSERT INTO collected VALUES (?, 'oldsite', '1')", (which,))
    try:
        after = library.overview()
        assert (after["posts"], after["links"]) == (before["posts"], before["links"]) and len(library.posts()) == shown
        assert next(c["count"] for c in after["collections"] if c["id"] == which) == 0
        assert all(post["platform"] != "oldsite" for post in library.to_look_up(1000))
        assert client.get("/library").status_code == 200
    finally:
        with store.db() as con:
            con.execute("DELETE FROM collections WHERE id = ?", (which,))
            con.execute("DELETE FROM collected WHERE platform = 'oldsite'")
            con.execute("DELETE FROM bookmarks WHERE platform = 'oldsite'")
