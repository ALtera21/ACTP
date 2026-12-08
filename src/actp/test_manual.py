from decimal import Decimal

import pytest

from actp.dispatcher import Dispatcher
from actp.execution import ExecutionManager
from actp.fake_broker import FakeBroker
from actp.layers import resolve_weights
from actp.manual import (
    build_plan_text, collect, default_cut_loss, default_notes,
    default_stop_loss, default_take_profit, parse_price, parse_range,
)
from actp.parser import parse_message
from actp.test_dispatcher import Clock
from actp.validator import validate_plan

D = Decimal


def fields(**given):
    base = {f"{s}_{k}": "" for s in ("buy", "sell")
            for k in ("a", "b", "cl", "sl", "tp")}
    base.update(given)
    return base


def test_defaults_for_a_buy_range_4000_to_4001():
    assert default_cut_loss("buy", D(4000), D(4001)) == D("3999.70")
    assert default_stop_loss("buy", D(4000), D(4001), D(2)) == D("3998.00")
    assert default_stop_loss("buy", D(4000), D(4001), D(3)) == D("3997.00")
    assert default_take_profit("buy", D(4000), D(4001)) == D("4002.00")


def test_defaults_for_a_sell_range_are_mirrored():
    assert default_cut_loss("sell", D(4010), D(4012)) == D("4012.60")
    assert default_stop_loss("sell", D(4010), D(4012), D(3)) == D("4018.00")
    assert default_take_profit("sell", D(4010), D(4012)) == D("4008.00")


def test_defaults_match_the_providers_own_take_profit():
    # Provider plan: BUY area 4119.83 - 4117.64, TP 4122.02 (= high + width).
    assert default_take_profit("buy", D("4117.64"), D("4119.83")) == D("4122.02")


def test_typed_values_beat_the_defaults_and_range_order_does_not_matter():
    got = collect("buy", fields(buy_a="4001", buy_b="4000", buy_cl="3999",
                                buy_sl="3990", buy_tp="4005"), D(3))
    (side,) = got
    assert (side.low, side.high) == (D(4000), D(4001))
    assert (side.cut_loss, side.sl, side.tp) == (D(3999), D(3990), D(4005))


def test_both_leaves_out_a_side_with_no_range():
    got = collect("both", fields(buy_a="4000", buy_b="4001"), D(3))
    assert [s.side for s in got] == ["buy"]
    both = collect("both", fields(buy_a="4000", buy_b="4001",
                                  sell_a="4010", sell_b="4011"), D(3))
    assert [s.side for s in both] == ["buy", "sell"]


def test_one_side_button_needs_that_sides_range():
    with pytest.raises(ValueError, match="BUY range"):
        collect("buy", fields(sell_a="4010", sell_b="4011"), D(3))
    with pytest.raises(ValueError, match="at least one"):
        collect("both", fields(), D(3))


def test_the_single_button_ignores_the_other_side():
    got = collect("sell", fields(buy_a="4000", buy_b="4001",
                                 sell_a="4010", sell_b="4011"), D(3))
    assert [s.side for s in got] == ["sell"]


@pytest.mark.parametrize("a,b", [("4000", ""), ("", "4001"), ("4000", "4000"),
                                 ("abc", "4001"), ("4,000", "4001"),
                                 ("4000.123", "4001"), ("-5", "4001"),
                                 ("0", "4001"), ("NaN", "4001")])
def test_bad_ranges_are_refused(a, b):
    with pytest.raises(ValueError):
        parse_range(a, b, "buy")


def test_blank_and_bad_prices():
    assert parse_price("  ", "x") is None
    assert parse_price(" 4000.5 ", "x") == D("4000.5")
    with pytest.raises(ValueError, match="dot"):
        parse_price("4000,5", "x")


def test_built_text_is_read_by_the_normal_parser_and_validator():
    sides = collect("both", fields(buy_a="4000", buy_b="4001",
                                   sell_a="4010", sell_b="4012"), D(3))
    plan = parse_message(build_plan_text(sides, 6))
    validate_plan(plan)
    assert plan["buy"]["layers"] == 6
    assert (plan["buy"]["area_start"], plan["buy"]["area_end"]) == (
        D("4001.00"), D("4000.00"))
    assert plan["buy"]["cut_loss"] == D("3999.70")
    assert plan["buy"]["sl"] == D("3997.00") and plan["buy"]["tp"] == D("4002.00")
    assert plan["sell"]["cut_loss"] == D("4012.60")
    assert plan["sell"]["sl"] == D("4018.00")  # 4012 + 3 x width 2
    assert plan["sell"]["tp"] == D("4008.00")


