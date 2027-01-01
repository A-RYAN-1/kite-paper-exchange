"""Opening range breakout on the stocks with the most unusual opening."""

from statistics import mean

from kite_paper_exchange import Signal

BY = "A-RYAN-1"
PICK_AT = "09:20"
TRADE_AT = ("09:25", "09:30")
EXIT_AT = "15:15"
HISTORY = 14


def width(candle):
    return (candle.high - candle.low) / candle.open


def unusual(desk, symbol):
    """How many times its usual size this morning's first candle is."""
    usual = mean(width(session[0]) for session in desk.history(symbol))
    return width(desk.today(symbol)[0]) / usual if usual else 0


def pick(desk):
    fresh = [s for s in desk.symbols() if desk.oi_change(s) > 0]
    return sorted(fresh, key=lambda s: unusual(desk, s), reverse=True)[:3]


def signal(desk, symbol):
    first, last = desk.today(symbol)[0], desk.quote(symbol).last
    if last > first.high:
        return Signal("BUY", stop=first.low)
    if last < first.low:
        return Signal("SELL", stop=first.high)
