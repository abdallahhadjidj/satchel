"""The library: links to posts of anyone, sorted into collections. Only what a post says and a small
picture are kept here. Its photos and videos stay online until someone saves them."""

import os
import re
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .config import DATA_DIR, PLATFORMS, USER_OK
from .helpers import discard, log
from .links import parse_direct_url, post_url
from .media import _save
from .state import COVERS
from .store import KNOWN, SAID, Refused, db, read_note, rest_until

PICTURES = DATA_DIR / "library"
PICTURE = 400                       # pixels wide
MOST_LINKS = 50_000                 # in the library
MOST_TRIES = 3                      # to read one
LOOK_AGAIN = 30 * 86400             # before a post is looked up again, to see if it is still online
TYPES = ("video", "photo", "mixed")
_pool = ThreadPoolExecutor(3, thread_name_prefix="satchel-picture")


# ---------------------------------------------------------------- collections

def _collection_name(name):
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise Refused("Give this collection a name.")
    return name


def add_collection(name):
    name = _collection_name(name)
    try:
        with db() as con:
            return con.execute("INSERT INTO collections (name, created) VALUES (?, ?)", (name, time.time())).lastrowid
    except sqlite3.IntegrityError:
        raise Refused(f"There is already a collection called {name}.") from None


def collection_called(name):
    """The collection with this name, made if there is none."""
    with db() as con:
        row = con.execute("SELECT id FROM collections WHERE name = ?", (_collection_name(name),)).fetchone()
    return row["id"] if row else add_collection(name)


def rename_collection(collection, name):
    name = _collection_name(name)
    try:
        with db() as con:
            con.execute("UPDATE collections SET name = ? WHERE id = ?", (name, collection))
    except sqlite3.IntegrityError:
        raise Refused(f"There is already a collection called {name}.") from None


def remove_collection(collection):
    with db() as con:
        con.execute("DELETE FROM collections WHERE id = ?", (collection,))


def collect(collection, keys, on=True):
    """Put posts of the library, given as (platform, id), into a collection or take them out."""
    with db() as con:
        if con.execute("SELECT 1 FROM collections WHERE id = ?", (collection,)).fetchone() is None:
            raise Refused("That collection isn't there any more.")
        con.executemany("INSERT OR IGNORE INTO collected SELECT ?, platform, pid FROM bookmarks WHERE platform = ? AND pid = ?" if on
                        else "DELETE FROM collected WHERE collection = ? AND platform = ? AND pid = ?",
                        [(collection, *key) for key in keys])


# ---------------------------------------------------------------- pictures

def picture_path(platform, pid):
    return PICTURES / f"{platform}_{pid}.jpg"


def _shrink_on_android(path):
    from android.graphics import Bitmap, BitmapFactory
    from java.io import FileOutputStream
    whole = BitmapFactory.decodeFile(str(path))
    if whole and whole.getWidth() > PICTURE:
        small = Bitmap.createScaledBitmap(whole, PICTURE, whole.getHeight() * PICTURE // whole.getWidth(), True)
        out = FileOutputStream(str(path))
        small.compress(Bitmap.CompressFormat.JPEG, 80, out)
        out.close()


def _shrink_on_windows(path):
    import clr
    for part in ("PresentationCore", "WindowsBase"):        # of Windows itself
        clr.AddReference(f"{part}, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
    from System import Uri
    from System.IO import File
    from System.Windows.Media import ScaleTransform
    from System.Windows.Media.Imaging import (
        BitmapCacheOption,
        BitmapCreateOptions,
        BitmapDecoder,
        BitmapFrame,
        JpegBitmapEncoder,
        TransformedBitmap,
    )
    whole = BitmapDecoder.Create(Uri(str(path)), BitmapCreateOptions(0), BitmapCacheOption.OnLoad).Frames[0]
    if whole.PixelWidth > PICTURE:
        part = PICTURE / whole.PixelWidth
        encoder = JpegBitmapEncoder()
        encoder.QualityLevel = 80
        encoder.Frames.Add(BitmapFrame.Create(TransformedBitmap(whole, ScaleTransform(part, part))))
        out = File.Create(str(path))
        encoder.Save(out)
        out.Close()


def _shrink(path):
    try:
        if hasattr(sys, "getandroidapilevel"):
            return _shrink_on_android(path)
        if sys.platform == "win32":
            return _shrink_on_windows(path)
        from gi.repository import GdkPixbuf
        if GdkPixbuf.Pixbuf.get_file_info(str(path))[1] > PICTURE:
            GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), PICTURE, -1, True).savev(str(path), "jpeg", ["quality"], ["80"])
    except Exception as exc:                    # it stays as large as it came
        log.info("picture not made smaller type=%s", type(exc).__name__)


