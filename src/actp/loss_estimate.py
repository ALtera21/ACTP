"""What a side loses when its Cut Loss or its Stop Loss is hit.

No tkinter here, so it can be tested. The layers are placed the way ACTP
places them (evenly across the range, both ends included; layer 1 is the first
price the market reaches: BUY the highest, SELL the lowest). A Cut Loss or a
Stop Loss beyond the far end of the range is only reached after EVERY layer
has filled, so the loss is the sum over all layers of
    lot x (distance from that layer's entry to the level) x FACTOR.

FACTOR is the money one lot gains or loses for each 1.00 of price, in the
account's own unit: 100 for XAUUSD (a standard account counts in USD, a cent
account in cents, USC). A cent account is recognised by its symbol, which ends
in "c" (XAUUSDc). Spread and commission are not included.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from actp import i18n
from actp.fx_rate import rupiah

from actp.layers import lots_for_weights
from actp.price_calculator import calculate_entry_prices

FACTOR = Decimal(100)
CENT = Decimal("0.01")
CENTS_PER_DOLLAR = Decimal(100)


def is_cent_account(symbol: str) -> bool:
    """XAUUSDc, XAUUSD.c, XAUUSD_c: a cent account. XAUUSD: a standard one."""
    return symbol.strip().lower().endswith("c")


@dataclass(frozen=True)
class SideLoss:
    side: str
    cut: Decimal       # loss when the Cut Loss is hit (a positive amount)
    sl: Decimal        # loss when the Stop Loss is hit
    layers: int        # layers counted (1 when the Cut Loss is at 0%)


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def estimate(side: str, low: Decimal, high: Decimal, cut: Decimal,
             sl: Decimal, weights: list[Decimal], base_lot: Decimal,
             factor: Decimal = FACTOR) -> SideLoss:
    """side 'buy' or 'sell'; low/high the range, cut and sl the two prices.
    ValueError when the lots are not valid (see lots_for_weights)."""
    side = side.lower()
    if side not in ("buy", "sell"):
        raise ValueError("Pick BUY or SELL.")
    low, high = sorted((low, high))
    if low == high:
        raise ValueError("The range must have two different prices.")
    prices = calculate_entry_prices(low, high, len(weights))   # low to high
    if side == "buy":
        prices = prices[::-1]                                   # layer 1 first
    lots = lots_for_weights(weights, base_lot)
    if cut == (low if side == "buy" else high):  # Cut Loss 0%: only layer 1
        prices, lots = prices[:1], lots[:1]
    total_cut = total_sl = Decimal(0)
    for price, lot in zip(prices, lots):
        d_cut = (price - cut) if side == "buy" else (cut - price)
        d_sl = (price - sl) if side == "buy" else (sl - price)
        total_cut += lot * d_cut * factor
        total_sl += lot * d_sl * factor
    return SideLoss(side.upper(), _q(total_cut), _q(total_sl), len(prices))


# ---- words ---------------------------------------------------------------------

@dataclass(frozen=True)
class Currency:
    """USD (default) or IDR. IDR needs a rate (Rupiah per 1 USD); without
    one the amounts stay in USD."""
    code: str = "USD"
    rate: Decimal | None = None
    stamp: str = ""            # when the rate was read, "2026-12-16 20:10"

    @property
    def idr(self) -> bool:
        return self.code == "IDR" and self.rate is not None and self.rate > 0


def _t(key: str, **values: object) -> str:
    return i18n.template(key).format(**values)


def _dollars(amount: Decimal, cent: bool) -> Decimal:
    return amount / CENTS_PER_DOLLAR if cent else amount


def fiat(amount: Decimal, cent: bool, cur: Currency) -> str:
    """The amount in dollars or Rupiah, no sign: '$1.24' / 'Rp 20.152'."""
    dollars = _dollars(amount, cent)
    if cur.idr:
        return rupiah(dollars * cur.rate)
    return f"${_q(dollars):,.2f}"


def money(amount: Decimal, cent: bool, cur: Currency = Currency()) -> str:
    """A loss as text. Cent account: '-124.23 USC (-$1.24)'. Standard
    account: '-$124.23'. In Rupiah: '-124.23 USC (-Rp 20.152)'."""
    if cent:
        return f"-{_q(amount):,.2f} USC (-{fiat(amount, True, cur)})"
    return f"-{fiat(amount, False, cur)}"


def range_text(loss: SideLoss, cent: bool, cur: Currency = Currency()) -> str:
    """'between 124.23 - 212.23 USC ($1.24 - $2.12)' on a cent account,
    'between $124.23 - $212.23' on a standard one."""
    low, high = sorted((loss.cut, loss.sl))
    word = _t("between")
    if cent:
        return (f"{word} {_q(low):,.2f} - {_q(high):,.2f} USC "
                f"({fiat(low, True, cur)} - {fiat(high, True, cur)})")
    return f"{word} {fiat(low, False, cur)} - {fiat(high, False, cur)}"


def label_text(loss: SideLoss, cent: bool, cur: Currency = Currency()) -> str:
    """'BUY estimated loss between ...' (the word estimated loss translated)."""
    return f"{loss.side} {_t('estimated loss')} {range_text(loss, cent, cur)}"


def info_text(loss: SideLoss, cent: bool, cur: Currency = Currency()) -> str:
    """The hover text of the (i) icon (without the rate line)."""
    if loss.layers == 1:
        first = _t("Estimated loss on the {side} side, if only layer 1 is "
                   "entered (the Cut Loss is at 0%).", side=loss.side)
    else:
        first = _t("Estimated loss on the {side} side, if all {n} layers "
                   "are filled.", side=loss.side, n=loss.layers)
    return "\n".join((
        first, "",
        _t("If the Cut Loss is hit, the loss is at least {amount}.",
           amount=money(loss.cut, cent, cur)),
        _t("It can be larger when the candle closes beyond the Cut Loss "
           "price."), "",
        _t("If the Stop Loss is hit, the loss is {amount}.",
           amount=money(loss.sl, cent, cur)), "",
        _t("Based on the lot, MultiLayer and Layer amount currently set. "
           "Spread and commission are not included."),
    ))


# the rate line of the (i): [(text, colour)], shown red then blue
RATE_RED = "#c00000"
RATE_BLUE = "#0033cc"


def rate_segments(cur: Currency) -> list[tuple[str, str]]:
    """The line under the (i) text when the loss is shown in Rupiah. [] when
    USD is chosen. With Rupiah chosen but no rate yet, it says so (in red)."""
    if cur.code != "IDR":
        return []
    if not cur.idr:
        return [(_t("Rupiah rate not available yet: amounts are shown in "
                    "USD."), RATE_RED)]
    out = [(_t("Rate: 1 USD = ") , RATE_RED), (rupiah(cur.rate), RATE_BLUE)]
    if cur.stamp:
        out.append((_t("  (read {time})", time=cur.stamp), RATE_BLUE))
    return out