def test_a_manual_plan_places_orders_with_the_multilayer_lots():
    broker = FakeBroker()
    dispatcher = Dispatcher(ExecutionManager(broker), Clock())
    sides = collect("buy", fields(buy_a="4000", buy_b="4010"), D(3))
    weights = resolve_weights("1,1,2", "6", {})
    dispatcher.dispatch(build_plan_text(sides, len(weights)), weights)
    orders = broker.list_orders()
    assert len(orders) == 3 and all(o.side == "BUY" for o in orders)
    assert sorted(o.volume for o in orders) == [D("0.01"), D("0.01"), D("0.02")]
    assert orders[0].sl == D("3970.00") and orders[0].tp == D("4020.00")


def test_a_cut_loss_too_close_to_the_range_is_caught_by_the_validator():
    sides = collect("buy", fields(buy_a="4000", buy_b="4000.01"), D(3))
    with pytest.raises(ValueError, match="Cut Loss"):
        validate_plan(parse_message(build_plan_text(sides, 2)))


def test_notes_show_what_empty_boxes_will_use():
    notes = default_notes("buy", fields(buy_a="4000", buy_b="4001"), D(2))
    assert notes["cl"].endswith("3999.70")
    assert notes["sl"].endswith("3998.00")
    assert notes["tp"].endswith("4002.00")
    typed = default_notes("buy", fields(buy_a="4000", buy_b="4001",
                                        buy_cl="3999"), D(2))
    assert typed["cl"] == "cut loss = 100% of the range"
    bare = default_notes("sell", fields(), D(3))
    assert "above" in bare["cl"] and ":" not in bare["cl"]


# ---- one price per side: the two distals of the plan ------------------------

def distal_fields(**more):
    return fields(sell_a="3876.45", buy_b="3766.45", **more)


def test_one_price_on_each_side_makes_the_whole_plan():
    buy, sell = collect("both", distal_fields(), D(3))
    # span 110: floor 0, BUY proximal 0.25, TP 0.5, SELL proximal 0.75, ceiling 1
    assert (buy.low, buy.high) == (D("3766.45"), D("3793.95"))
    assert (sell.low, sell.high) == (D("3848.95"), D("3876.45"))
    assert buy.tp == sell.tp == D("3821.45")  # exactly in the middle
    # the usual defaults give the fibonacci levels -0.075 / -0.75 / 1.075 / 1.75
    assert buy.cut_loss == D("3758.20") and buy.sl == D("3683.95")
    assert sell.cut_loss == D("3884.70") and sell.sl == D("3958.95")


def test_either_box_of_a_range_can_hold_the_price():
    one = collect("both", distal_fields(), D(3))
    other = collect("both", fields(sell_b="3876.45", buy_a="3766.45"), D(3))
    assert one == other


def test_typed_cut_loss_sl_tp_still_win_in_the_distal_layout():
    buy, sell = collect(
        "both", distal_fields(buy_cl="3760", sell_tp="3820", buy_sl="3700"),
        D(3))
    assert buy.cut_loss == D("3760") and buy.sl == D("3700")
    assert sell.tp == D("3820") and buy.tp == D("3821.45")


def test_the_distal_layout_is_a_valid_plan_for_the_normal_pipeline():
    sides = collect("both", distal_fields(), D(3))
    plan = parse_message(build_plan_text(sides, 6))
    validate_plan(plan)  # raises if the plan is not acceptable
    assert plan["buy"]["tp"] == plan["sell"]["tp"] == D("3821.45")


def test_distal_prices_the_wrong_way_round_are_refused():
    with pytest.raises(ValueError, match="above the BUY"):
        collect("both", fields(sell_a="3700", buy_b="3766.45"), D(3))
    with pytest.raises(ValueError, match="too close"):
        collect("both", fields(sell_a="3766.46", buy_b="3766.45"), D(3))


def test_one_price_on_one_side_only_is_still_an_error():
    with pytest.raises(ValueError, match="needs both prices"):
        collect("both", fields(sell_a="3876.45"), D(3))
    with pytest.raises(ValueError, match="needs both prices"):
        collect("both", fields(sell_a="3876.45", buy_a="3766.45",
                               buy_b="3770"), D(3))


