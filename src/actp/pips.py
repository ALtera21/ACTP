"""Pip counts shown beside the ranges (Manual Input and a pasted message).

No tkinter here, so it can be tested. One pip is config.PIP_SIZE price units
(XAUUSD: 0.10), the same size the re-entry window uses.
"""
from decimal import Decimal

from actp.manual import cut_loss_percent, percent_text
from actp.parser import parse_plan

TENTH = Decimal("0.1")


def pip_count(first: Decimal, second: Decimal, pip_size: Decimal) -> Decimal:
    """Width between two prices, in pips, to one decimal."""
    return (abs(first - second) / pip_size).quantize(TENTH)


def pip_text(first: Decimal, second: Decimal, pip_size: Decimal) -> str:
    return f"{pip_count(first, second, pip_size)} pips"


def plan_pips(message: str, pip_size: Decimal) -> dict[str, Decimal]:
    """{"BUY": pips, "SELL": pips} of the sides a pasted message has.
    Empty when the text is not (yet) a plan ACTP can read."""
    try:
        plan = parse_plan(message)
    except (ValueError, KeyError, ArithmeticError):
        return {}
    out: dict[str, Decimal] = {}
    for side in ("BUY", "SELL"):
        section = plan.get(side.lower())
        if section:
            out[side] = pip_count(
                section["area_start"], section["area_end"], pip_size)
    return out


def plan_cut_percents(message: str) -> dict[str, Decimal]:
    """{"BUY": percent, "SELL": percent}: how far beyond its range each
    side's Cut Loss sits, in percent of the range width. Only the sides
    that have a Cut Loss line."""
    try:
        plan = parse_plan(message)
    except (ValueError, KeyError, ArithmeticError):
        return {}
    out: dict[str, Decimal] = {}
    for side in ("BUY", "SELL"):
        section = plan.get(side.lower())
        if not section or section.get("cut_loss") is None:
            continue
        low = min(section["area_start"], section["area_end"])
        high = max(section["area_start"], section["area_end"])
        try:
            out[side] = cut_loss_percent(
                side.lower(), low, high, section["cut_loss"])
        except ValueError:
            continue
    return out


def preview_text(message: str, pip_size: Decimal) -> str:
    """'BUY range 12.3 pips, cut loss 30%   |   SELL range 10.1 pips, cut
    loss 30%', or '' if no plan."""
    pips = plan_pips(message, pip_size)
    cuts = plan_cut_percents(message)
    parts = []
    for side, value in pips.items():
        text = f"{side} range {value} pips"
        if side in cuts:
            text += f", cut loss {percent_text(cuts[side])}"
        parts.append(text)
    return "   |   ".join(parts)
