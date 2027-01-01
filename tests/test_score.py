from types import SimpleNamespace

import pytest

from kite_paper_exchange import Signal
from kite_paper_exchange.account import Account, Instrument
from kite_paper_exchange.market import Market
from kite_paper_exchange.score import COST, score, table
from kite_paper_exchange.technique import load, picks, trade


def technique(pick, signal):
    return SimpleNamespace(
        BY="someone",
        PICK_AT="09:20",
        TRADE_AT=("09:25",),
        EXIT_AT="15:15",
        HISTORY=1,
        pick=pick,
        signal=signal,
    )


def buy(desk, symbol):
    return Signal("BUY", stop=1)


@pytest.fixture(scope="module")
def rigged(invented):
    """The invented market, except that one stock climbs every single day after 09:25."""
    climb = {
        day: [
            c if c.time < "09:25" else c._replace(open=p, low=p, high=p * 1.01, close=p * 1.01)
            for c, p in ((c, candles[1].close * (1 + i / 1000)) for i, c in enumerate(candles))
        ]
        for day, candles in invented.bars["CHAI"].items()
    }
    return Market(invented.bars | {"CHAI": climb}, invented.fno)


def test_knowing_the_right_stock_beats_luck(rigged):
    result = score(rigged, technique(lambda desk: ["CHAI"], buy), "knows")
    assert result.lucky < 10
    assert result.verdict == "beats luck so far"
    assert result.average > result.everyone


def test_picking_everything_is_exactly_luck(invented):
    result = score(invented, technique(lambda desk: desk.symbols(), buy), "everything")
    assert result.average == pytest.approx(result.everyone)


def test_a_technique_that_never_trades(invented):
    result = score(invented, technique(lambda desk: [], buy), "asleep")
    assert (result.trades, result.verdict) == (0, "never traded")
    assert "| - |" in table([result])


def test_costs_are_taken_from_every_trade(one_stock):
    one_stock.fno = {"2026-12-30": one_stock.fno["2026-12-30"]}
    result = score(one_stock, technique(lambda desk: ["ACME"], buy), "costs")
    assert result.trades == 1
    assert result.average == pytest.approx((98 / 110 - 1) * 100 - COST)


def test_a_stop_on_the_wrong_side_is_an_error(invented):
    broken = technique(lambda desk: ["CHAI"], lambda desk, symbol: Signal("BUY", stop=10**9))
    with pytest.raises(ValueError, match="cannot have its stop"):
        score(invented, broken, "broken")


def test_scoring_and_the_exchange_agree(invented):
    """The same trades placed as orders on the exchange earn what the score says they earn."""
    breakout, checked = load("opening-range-breakout"), 0
    for day in invented.replayable(breakout.HISTORY):
        for symbol in picks(invented, breakout, day):
            t = trade(invented, breakout, day, symbol)
            if t is None:
                continue
            account, stock = Account(invented, day, cash=10**9), Instrument(1, symbol, "NSE", "EQ", symbol)
            other = "SELL" if t.side == "BUY" else "BUY"
            account.move_clock(t.entered)
            account.place(stock, t.side, "MARKET", 1)
            stop = account.place(stock, other, "SL-M", 1, trigger=t.stop)
            account.move_clock(breakout.EXIT_AT)
            if stop.status != "COMPLETE":
                account.cancel(stop.id)
                account.place(stock, other, "MARKET", 1)
            assert account.pnl / t.entry * 100 == pytest.approx(t.move)
            checked += 1
    assert checked > 20
