"""Bet that the largest overnight gaps close again."""

from kite_paper_exchange import Signal

BY = "A-RYAN-1"
PICK_AT = "09:20"
TRADE_AT = ("09:30",)
EXIT_AT = "12:00"
HISTORY = 1


def gap(desk, symbol):
    quote = desk.quote(symbol)
    return quote.open / quote.previous_close - 1


def pick(desk):
    return sorted(desk.symbols(), key=lambda s: abs(gap(desk, s)), reverse=True)[:3]


def signal(desk, symbol):
    quote = desk.quote(symbol)
    if quote.previous_close < quote.last < quote.open and quote.last < quote.high:
        return Signal("SELL", stop=quote.high)
    if quote.previous_close > quote.last > quote.open and quote.last > quote.low:
        return Signal("BUY", stop=quote.low)
