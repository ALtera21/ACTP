from decimal import Decimal

import pytest

from actp import loss_estimate as le
from actp.pips import plan_losses, preview_text

D = Decimal
PIP = D("0.1")

PLAN = """📋 PLAN XAUUSDr

🟢 BUY LIMIT (5 layer, 0.01 lot)
Area: 104.00 - 100.00
Cut Loss: 98.00 (close candle di bawah level)
SL: 92.00 | TP: 110.00

🔴 SELL LIMIT (5 layer, 0.01 lot)
Area: 120.00 - 124.00
Cut Loss: 126.00 (close candle di atas level)
SL: 132.00 | TP: 110.00
"""


def test_a_cent_account_is_known_by_its_symbol():
    assert le.is_cent_account("XAUUSDc") and le.is_cent_account("XAUUSD.c")
    assert not le.is_cent_account("XAUUSD") and not le.is_cent_account("XAUUSDr")


def test_buy_loss_adds_up_every_layer():
    # entries 104, 103, 102, 101, 100 at 0.01 lot; cut 98, SL 92
    loss = le.estimate("buy", D(100), D(104), D(98), D(92), [D(1)] * 5, D("0.01"))
    assert loss.cut == D("20.00")      # (6+5+4+3+2) x 0.01 x 100
    assert loss.sl == D("50.00")       # (12+11+10+9+8) x 0.01 x 100
    assert loss.layers == 5


def test_sell_loss_mirrors_buy():
    loss = le.estimate("sell", D(120), D(124), D(126), D(132), [D(1)] * 5,
                       D("0.01"))
    assert (loss.cut, loss.sl) == (D("20.00"), D("50.00"))


def test_the_multilayer_weights_change_the_lots():
    w = [D(1), D(1), D(1), D(2), D(2), D(3)]
    loss = le.estimate("buy", D(100), D(105), D(98), D(90), w, D("0.01"))
    entries = [105, 104, 103, 102, 101, 100]
    expected = sum(D(wt) * D("0.01") * (e - 98) * 100
                   for wt, e in zip([1, 1, 1, 2, 2, 3], entries))
    assert loss.cut == D(expected).quantize(D("0.01"))


def test_a_cut_loss_at_zero_percent_counts_only_layer_one():
    loss = le.estimate("buy", D(100), D(104), D(100), D(92), [D(1)] * 5,
                       D("0.01"))
    assert loss.layers == 1
    assert loss.cut == D("4.00")       # layer 1 at 104, cut at 100: 4 x 0.01 x 100


def test_a_bad_lot_is_refused():
    with pytest.raises(ValueError):
        le.estimate("buy", D(100), D(104), D(98), D(92), [D("1.5")] * 5, D("0.01"))


def test_texts_for_a_cent_and_a_standard_account():
    loss = le.estimate("buy", D(100), D(104), D(98), D(92), [D(1)] * 5, D("0.01"))
    assert le.money(loss.cut, True) == "-20.00 USC (-$0.20)"
    assert le.money(loss.cut, False) == "-$20.00"
    assert le.range_text(loss, True) == "between 20.00 - 50.00 USC ($0.20 - $0.50)"
    assert le.range_text(loss, False) == "between $20.00 - $50.00"
    text = le.info_text(loss, True)
    assert "at least -20.00 USC" in text and "-50.00 USC" in text
    assert "all 5 layers" in text
    assert "USC" not in le.info_text(loss, False)


def test_the_pip_row_no_longer_carries_the_loss():
    def loss_for(side, low, high, cut, sl):
        return le.estimate(side, low, high, cut, sl, [D(1)] * 5, D("0.01"))
    losses = plan_losses(PLAN, loss_for)
    assert set(losses) == {"BUY", "SELL"}
    text = preview_text(PLAN, PIP)
    assert "BUY range 40.0 pips" in text
    assert "loss at" not in text and "USC" not in text


def test_rupiah_amounts_and_the_rate_line():
    loss = le.estimate("buy", D(100), D(104), D(98), D(92), [D(1)] * 5, D("0.01"))
    idr = le.Currency("IDR", D("16000"), "2026-12-17 09:00")
    assert le.range_text(loss, True, idr) == \
        "between 20.00 - 50.00 USC (Rp 3.200 - Rp 8.000)"
    assert le.range_text(loss, False, idr) == "between Rp 320.000 - Rp 800.000"
    assert le.label_text(loss, True, idr).startswith("BUY estimated loss between")
    assert "at least -20.00 USC (-Rp 3.200)" in le.info_text(loss, True, idr)
    segments = le.rate_segments(idr)
    assert [t for t, _ in segments][:2] == ["Rate: 1 USD = ", "Rp 16.000"]
    assert segments[0][1] == le.RATE_RED and segments[1][1] == le.RATE_BLUE
    assert le.rate_segments(le.Currency()) == []                 # USD: none
    missing = le.rate_segments(le.Currency("IDR", None))
    assert "not available" in missing[0][0]
    assert le.range_text(loss, True, le.Currency("IDR", None)) == \
        le.range_text(loss, True)                  # no rate: stays in USD


def test_the_loss_texts_are_translated_to_indonesian():
    from actp import i18n
    loss = le.estimate("buy", D(100), D(104), D(98), D(92), [D(1)] * 5, D("0.01"))
    i18n.set_language("id")
    try:
        assert le.label_text(loss, True).startswith("BUY estimasi rugi antara")
        info = le.info_text(loss, False)
        assert "Jika Cut Loss kena, rugi minimal -$20.00." in info
        assert "Jika Stop Loss kena" in info and "Spread dan komisi" in info
        assert le.rate_segments(le.Currency("IDR", D("16000")))[0][0] == \
            "Kurs: 1 USD = "
        assert "pip" in preview_text(PLAN, PIP)
        assert "range 40.0 pip," in preview_text(PLAN, PIP)
    finally:
        i18n.set_language("en")


def test_a_box_that_cannot_give_a_loss_just_leaves_it_out():
    assert plan_losses(PLAN, lambda *a: None) == {}
    assert plan_losses("hello", lambda *a: None) == {}
