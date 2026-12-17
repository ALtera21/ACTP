"""Pip counts shown beside the ranges (Manual Input and a pasted message).

No tkinter here, so it can be tested. One pip is config.PIP_SIZE price units
(XAUUSD: 0.10), the same size the re-entry window uses.
"""
from decimal import Decimal
from typing import Callable

from actp import i18n
from actp.loss_estimate import SideLoss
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


def plan_losses(message: str,
                loss_for: Callable[[str, Decimal, Decimal, Decimal, Decimal],
                                   SideLoss | None]) -> dict[str, SideLoss]:
    """{"BUY": SideLoss, "SELL": SideLoss} of the sides a pasted message has.
    `loss_for(side, low, high, cut_loss, stop_loss)` knows the lot and the
    layers; it may return None (nothing to show)."""
    try:
        plan = parse_plan(message)
    except (ValueError, KeyError, ArithmeticError):
        return {}
    out: dict[str, SideLoss] = {}
    for side in ("BUY", "SELL"):
        section = plan.get(side.lower())
        if not section or section.get("cut_loss") is None:
            continue
        low = min(section["area_start"], section["area_end"])
        high = max(section["area_start"], section["area_end"])
        loss = loss_for(side.lower(), low, high, section["cut_loss"],
                        section["sl"])
        if loss is not None:
            out[side] = loss
    return out


def preview_text(message: str, pip_size: Decimal) -> str:
    """'BUY range 12.3 pips, cut loss 30%   |   SELL range ...', or '' if no
    plan. (The estimated loss has its own line, see loss_estimate.)"""
    pips = plan_pips(message, pip_size)
    cuts = plan_cut_percents(message)
    parts = []
    for side, value in pips.items():
        text = i18n.template("{side} range {pips} pips").format(
            side=side, pips=value)
        if side in cuts:
            text += i18n.template(", cut loss {percent}").format(
                percent=percent_text(cuts[side]))
        parts.append(text)
    return "   |   ".join(parts)
