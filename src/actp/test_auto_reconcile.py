"""Which halts Auto reconcile may clear, and the half-placed plan report."""
import pytest

from actp.broker import BrokerRejected, BrokerUnavailable
from actp.execution import ExecutionHalted
from actp.parser import parse_plan
from actp.test_execution import SAMPLE_PLAN, make_manager


def test_a_lost_answer_is_the_kind_auto_reconcile_may_clear():
    manager, broker = make_manager()
    broker.inject_fault("list_orders", on_call=1, error=BrokerUnavailable)
    with pytest.raises(ExecutionHalted):
        manager.close_side("BUY")
    assert manager.halted and manager.halt_auto
    manager.reconcile()
    assert not manager.halted and not manager.halt_auto


def test_a_refusal_is_left_for_the_user():
    manager, broker = make_manager()
    broker.inject_fault("place_pending", on_call=2, error=BrokerRejected)
    with pytest.raises(ExecutionHalted):
        manager.apply_plan("message-001", parse_plan(SAMPLE_PLAN))
    assert manager.halted and not manager.halt_auto


def test_a_plan_cut_short_is_reported_after_reconcile_and_resumes():
    manager, broker = make_manager()
    broker.inject_fault("place_pending", on_call=4, error=BrokerUnavailable)
    with pytest.raises(ExecutionHalted):
        manager.apply_plan("message-001", parse_plan(SAMPLE_PLAN))
    assert manager.halt_auto
    result = manager.reconcile()
    cut = manager.interrupted_plan(result.active_orders)
    assert cut is not None
    assert cut["placed"] == 3 and cut["expected"] > 3

    manager.apply_plan("message-001", parse_plan(SAMPLE_PLAN))  # the rest
    assert manager.interrupted_plan(manager.reconcile().active_orders) is None


def test_a_finished_plan_is_not_reported():
    manager, _broker = make_manager()
    manager.apply_plan("message-001", parse_plan(SAMPLE_PLAN))
    assert manager.interrupted_plan(manager.reconcile().active_orders) is None
