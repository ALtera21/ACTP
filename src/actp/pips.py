"""Pip counts shown beside the ranges (Manual Input and a pasted message).

No tkinter here, so it can be tested. One pip is config.PIP_SIZE price units
(XAUUSD: 0.10), the same size the re-entry window uses.
"""
from decimal import Decimal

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


def preview_text(message: str, pip_size: Decimal) -> str:
    """'BUY range 12.3 pips   |   SELL range 10.1 pips', or '' if no plan."""
    pips = plan_pips(message, pip_size)
    return "   |   ".join(f"{side} range {value} pips"
                         for side, value in pips.items())
