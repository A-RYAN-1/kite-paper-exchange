"""Every folder in techniques/ has to pass these. A contributor does not need to write any of them."""

import re
from pathlib import Path

import pytest

from kite_paper_exchange import Signal
from kite_paper_exchange.market import Market
from kite_paper_exchange.score import score
from kite_paper_exchange.technique import Desk, load, names

HEADINGS = ("The idea", "The rule", "Where it fails", "Source")
every = pytest.mark.parametrize("name", [*names(), "_template"])


def change_the_future(market, day, time):
    """The same market, with every price after this moment doubled."""

    def double(candle):
        return candle._replace(**{k: getattr(candle, k) * 2 for k in ("open", "high", "low", "close")})

    bars = {
        symbol: {
            d: [double(c) if (d, c.time) >= (day, time) else c for c in candles]
            for d, candles in days.items()
        }
        for symbol, days in market.bars.items()
    }
    fno = {
        d: {s: c | dict(oi_change=-c["oi_change"]) for s, c in stocks.items()} if d >= day else stocks
        for d, stocks in market.fno.items()
    }
    return Market(bars, fno)


@every
def test_cannot_see_the_future(invented, name):
    technique = load(name)
    for day in invented.replayable(technique.HISTORY)[-4:]:
        now = Desk(invented, day, technique.PICK_AT, technique.HISTORY)
        other = Desk(
            change_the_future(invented, day, technique.PICK_AT), day, technique.PICK_AT, technique.HISTORY
        )
        assert technique.pick(now) == technique.pick(other)
        for time in technique.TRADE_AT:
            changed = change_the_future(invented, day, time)
            for symbol in now.symbols():
                ours, theirs = (
                    technique.signal(Desk(m, day, time, technique.HISTORY), symbol)
                    for m in (invented, changed)
                )
                assert ours == theirs


@every
def test_picks_real_stocks_once_and_signals_on_any_stock(invented, name):
    technique = load(name)
    for day in invented.replayable(technique.HISTORY):
        desk = Desk(invented, day, technique.PICK_AT, technique.HISTORY)
        picked = technique.pick(desk)
        assert len(set(picked)) == len(picked)
        assert set(picked) <= set(desk.symbols())
    for symbol in desk.symbols():
        found = technique.signal(Desk(invented, day, technique.TRADE_AT[-1], technique.HISTORY), symbol)
        assert found is None or isinstance(found, Signal)


@every
def test_scores_the_same_twice_and_trades_at_least_once(invented, name):
    first, second = (score(invented, load(name), name) for _ in range(2))
    assert first == second
    assert first.trades > 0


@pytest.mark.parametrize("name", names())
def test_the_rule_is_written_down(name):
    text = Path("techniques", name, "README.md").read_text(encoding="utf-8")
    assert [h for h in HEADINGS if not re.search(rf"^## {h}$", text, re.M)] == []
    assert "TODO" not in text
