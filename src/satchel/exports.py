"""Find post links in pasted text and in the data exports of TikTok and Instagram.

The layout of an export changes now and then, so nothing depends on it: links are looked for everywhere,
and the names around them only say which list they belong to.
"""

import html
import json
import re
import secrets
import zipfile
from pathlib import Path

MOST_BYTES = 300 * 1024 ** 2        # of text in one export; its photos and videos aren't read
MOST_LINKS = 50_000

URL_RE = re.compile(r"https?://[^\s\"'<>\\]+", re.IGNORECASE)
TIKTOK_RE = re.compile(r"https?://(?:www\.|m\.)?tiktokv?\.com/(?:@([\w.-]*)|share)/(?:video|photo)/(\d{5,25})", re.IGNORECASE)
SHORT_RE = re.compile(r"https?://(?:(?:vm|vt)\.tiktok\.com|(?:www\.)?tiktok\.com/t)/([\w-]+)", re.IGNORECASE)
INSTAGRAM_RE = re.compile(r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([\w-]{5,60})", re.IGNORECASE)

# What the names around a link mean: (word in them, name of the list, ticked at first). The first match counts.
LISTS = (
    ("message", "Links in messages", False),
    ("comment", "Commented posts", False),
    ("saved_collections", "In collections", True),
    ("saved", "Saved posts", True),
    ("favorite video", "Favorite videos", True),
    ("favoritevideo", "Favorite videos", True),
    ("like list", "Liked posts", True),
    ("itemfavoritelist", "Liked posts", True),
    ("liked_posts", "Liked posts", True),
    ("likes_media", "Liked posts", True),
    ("browsing history", "Watch history", False),
    ("watch history", "Watch history", False),
    ("share history", "Shared posts", False),
)
OTHER = ("Other links", False)


class Unreadable(ValueError):
    """The file isn't something links can be read from; the message says why."""


def post_link(url):
    """(platform, post id, address) of a link to a single post, or None. A short link's id is "~" and its code."""
    if match := TIKTOK_RE.match(url):
        return "tiktok", match[2], f"https://www.tiktok.com/@{match[1] or ''}/video/{match[2]}"
    if match := SHORT_RE.match(url):
        return "tiktok", f"~{match[1]}", f"https://vm.tiktok.com/{match[1]}/"
    if match := INSTAGRAM_RE.match(url):
        return "instagram", match[1], f"https://www.instagram.com/p/{match[1]}/"
    return None


def links_in(text):
    """The posts linked in a text, each once, and how many other links there were."""
    found, others = {}, 0
    for url in URL_RE.findall(text):
        link = post_link(url)
        if link:
            found[link[:2]] = link
        else:
            others += 1
    return list(found.values()), others


# ---------------------------------------------------------------- exports

def _list_of(names):
    names = names.lower()
    return next(((label, on) for word, label, on in LISTS if word in names), OTHER)


def _repaired(name):
    """Instagram writes every byte of a letter such as é as a letter of its own."""
    try:
        return name.encode("latin-1").decode()
    except UnicodeError:
        return name


def _texts(value):
    """Every string in a piece of JSON."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for part in value.values() if isinstance(value, dict) else value:
            yield from _texts(part)


def _collection_name(entry):
    """The name in an entry of saved_collections.json that begins a collection instead of being a post in one."""
    if not isinstance(entry, dict) or any(post_link(text) for text in _texts(entry)):
        return None
    for data in entry.values():
        name = data.get("Name") if isinstance(data, dict) else None
        if isinstance(name, dict) and isinstance(name.get("value"), str):
            return _repaired(name["value"]).strip()[:80] or None
    return None


def _walk(value, names, put):
    """Go through JSON, handing each link to put(link, names around it, collection)."""
    if isinstance(value, dict):
        for key, part in value.items():
            _walk(part, f"{names}/{key}", put)
    elif isinstance(value, list):
        collection = None
        for part in value:
            if "saved_collections" in names.lower():
                name = _collection_name(part)
                if name:
                    collection = name
                    continue
                for text in _texts(part):
                    put(text, names, collection)
            else:
                _walk(part, names, put)
    elif isinstance(value, str):
        put(value, names, None)


def _members(path):
    """(name, text) of the readable files in an export, which is a ZIP or one file of it."""
    if zipfile.is_zipfile(path):
        left = MOST_BYTES
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if member.is_dir() or not member.filename.lower().endswith((".json", ".html", ".txt")):
                    continue
                with archive.open(member) as file:
                    body = file.read(left + 1)          # the size in the ZIP's index may be a lie
                left -= len(body)
                if left < 0:
                    raise Unreadable("This export is too big to read.")
                yield member.filename, body.decode("utf-8", "replace")
        return
    path = Path(path)
    if path.stat().st_size > MOST_BYTES:
        raise Unreadable("This file is too big to read.")
    body = path.read_bytes()
    if b"\0" in body[:4096]:
        raise Unreadable("Choose the ZIP you got from TikTok or Instagram, or a JSON, HTML or text file from it.")
    yield path.name, body.decode("utf-8", "replace")


def read_export(paths):
    """The posts in the files, by list: [{name, on, collection, links}], the lists people want first."""
    lists = {}

    def add(link, label, on, collection=None):
        found = lists.setdefault((label, collection), {"name": label, "on": on, "collection": collection, "links": {}})
        if len(found["links"]) < MOST_LINKS:
            found["links"][link[:2]] = link

    def put(text, names, collection):
        for url in URL_RE.findall(text) if "http" in text else ():
            if link := post_link(url):
                add(link, *_list_of(names), collection)

    for path in paths:
        try:
            for name, text in _members(path):
                if name.lower().endswith(".json"):
                    try:
                        _walk(json.loads(text), name, put)
                        continue
                    except (ValueError, RecursionError):
                        pass
                put(html.unescape(text), name, None)
                if name == Path(path).name and _list_of(name) == OTHER and (OTHER[0], None) in lists:
                    lists[OTHER[0], None]["on"] = True         # a file of links that someone made
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as exc:
            raise Unreadable("This ZIP is damaged or locked. Download the export again.") from exc
    found = [{**one, "links": list(one["links"].values())} for one in lists.values()]
    return sorted(found, key=lambda one: (not one["on"], one["name"], one["collection"] or ""))


# ---- an export that was read waits here until the person has chosen its lists
_waiting = {}


def stage(paths):
    """Read files and keep the result for a moment. Returns what the page shows of it."""
    found = read_export(paths)
    if not found:
        raise Unreadable("No links to TikTok or Instagram posts in that file.")
    token = secrets.token_hex(8)
    _waiting.clear()
    _waiting[token] = found
    return {"token": token, "lists": [{"name": one["name"], "on": one["on"], "collection": one["collection"],
                                       "count": len(one["links"])} for one in found]}


def staged(token, chosen):
    found = _waiting.get(token, ())
    return [one for number, one in enumerate(found) if number in chosen]