def test_the_single_buttons_also_work_out_the_range_from_one_price_each():
    both = collect("both", distal_fields(), D(3))
    (buy,) = collect("buy", distal_fields(), D(3))
    (sell,) = collect("sell", distal_fields(), D(3))
    assert buy == both[0] and sell == both[1]
    assert buy.tp == sell.tp == D("3821.45")


def test_a_single_button_with_one_price_on_its_own_side_only_is_an_error():
    with pytest.raises(ValueError, match="needs both prices"):
        collect("sell", fields(sell_a="3876.45"), D(3))
    with pytest.raises(ValueError, match="needs both prices"):
        collect("buy", fields(buy_a="3766.45"), D(3))


def test_notes_show_the_worked_out_range_and_tp():
    notes = default_notes("buy", distal_fields(), D(3))
    assert "3766.45 - 3793.95" in notes["range"]
    assert "3821.45" in notes["tp"] and "3758.20" in notes["cl"]
    assert "3848.95 - 3876.45" in default_notes(
        "sell", distal_fields(), D(3))["range"]
    assert default_notes("buy", fields(), D(3))["range"] == ""


# ---- v2.4.0: cut loss percent ------------------------------------------------
from actp.manual import (  # noqa: E402
    cut_loss_fractions, cut_loss_percent, percent_text,
)


def test_cut_loss_percent_of_the_range():
    assert cut_loss_percent("buy", D(4000), D(4010), D(3995)) == D(50)
    assert cut_loss_percent("sell", D(4000), D(4010), D(4013)) == D(30)
    assert percent_text(D(30)) == "30%"
    assert percent_text(D("45.55")) == "45.6%"
    assert percent_text(D("12.5")) == "12.5%"


def test_the_settings_default_percent_is_used_when_nothing_is_typed():
    f = fields(buy_a="4000", buy_b="4010", sell_a="4020", sell_b="4030")
    got = collect("both", f, D(3), D("0.5"))
    assert got[0].cut_loss == D("3995.00") and got[1].cut_loss == D("4035.00")
    note = default_notes("buy", f, D(3), None, D("0.5"))["cl"]
    assert note == "empty = 50% of the range below it: 3995.00"


def test_a_typed_cut_loss_sets_the_percent_of_the_other_empty_side():
    # BUY range 4000-4010, cut loss 3995.5 = 45% of the range; SELL empty
    f = fields(buy_a="4000", buy_b="4010", buy_cl="3995.5",
               sell_a="4020", sell_b="4040")
    assert cut_loss_fractions(f, D("0.3"))["sell"] == (D("0.45"), "other")
    buy, sell = collect("both", f, D(3), D("0.3"))
    assert buy.cut_loss == D("3995.50")
    assert sell.cut_loss == D("4049.00")  # 4040 + 45% x 20
    assert default_notes("buy", f, D(3))["cl"] == "cut loss = 45% of the range"
    assert default_notes("sell", f, D(3))["cl"] == (
        "empty = 45% (same as BUY) of the range above it: 4049.00")


def test_with_both_typed_each_side_keeps_its_own_percent():
    f = fields(buy_a="4000", buy_b="4010", buy_cl="3995.5",
               sell_a="4020", sell_b="4040", sell_cl="4046")
    assert cut_loss_fractions(f)["buy"][1] == "typed"
    assert cut_loss_fractions(f)["sell"] == (D("0.3"), "typed")
    buy, sell = collect("both", f, D(3), D("0.9"))
    assert (buy.cut_loss, sell.cut_loss) == (D("3995.50"), D("4046.00"))
    assert default_notes("sell", f, D(3))["cl"] == "cut loss = 30% of the range"


def test_a_cut_loss_inside_the_range_is_not_copied_to_the_other_side():
    f = fields(buy_a="4000", buy_b="4010", buy_cl="4002",
               sell_a="4020", sell_b="4040")
    assert cut_loss_fractions(f, D("0.3"))["sell"] == (D("0.3"), "default")


def test_the_one_price_layout_also_shares_a_typed_percent():
    f = distal_fields()
    f["buy_cl"] = "3760"  # BUY range 3766.45 - 3793.95 -> 6.45 / 27.5 = 23.45%
    sell = collect("both", f, D(3))[1]
    assert sell.cut_loss == default_cut_loss(
        "sell", sell.low, sell.high,
        cut_loss_percent("buy", D("3766.45"), D("3793.95"), D(3760)) / 100)
