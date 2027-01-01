"""One line that says what the technique bets on."""

from kite_paper_exchange import Signal

BY = "your-github-name"
PICK_AT = "09:20"  # when the stocks are chosen
TRADE_AT = ("09:30",)  # when each one is checked for an entry, until one is found
EXIT_AT = "15:15"  # when whatever is still open is closed
HISTORY = 1  # past sessions the rule needs


def pick(desk):
    """The stocks to watch this morning. This example takes the three that moved most."""

    def move(symbol):
        quote = desk.quote(symbol)
        return abs(quote.last / quote.previous_close - 1)

    return sorted(desk.symbols(), key=move, reverse=True)[:3]


def signal(desk, symbol):
    """BUY or SELL with a stop price, or nothing. Must work for any stock, since luck gets to pick too."""
    quote = desk.quote(symbol)
    if quote.low < quote.last > quote.previous_close:
        return Signal("BUY", stop=quote.low)