def keep_picture(platform, pid, session, url):
    """Keep a small copy of a post's cover, as the address of the original works for some days only."""
    path = picture_path(platform, pid)
    part = path.with_suffix(f".{threading.get_ident()}.new")
    try:
        PICTURES.mkdir(parents=True, exist_ok=True)
        if not 200 <= _save(session, url, part, lambda _size: None) < 300:
            return False
        _shrink(part)
        part.replace(path)
        return True
    except Exception as exc:
        log.info("no picture kept type=%s", type(exc).__name__)
        part.unlink(missing_ok=True)
        return False


def _picture_of(platform, user, pid, reader):
    """The picture of a post on the screen: from the profile's list."""
    if picture_path(platform, pid).exists():
        return
    done = False
    if cover := COVERS.get((platform, user, pid)):
        done = keep_picture(platform, pid, cover[1], cover[0])
    with db() as con:               # without one, the reader reads the post, which finds one
        con.execute("UPDATE bookmarks SET state = ?, tries = 0, looked = ? WHERE platform = ? AND pid = ?",
                    ("ready" if done else "waiting", time.time(), platform, pid))
    if not done:
        reader.wake()


# ---------------------------------------------------------------- posts

def _room(con, more):
    if more > MOST_LINKS - con.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0]:
        raise Refused(f"That's too many. A library can hold {MOST_LINKS:,} posts.")


def keep(posts, reader, collection=None):
    """Add posts that are on the screen, as the page knows them. Returns how many are new."""
    rows, now = {}, time.time()
    for post in posts:
        platform, pid, user = (str(post.get(name) or "") for name in ("platform", "id", "user"))
        user = user.lower()
        if platform not in PLATFORMS or not re.fullmatch(r"[\w-]{1,60}", pid) or not USER_OK.fullmatch(user):
            continue
        said = [str(post.get(name) or "")[:10_000] or None for name in ("description", "sound", "location")]
        kind = post.get("type") if post.get("type") in TYPES else None
        total = post.get("total") if isinstance(post.get("total"), int) else None
        rows[platform, pid] = (platform, pid, post_url(platform, user, pid, kind), user, str(post.get("date") or "")[:40] or None,
                               kind, total, *said, now, now)
    with db() as con:
        _room(con, len(rows))
        before = con.total_changes
        con.executemany("""INSERT INTO bookmarks (platform, pid, url, username, date, type, total, caption, music, place, added, looked, state)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready') ON CONFLICT DO UPDATE SET username = excluded.username,
            date = excluded.date, type = excluded.type, caption = excluded.caption, state = 'ready' WHERE username IS NULL""",
            reversed(rows.values()))
        added = con.total_changes - before
    if collection:
        collect(collection, rows)
    for (platform, pid), row in rows.items():
        _pool.submit(_picture_of, platform, row[3], pid, reader)
    return added


def forget(keys):
    """Take posts out of the library and out of its collections."""
    with db() as con:
        for table in ("collected", "bookmarks"):
            con.executemany(f"DELETE FROM {table} WHERE platform = ? AND pid = ?", keys)
    for platform, pid in keys:
        discard(picture_path(platform, pid))


