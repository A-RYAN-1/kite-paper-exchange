import pytest

from kite_paper_exchange.account import Account, Instrument, Refused

ACME = Instrument(1, "ACME27JANFUT", "NFO", "FUT", "ACME", 50)


@pytest.fixture
def account(one_stock):
    account = Account(one_stock, "2026-12-31")
    account.move_clock("09:25")
    return account


def test_a_market_order_fills_at_the_last_finished_price(account):
    order = account.place(ACME, "BUY", "MARKET", 50)
    assert (order.status, order.average) == ("COMPLETE", 110)


def test_a_price_that_jumps_past_the_stop_fills_at_the_worse_price(account):
    account.place(ACME, "BUY", "MARKET", 50)
    stop = account.place(ACME, "SELL", "SL-M", 50, trigger=95)
    assert stop.status == "TRIGGER PENDING"
    account.move_clock("09:30")
    assert (stop.status, stop.average) == ("COMPLETE", 90)
    assert account.pnl == (90 - 110) * 50
    assert account.margin_used == 0


def test_a_limit_order_waits_for_its_price(account):
    order = account.place(ACME, "BUY", "LIMIT", 50, price=105)
    assert order.status == "OPEN"
    account.move_clock("09:30")
    assert (order.status, order.average) == ("COMPLETE", 105)


def test_a_cancelled_order_never_fills(account):
    order = account.place(ACME, "BUY", "LIMIT", 50, price=105)
    account.cancel(order.id)
    account.move_clock("09:30")
    assert order.status == "CANCELLED"
    with pytest.raises(Refused, match="not open"):
        account.cancel(order.id)


@pytest.mark.parametrize(
    ("order", "why"),
    [
        (dict(side="BUY", type="MARKET", quantity=51), "lot size"),
        (dict(side="BUY", type="MARKET", quantity=0), "lot size"),
        (dict(side="HOLD", type="MARKET", quantity=50), "unknown side"),
        (dict(side="BUY", type="LIMIT", quantity=50), "needs a price"),
        (dict(side="BUY", type="LIMIT", quantity=50, price=11), "away from the last price"),
        (dict(side="SELL", type="SL-M", quantity=50, trigger=120), "must trigger below"),
        (dict(side="BUY", type="MARKET", quantity=50_000), "margin"),
    ],
)
def test_orders_the_exchange_refuses(account, order, why):
    with pytest.raises(Refused, match=why):
        account.place(ACME, **order)
    assert account.orders == []


def test_the_clock_only_moves_forward(account):
    with pytest.raises(Refused, match="cannot go back"):
        account.move_clock("09:20")
