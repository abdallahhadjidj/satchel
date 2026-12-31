"""Shared test setup.

The data directory is redirected before anything imports satchel, so tests never
touch real cookies or cached media.
"""

import os
import tempfile

_DATA = tempfile.TemporaryDirectory(prefix="satchel-tests-")
os.environ["SATCHEL_DATA_DIR"] = _DATA.name

import pytest
from flask.testing import FlaskClient

from satchel import security, state
from satchel.app import app


class _Window(FlaskClient):
    """The app's own window: has the cookie, and sends the CSRF token as the page's JavaScript does."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_cookie(security.COOKIE, security.session_cookie(self.application).split(";")[0].partition("=")[2])

    def post(self, *args, csrf=True, **kwargs):
        if csrf:
            with self.session_transaction() as session:
                token = session.setdefault("csrf", "test-token")
            kwargs["headers"] = {**dict(kwargs.get("headers") or {}), "X-CSRF-Token": token}
        return super().post(*args, **kwargs)


app.test_client_class = _Window


@pytest.fixture(autouse=True)
def clear_caches():
    """Every test starts with empty in-memory state."""
    stores = (state.DIRECT_MEDIA, state.DIRECT_AUDIO, state.AUDIO_META, state.AVATARS, state.COVERS,
              state.PROFILE_CACHE, state.POSTS_CACHE, state.STORIES_CACHE, state.HIGHLIGHTS_CACHE,
              state.JOBS, state.POST_FACTS)
    for store in stores:
        store.clear()
    yield


@pytest.fixture
def client():
    with app.test_client() as test_client:
        yield test_client