def where(keys):
    """Which of these posts are in the library: {"platform:id": [its collections]}."""
    found = {}
    with db() as con:
        for platform, pid in keys:
            if con.execute("SELECT 1 FROM bookmarks WHERE platform = ? AND pid = ?", (platform, pid)).fetchone():
                found[f"{platform}:{pid}"] = [row[0] for row in con.execute(
                    "SELECT collection FROM collected WHERE platform = ? AND pid = ?", (platform, pid))]
    return found


def posts():
    """Every post in the library that was read, the one added last first."""
    with db() as con:
        rows = con.execute(f"SELECT * FROM bookmarks WHERE username IS NOT NULL AND {KNOWN} ORDER BY added DESC, id DESC").fetchall()
        inside = {}
        for row in con.execute("SELECT * FROM collected"):
            inside.setdefault((row["platform"], row["pid"]), []).append(row["collection"])
    pictures = set(os.listdir(PICTURES)) if PICTURES.is_dir() else ()
    found = []
    for row in rows:
        platform, pid = row["platform"], row["pid"]
        post = {"id": pid, "platform": platform, "user": row["username"], "kind": "posts", "date": row["date"], "type": row["type"] or "video",
                "url": row["url"], "total": row["total"], "thumb": f"/library/picture/{platform}/{pid}"
                if picture_path(platform, pid).name in pictures else None, "collections": inside.get((platform, pid), [])}
        post.update({name: row[column] for name, column in SAID if row[column]})
        found.append(post)
    return found


# ---------------------------------------------------------------- links that have to be read first

def add_links(links, collection=None):
    """Add posts, given as exports.post_link() returns them. The reader reads them. Returns how many are new."""
    now = time.time()
    with db() as con:
        _room(con, len(links))
        before = con.total_changes
        con.executemany("INSERT INTO bookmarks (platform, pid, url, added) VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE "
                        "SET state = 'waiting', tries = 0, reason = NULL WHERE state = 'failed'",
                        [(*link, now) for link in reversed(links)])         # the first one stays on top
        added = con.total_changes - before
    if collection:
        collect(collection, [link[:2] for link in links])
    return added


def next_link(skip=()):
    """The next link to read on a platform that isn't resting; None when there is none."""
    ready = [name for name in PLATFORMS if name not in skip and rest_until(name) <= time.time()]
    with db() as con:
        row = con.execute(f"SELECT * FROM bookmarks WHERE state = 'waiting' AND platform IN ({','.join('?' * len(ready))}) "
                          "ORDER BY tries, added DESC, id DESC LIMIT 1", ready).fetchone()
    return dict(row) if row else None


def link_read(row, facts, kind, total):
    music = facts.get("music") or {}
    with db() as con:
        con.execute("""UPDATE bookmarks SET state = 'ready', reason = NULL, gone = NULL, username = ?, date = ?, type = ?, total = ?,
            caption = ?, music = ?, place = ?, looked = ?, url = ? WHERE id = ?""",
            (facts["user"], facts["date"], kind, total, facts["description"] or None,
             " — ".join(filter(None, (music.get("title"), music.get("author")))) or None, facts.get("location"), time.time(),
             post_url(row["platform"], facts["user"], row["pid"], kind), row["id"]))


def link_failed(row, reason, final=False, gone=False):
    """Count a failed try. A post that is in the library with its details stays there."""
    final = final or row["tries"] + 1 >= MOST_TRIES
    state = "waiting" if not final else "ready" if row["username"] else "failed"
    with db() as con:
        con.execute("UPDATE bookmarks SET tries = tries + 1, reason = ?, state = ?, gone = ? WHERE id = ?",
                    (reason, state, time.time() if gone else None, row["id"]))


