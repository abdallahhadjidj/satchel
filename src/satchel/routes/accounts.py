"""Sign-ins and downloader updates."""

import os

from flask import Blueprint, current_app, render_template
from gallery_dl.version import __version__ as downloader_version

from ..config import APP_NAME, COOKIES, PLATFORMS

bp = Blueprint("accounts", __name__)


@bp.route("/accounts")
def page():
    accounts = [{"id": name, "name": PLATFORMS[name]["name"], "signed_in": os.path.exists(path),
                 "without": PLATFORMS[name].get("without")}
                for name, path in COOKIES.items()]
    return render_template("accounts.html", app_name=APP_NAME, accounts=accounts,
                           downloader_version=downloader_version, newer=current_app.config.get("NEWER"))
