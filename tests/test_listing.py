import time
from unittest.mock import patch

from satchel import listing, tiktok


def test_rate_limited_listing_returns_what_is_loaded_and_offers_more():
    def slow(user, kind, lister):
        for i in range(3):
            lister.emit({"id": str(i)})
        while not lister.cancelled:
            time.sleep(0.01)

    with patch.object(tiktok, "tiktok_open", slow):
        lister = listing.get_lister("tiktok", "slowpoke", "posts", fresh=True)
        real_take = lister.take
        started = time.monotonic()
        with patch.object(lister, "take", lambda upto, patience, enough: real_take(upto, patience=0.05)):
            page, more, _ = listing.list_page("tiktok", "slowpoke", "posts", 0, 18)
        lister.cancel()
    assert [m["id"] for m in page] == ["0", "1", "2"]
    assert more is True
    assert time.monotonic() - started < 3


def test_finished_listing_has_no_more():
    def quick(user, kind, lister):
        lister.emit({"id": "1"})

    with patch.object(tiktok, "tiktok_open", quick):
        page, more, _ = listing.list_page("tiktok", "quick", "posts", 0, 18, fresh=True)
    assert len(page) == 1
    assert more is False


def test_first_platform_page_is_shown_while_the_next_one_loads():
    def two_pages(user, kind, lister):
        for i in range(12):
            lister.emit({"id": str(i)})
        lister.settle()
        while not lister.cancelled:         # the second page takes forever
            time.sleep(0.01)

    with patch.object(tiktok, "tiktok_open", two_pages):
        started = time.monotonic()
        page, more, lister = listing.list_page("tiktok", "twopages", "posts", 0, 18, fresh=True)
        lister.cancel()
    assert len(page) == 12
    assert more is True
    assert time.monotonic() - started < 1


def test_listing_reuses_the_profile_page_that_was_just_read():
    from types import SimpleNamespace

    from satchel.state import TIKTOK_PAGES

    session = SimpleNamespace(cookies=object())
    detail, context = {"userInfo": {}}, {"wid": "1"}
    ex = SimpleNamespace(root="https://www.tiktok.com", session=None, cookies=None, rehydration_data_cache={},
                         rehydration_data_app_context_cache={})
    with patch.dict(TIKTOK_PAGES, {"creator": (time.monotonic(), session, detail, context)}, clear=True):
        tiktok.reuse_profile_page(ex, "Creator")
    assert ex.session is session
    assert ex.cookies is session.cookies
    assert ex.rehydration_data_cache == {"https://www.tiktok.com/@Creator": detail}


def test_a_list_that_was_left_alone_is_read_again_and_not_taken_for_complete(monkeypatch):
    """After a while nobody asked for more, the thread gives up; that isn't the end of the list."""
    class Reader:
        def listing(self, _user, _kind, lister):
            for number in range(40):
                if number % 10 == 0:
                    lister.settle()
                    lister.wait_turn()
                lister.emit({"id": str(number)})
    monkeypatch.setattr(listing.platforms, "of", lambda _platform: Reader())
    page, more, first = listing.list_page("tiktok", "left_alone", "posts", 0, 9)
    with first.cond:
        first.last = 0
        first.cond.notify_all()
    first_ended = time.monotonic() + 5
    while not first.done and time.monotonic() < first_ended:
        time.sleep(0.01)
    assert len(page) == 9 and more and first.aborted and first.problem
    page, more, second = listing.list_page("tiktok", "left_alone", "posts", 9, 9)
    assert second is not first and [meta["id"] for meta in page][:1] == ["9"] and more
    second.cancel()
