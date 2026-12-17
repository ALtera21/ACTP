"""The USD -> Rupiah rate, for showing an estimated loss in Rupiah.

No tkinter here. The rate comes from a free public page (no account or key);
ACTP saves the last rate it got, so it still shows a number when the
internet is down. Nothing here touches MetaTrader or any order.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation

URLS = (
    "https://open.er-api.com/v6/latest/USD",
    "https://api.frankfurter.app/latest?from=USD&to=IDR",
)
MAX_AGE_SECONDS = 3600          # ask again after an hour
TIME_FORMAT = "%Y-%m-%d %H:%M"
LOW, HIGH = Decimal(1000), Decimal(100000)   # a sane Rupiah per USD


def parse(payload: object) -> Decimal:
    """The Rupiah for 1 USD out of a rates page; ValueError if not there."""
    rates = payload.get("rates") if isinstance(payload, dict) else None
    try:
        rate = Decimal(str(rates["IDR"]))
    except (TypeError, KeyError, InvalidOperation) as exc:
        raise ValueError("no IDR rate in the answer") from exc
    if not rate.is_finite() or not LOW <= rate <= HIGH:
        raise ValueError(f"the IDR rate {rate} does not look right")
    return rate


def fetch(opener=urllib.request.urlopen, timeout: float = 8) -> Decimal:
    """Ask the pages one by one; RuntimeError when none of them answers."""
    problems = []
    for url in URLS:
        try:
            with opener(url, timeout=timeout) as reply:
                return parse(json.loads(reply.read().decode("utf-8")))
        except (OSError, ValueError) as exc:    # URLError, timeout, bad JSON
            problems.append(f"{url}: {exc}")
    raise RuntimeError("; ".join(problems))


def is_stale(stamp: str, now: datetime,
             max_age: int = MAX_AGE_SECONDS) -> bool:
    """True when there is no saved time, or it is older than max_age."""
    try:
        then = datetime.strptime(stamp, TIME_FORMAT)
    except (TypeError, ValueError):
        return True
    return (now - then).total_seconds() >= max_age or then > now


def rupiah(amount: Decimal) -> str:
    """Rp 1.234.567 (dots between thousands, no decimals)."""
    return "Rp " + f"{amount.quantize(Decimal(1)):,}".replace(",", ".")