def follow_short_link(row):
    """Find the post behind a short link. Returns the row to go on with, or None if there is no such post,
    or if it is in the library already."""
    from .exports import post_link
    found = parse_direct_url(row["url"])
    link = found and post_link(found["url"])
    if not link:
        link_failed(row, "This short link doesn't lead to a post.", final=True)
        return None
    with db() as con:
        con.execute("INSERT OR IGNORE INTO collected SELECT collection, ?, ? FROM collected WHERE platform = ? AND pid = ?",
                    (*link[:2], row["platform"], row["pid"]))
        con.execute("DELETE FROM collected WHERE platform = ? AND pid = ?", (row["platform"], row["pid"]))
        if con.execute("SELECT 1 FROM bookmarks WHERE platform = ? AND pid = ?", link[:2]).fetchone():
            con.execute("DELETE FROM bookmarks WHERE id = ?", (row["id"],))
            return None
        con.execute("UPDATE bookmarks SET pid = ?, url = ? WHERE id = ?", (*link[1:], row["id"]))
    return {**row, "pid": link[1], "url": link[2]}


def _forget_unread(state):
    with db() as con:
        which = "SELECT platform, pid FROM bookmarks WHERE state = ? AND username IS NULL"
        con.execute(f"DELETE FROM collected WHERE (platform, pid) IN ({which})", (state,))
        con.execute("DELETE FROM bookmarks WHERE state = ? AND username IS NULL", (state,))


def stop_reading():
    _forget_unread("waiting")


def forget_failed():
    _forget_unread("failed")


def retry_failed():
    with db() as con:
        con.execute("UPDATE bookmarks SET state = 'waiting', tries = 0 WHERE state = 'failed'")


def to_look_up(limit):
    """Posts that weren't seen online for a while."""
    with db() as con:
        return [dict(row) for row in con.execute(
            f"SELECT * FROM bookmarks WHERE {KNOWN} AND state = 'ready' AND gone IS NULL AND COALESCE(looked, 0) < ? ORDER BY looked LIMIT ?",
            (time.time() - LOOK_AGAIN, limit))]


def looked_at(which, there):
    """Remember what a look found: True, False when the post is deleted, or None when that couldn't be said."""
    now = time.time()
    with db() as con:
        con.execute("UPDATE bookmarks SET looked = ?, gone = ? WHERE id = ?", (now, now if there is False else None, which))


# ---------------------------------------------------------------- for the pages

def overview():
    """Counts for the sidebar and the Library page."""
    now = time.time()
    with db() as con:
        collections = [dict(row) for row in con.execute(
            f"""SELECT collections.id, name, COUNT(username) AS count FROM collections LEFT JOIN collected ON collection = collections.id
               LEFT JOIN (SELECT * FROM bookmarks WHERE {KNOWN}) USING (platform, pid) GROUP BY collections.id ORDER BY name COLLATE NOCASE""")]
        total, gone, looked = con.execute("SELECT COUNT(*), COUNT(gone), COALESCE(SUM(looked), 0) FROM bookmarks "
                                            f"WHERE username IS NOT NULL AND {KNOWN}").fetchone()
        unread = {row["state"]: row["n"] for row in con.execute(
            f"SELECT state, COUNT(*) AS n FROM bookmarks WHERE username IS NULL AND {KNOWN} GROUP BY state")}
        failed = [dict(row) for row in con.execute(
            f"SELECT url, reason FROM bookmarks WHERE state = 'failed' AND {KNOWN} ORDER BY id DESC LIMIT 200")]
        waiting_on = {row[0] for row in con.execute(
            f"SELECT DISTINCT platform FROM bookmarks WHERE state = 'waiting' AND username IS NULL AND {KNOWN}")}
    rests = [read_note(f"rest:{platform}", {}) for platform in waiting_on]
    rests = [rest for rest in rests if rest.get("until", 0) > now]
    return {"posts": total, "gone": gone, "look": round(looked), "collections": collections,
            "links": {"waiting": unread.get("waiting", 0), "failed": unread.get("failed", 0), "problems": failed,
                      "rest": rests[0] if rests and len(rests) == len(waiting_on) else None}}
