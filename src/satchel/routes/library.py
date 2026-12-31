"""The library: links to posts, and collections of them."""

import re
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    render_template,
    request,
    send_file,
)

from .. import exports, library
from ..config import ANY_PLATFORM, APP_NAME, PLATFORMS, names
from ..helpers import fail
from ..store import Refused, read_note

bp = Blueprint("library", __name__, url_prefix="/library")


def reader():
    return current_app.config["READER"]


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@bp.errorhandler(Refused)
def refused(problem):
    return fail("refused", str(problem), 400)


@bp.route("")
@bp.route("/collection/<int:collection>")
def page(collection=0):
    return render_template("library.html", app_name=APP_NAME, platforms=PLATFORMS, collection=collection)


@bp.route("/state")
def state():
    """What the pages with the list of collections ask for every few seconds."""
    run = read_note("run")
    return jsonify(success=True, library=library.overview(), run=run if run and time.time() - run["at"] < 240 else None)


@bp.route("/posts")
def posts():
    return jsonify(success=True, posts=library.posts())


@bp.route(f"/picture/<{ANY_PLATFORM}:platform>/<pid>")
def picture(platform, pid):
    path = library.picture_path(platform, pid)
    if not re.fullmatch(r"[\w-]+", pid) or not path.is_file():
        abort(404)
    return send_file(path, conditional=True, max_age=86400)


def _chosen():
    return [post for post in _body().get("posts") or [] if isinstance(post, dict)]


def _keys():
    return [(str(post.get("platform")), str(post.get("id"))) for post in _chosen() if post.get("platform") in PLATFORMS]


@bp.route("/where", methods=["POST"])
def where():
    """For the menu that saves posts: which of them are here already, and the collections there are."""
    return jsonify(success=True, posts=library.where(_keys()), collections=library.overview()["collections"])


@bp.route("/save", methods=["POST"])
def save():
    """Add posts that are on the screen, straight into a collection when one is given."""
    return jsonify(success=True, added=library.keep(_chosen(), reader(), _body().get("collection")))


@bp.route("/remove", methods=["POST"])
def remove():
    library.forget([key for key in _keys() if re.fullmatch(r"[\w-]+", key[1])])
    return jsonify(success=True)


@bp.route("/collections", methods=["POST"])
def new_collection():
    return jsonify(success=True, id=library.add_collection(_body().get("name")))


@bp.route("/collections/<int:collection>", methods=["POST"])
def rename_collection(collection):
    library.rename_collection(collection, _body().get("name"))
    return jsonify(success=True)


@bp.route("/collections/<int:collection>/remove", methods=["POST"])
def remove_collection(collection):
    library.remove_collection(collection)
    return jsonify(success=True)


@bp.route("/collections/<int:collection>/posts", methods=["POST"])
def collect(collection):
    library.collect(collection, _keys(), _body().get("on") is not False)
    return jsonify(success=True)


@bp.route("/links", methods=["POST"])
def add_links():
    """Add the posts linked in `text`, and the chosen lists of an export that was read before."""
    body = _body()
    links, others = exports.links_in(str(body.get("text") or ""))
    chosen = exports.staged(body.get("token"), body.get("lists") or [])
    if body.get("token") and body.get("lists") and not chosen:
        raise Refused("Choose the file again, please.")
    if not links and not chosen:
        raise Refused("Links to profiles, stories and highlights can't be added, only to posts." if others
                             else f"Paste links to {names()} posts, or choose a file.")
    target = library.collection_called(body["collection"]) if body.get("collection") else None
    everything = {link[:2]: link for one in chosen for link in one["links"]} | {link[:2]: link for link in links}
    added = library.add_links(list(everything.values()), target)
    for one in chosen:                          # collections made on Instagram stay collections
        if one["collection"]:
            library.collect(library.collection_called(one["collection"]), [link[:2] for link in one["links"]])
    if added:
        reader().wake()
    return jsonify(success=True, added=added, known=len(everything) - added, others=others)


@bp.route("/links/<any(stop, retry, forget):what>", methods=["POST"])
def change_links(what):
    {"stop": library.stop_reading, "retry": library.retry_failed, "forget": library.forget_failed}[what]()
    if what == "retry":
        reader().wake()
    return jsonify(success=True)
