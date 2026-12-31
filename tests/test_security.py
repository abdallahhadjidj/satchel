import pytest
from flask.testing import FlaskClient

from satchel import security
from satchel.app import app, create_app


def test_every_page_and_request_needs_the_windows_cookie():
    outsider = FlaskClient(app, app.response_class)
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        path = rule.rule.replace("<int:idx>", "0").replace("<any(tiktok, instagram):platform>", "tiktok")
        path = path.replace("<platform>", "tiktok").replace("<user>", "u").replace("<kind>", "posts")
        path = path.replace("<pid>", "1").replace("<jid>", "j").replace("<section>", "thumbs").replace("<name>", "avatar.jpg")
        call = outsider.post if "POST" in rule.methods else outsider.get
        assert call(path).status_code == 401, rule.rule


@pytest.mark.parametrize("cookie", ["", "satchel=e30.aaaa.bbbb", security.session_cookie(create_app()).split(";")[0]])
def test_made_up_and_older_cookies_are_refused(cookie):
    """The last one is genuine, but from another launch."""
    outsider = FlaskClient(app, app.response_class, use_cookies=False)
    assert outsider.get("/tiktok", headers={"Cookie": cookie}).status_code == 401
    ours = security.session_cookie(app).split(";")[0]
    assert outsider.get("/tiktok", headers={"Cookie": ours}).status_code == 200


def test_requests_that_change_something_need_the_pages_token(client):
    response = client.post("/profile/tiktok", data={"url": ""}, csrf=False)
    assert (response.status_code, response.get_json()["reason"]) == (403, "bad_token")
    assert client.post("/profile/tiktok", data={"url": ""}).status_code == 400
