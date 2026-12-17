import json
from datetime import datetime
from decimal import Decimal

import pytest

from actp import fx_rate, settings


class Reply:
    def __init__(self, payload):
        self.data = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


def test_parse_reads_idr_and_refuses_nonsense():
    assert fx_rate.parse({"rates": {"IDR": 16250.5}}) == Decimal("16250.5")
    for bad in ({}, {"rates": {}}, {"rates": {"IDR": "abc"}},
                {"rates": {"IDR": 3}}, {"rates": {"IDR": 10**9}}, [], None):
        with pytest.raises(ValueError):
            fx_rate.parse(bad)


def test_fetch_tries_the_next_page_when_one_fails():
    calls = []

    def opener(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("down")
        return Reply({"rates": {"IDR": 16000}})

    assert fx_rate.fetch(opener) == Decimal(16000) and len(calls) == 2


def test_fetch_fails_loudly_when_no_page_answers():
    def opener(url, timeout):
        raise OSError("no internet")
    with pytest.raises(RuntimeError):
        fx_rate.fetch(opener)


def test_stale_after_an_hour_or_without_a_time():
    now = datetime(2026, 12, 17, 10, 0)
    assert fx_rate.is_stale("", now) and fx_rate.is_stale("junk", now)
    assert not fx_rate.is_stale("2026-12-17 09:30", now)
    assert fx_rate.is_stale("2026-12-17 08:30", now)
    assert fx_rate.is_stale("2026-12-17 11:00", now)       # from the future


def test_rupiah_format():
    assert fx_rate.rupiah(Decimal("1234567.4")) == "Rp 1.234.567"
    assert fx_rate.rupiah(Decimal(0)) == "Rp 0"


def test_the_currency_settings_are_checked():
    ok = settings.validate({"loss_currency": "IDR", "usd_idr_rate": "16000.5",
                            "usd_idr_stamp": "2026-12-17 09:00"})
    assert ok["loss_currency"] == "IDR" and ok["usd_idr_rate"] == "16000.5"
    assert settings.validate({})["loss_currency"] == "USD"
    assert settings.validate({"usd_idr_rate": "oops"})["usd_idr_rate"] == ""
    with pytest.raises(ValueError):
        settings.validate({"loss_currency": "EUR"})
