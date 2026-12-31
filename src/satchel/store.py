"""The database: what the library keeps, and small notes between the parts of the app."""

import json
import sqlite3
import time
from contextlib import contextmanager

from .config import DATABASE, PLATFORMS

# What was saved from a platform that Satchel doesn't read any more stays in the database, but isn't shown or checked
KNOWN = f"platform IN ({', '.join(map(repr, PLATFORMS))})"
SAID = (("description", "caption"), ("sound", "music"), ("location", "place"), ("gone", "gone"))      # name on the page, column

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS collections (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS collected (
    collection INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE, platform TEXT NOT NULL, pid TEXT NOT NULL,
    PRIMARY KEY (collection, platform, pid)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS bookmarks (      -- the library: links to posts of anyone, whose files aren't saved
    id INTEGER PRIMARY KEY, platform TEXT NOT NULL, pid TEXT NOT NULL, url TEXT NOT NULL, username TEXT COLLATE NOCASE,
    date TEXT, type TEXT, total INTEGER, caption TEXT, music TEXT, place TEXT, added REAL NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'waiting',  -- waiting to be read, ready or failed
    reason TEXT, tries INTEGER NOT NULL DEFAULT 0,
    looked REAL, gone REAL,                 -- when it was last seen online, and when it was found to be deleted
    UNIQUE (platform, pid)
);
"""


class Refused(ValueError):
    """Something the person asked for can't be done; the message says why."""


@contextmanager
def db():
    """A connection for one short piece of work, committed at the end."""
    con = sqlite3.connect(DATABASE, timeout=15)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        if not con.execute("PRAGMA user_version").fetchone()[0]:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript(SCHEMA + "PRAGMA user_version = 3;")
        with con:
            yield con
    finally:
        con.close()


# ---------------------------------------------------------------- small facts

def note(key, value=None):
    with db() as con:
        if value is None:
            con.execute("DELETE FROM notes WHERE key = ?", (key,))
        else:
            con.execute("INSERT OR REPLACE INTO notes VALUES (?, ?)", (key, json.dumps(value)))


def read_note(key, fallback=None):
    with db() as con:
        row = con.execute("SELECT value FROM notes WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else fallback


def rest_until(platform):
    return read_note(f"rest:{platform}", {}).get("until", 0)


def rest(platform, seconds, reason):
    note(f"rest:{platform}", {"until": time.time() + seconds, "reason": reason})
