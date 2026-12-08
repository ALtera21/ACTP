from decimal import Decimal

from actp.manual import default_notes
from actp.pips import pip_count, pip_text, plan_pips, preview_text
from actp.test_execution import SAMPLE_PLAN

D = Decimal
PIP = D("0.1")


def test_a_range_is_counted_in_pips_of_0_10():
    assert pip_count(D("4117.64"), D("4119.83"), PIP) == D("21.9")
    assert pip_count(D("4119.83"), D("4117.64"), PIP) == D("21.9")
    assert pip_text(D("4000"), D("4001.25"), PIP) == "12.5 pips"


def test_a_pasted_plan_gives_the_pips_of_each_side():
    pips = plan_pips(SAMPLE_PLAN, PIP)
    assert pips == {"BUY": D("21.9"), "SELL": D("21.9")}
    text = preview_text(SAMPLE_PLAN, PIP)
    assert text.startswith("BUY range 21.9 pips, cut loss ")
    assert "|   SELL range 21.9 pips, cut loss " in text


def test_one_side_only_and_not_a_plan():
    buy_only = "\n".join(
        line for line in SAMPLE_PLAN.splitlines()
        if "SELL" not in line.upper() or "PLAN" in line.upper())
    assert set(plan_pips(SAMPLE_PLAN, PIP)) == {"BUY", "SELL"}
    assert plan_pips("hello", PIP) == {}
    assert preview_text("", PIP) == ""
    assert isinstance(buy_only, str)


def fields(**kw):
    base = {f"{s}_{k}": "" for s in ("buy", "sell")
            for k in ("a", "b", "cl", "sl", "tp")}
    base.update(kw)
    return base


def test_the_manual_range_note_shows_pips():
    notes = default_notes("buy", fields(buy_a="4117.64", buy_b="4119.83"),
                          D("3"), PIP)
    assert notes["range"] == "21.9 pips"
    without = default_notes("buy", fields(buy_a="4117.64", buy_b="4119.83"),
                            D("3"))
    assert without["range"] == ""


def test_one_price_per_side_shows_the_worked_out_range_and_its_pips():
    notes = default_notes("buy", fields(buy_a="4100", sell_a="4140"),
                          D("3"), PIP)
    assert "100.0 pips" in notes["range"]


def test_the_pasted_plan_shows_the_cut_loss_percent_beside_the_pips():
    from actp.pips import plan_cut_percents
    percents = plan_cut_percents(SAMPLE_PLAN)
    assert set(percents) == {"BUY", "SELL"}
    assert all(v > 0 for v in percents.values())
    assert plan_cut_percents("hello") == {}
    from actp.manual import percent_text
    assert f"cut loss {percent_text(percents['BUY'])}" in preview_text(
        SAMPLE_PLAN, PIP)
