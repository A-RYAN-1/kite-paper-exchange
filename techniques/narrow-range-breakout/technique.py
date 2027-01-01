"""After a stock's quietest day in seven, follow the first move out of that day's range."""

from kite_paper_exchange import Signal

BY = "A-RYAN-1"
PICK_AT = "09:20"
TRADE_AT = ("09:30", "09:45", "10:00", "10:15", "10:30")
EXIT_AT = "15:15"
HISTORY = 7


def high_low(session):
    return max(c.high for c in session), min(c.low for c in session)


def width(session):
    high, low = high_low(session)
    return (high - low) / session[0].open


def pick(desk):
    """Stocks whose quietest day was yesterday; the three quietest against their usual day."""
    quiet = {}
    for symbol in desk.symbols():
        widths = [width(session) for session in desk.history(symbol)]
        if 0 < widths[-1] == min(widths):
            quiet[symbol] = widths[-1] * len(widths) / sum(widths)
    return sorted(quiet, key=quiet.get)[:3]


def signal(desk, symbol):
    high, low = high_low(desk.history(symbol)[-1])
    last = desk.quote(symbol).last
    if last > high:
        return Signal("BUY", stop=low)
    if last < low:
        return Signal("SELL", stop=high)
