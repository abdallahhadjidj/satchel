"""Open Satchel's pages in a normal browser, to work on them without building an app.

    python tools/preview.py

preview.js stands in for the app around the pages, so it also shows what a new app has to provide.
Uses the cookies in ./data, if there are any.
"""

import secrets
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flask import redirect, request, send_file

from satchel import host

address, cookie = host.start(ROOT)

from satchel.app import app

app.config["TEMPLATES_AUTO_RELOAD"] = True
key = secrets.token_urlsafe(16)
guards = app.before_request_funcs[None]
guard = guards.pop(0)


def open_with_key(given):
    if not secrets.compare_digest(given.encode(), key.encode()):
        return "Use the address printed by tools/preview.py", 401
    response = redirect("/")
    response.headers["Set-Cookie"] = cookie
    return response


@app.before_request
def guard_but_let_the_browser_in():
    return None if request.endpoint == "preview" else guard()


@app.after_request
def add_stand_in(response):
    if response.mimetype == "text/html":
        page = response.get_data(as_text=True)
        response.set_data(page.replace("<script", '<script src="/preview.js" defer></script>\n    <script', 1))
    return response


app.add_url_rule("/preview/<given>", "preview", open_with_key)
app.add_url_rule("/preview.js", "preview_js", lambda: send_file(Path(__file__).with_suffix(".js")))

if __name__ == "__main__":
    print(f"\nOpen this in your browser:\n  {address}/preview/{key}\n\nCtrl+C stops it.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
