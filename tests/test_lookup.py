import threading
import time
from types import SimpleNamespace

import pytest

from satchel import lookup, reader
from satchel.gdl import NotFound, ScrapeError
from satchel.lookup import cached


def test_identical_lookups_share_one_computation():
    store, calls, gate = {}, [], threading.Event()

    def compute():
        calls.append(1)
        gate.wait(2)
        return "value"

    results = []
    threads = [threading.Thread(target=lambda: results.append(cached(store, "k", compute))) for _ in range(5)]
    for t in threads:
        t.start()
    time.sleep(0.05)
    gate.set()
    for t in threads:
        t.join(2)
    assert results == ["value"] * 5
    assert len(calls) == 1


def test_slow_lookup_times_out_then_serves_the_finished_result():
    store, gate = {}, threading.Event()

    def compute():
        gate.wait(2)
        return "late"

    with pytest.raises(ScrapeError) as err:
        cached(store, "k", compute, deadline=0.05)
    assert err.value.status == 504
    gate.set()
    assert cached(store, "k", compute, deadline=2) == "late"


def test_errors_reach_the_caller_and_are_not_cached():
    store = {}
    with pytest.raises(ValueError):
        cached(store, "k", lambda: int("x"))
    assert store == {}
    assert cached(store, "k", lambda: 7) == 7


@pytest.mark.parametrize(("problem", "reason", "stop"), [
    (NotFound(), "not_found", "gone"),
    (KeyError("user"), "access_error", "other"),                                    # its page changed; the account may well exist
    (ValueError("'500 Error' for 'https://www.tiktok.com/@login/video/7429401'"), "access_error", "other"),
    (ValueError("'429 Too Many Requests' for 'https://www.tiktok.com/@nora'"), "rate_limited", "rate"),
])
def test_what_an_error_is_taken_for(monkeypatch, problem, reason, stop):
    def refuse(_user):
        raise problem
    monkeypatch.setattr(lookup.platforms, "of", lambda _platform: SimpleNamespace(profile=refuse))
    monkeypatch.setattr("satchel.gdl.time.sleep", lambda _seconds: None)
    with pytest.raises(ScrapeError) as shown:
        lookup.compute_profile("tiktok", "nora")
    assert shown.value.reason == reason and reader.explain("tiktok", problem).reason == stop
