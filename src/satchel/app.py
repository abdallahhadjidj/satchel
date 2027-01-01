"""The application factory."""

from __future__ import annotations

import logging
import mimetypes
import re

from flask import Flask

from . import security, web
from .config import PKG_DIR
from .routes import accounts, archives, library, media, pages, profiles


class _WerkzeugAccessFilter(logging.Filter):
    """Drop duplicate Werkzeug access lines; web.py logs requests with timing and ids."""

    _access = re.compile(r'"(?:GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS)\s+\S+\s+HTTP/\d(?:\.\d)?"\s+\d{3}\b')

    def filter(self, record: logging.LogRecord) -> bool:
        return not self._access.search(record.getMessage())


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    logging.getLogger("werkzeug").addFilter(_WerkzeugAccessFilter())


# Windows lets other programs change these, and a browser doesn't run a script that is sent as plain text.
TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png",
         ".jpg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4"}


def create_app() -> Flask:
    _configure_logging()
    for ending, kind in TYPES.items():
        mimetypes.add_type(kind, ending)
    app = Flask("satchel.app", template_folder=str(PKG_DIR / "templates"),
                static_folder=str(PKG_DIR / "static"))
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = 1_048_576
    app.config["DEVICE"] = "phone"          # set by host.start(): "phone" or "computer"
    app.config["VERSION"] = ""             # of the app, if it has to say when there is a newer one
    app.config["READER"] = None           # set by host.start(): its wake() has new links in the library read
    security.init_app(app)
    web.init_app(app)
    for module in (accounts, pages, profiles, media, archives, library):
        app.register_blueprint(module.bp)
    return app


app = create_app()
