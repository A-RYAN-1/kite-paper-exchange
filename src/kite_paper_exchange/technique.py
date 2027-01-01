"""What a technique is, and the desk it works from."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

from .account import stop_fill
from .market import OPEN, Candle, Market, Quote

FOLDER = Path("techniques")


class Signal(NamedTuple):
    side: str  # BUY or SELL
    stop: float  # the price that proves the idea wrong


class Trade(NamedTuple):
    symbol: str
    side: str
    entered: str
    entry: float
    stop: float
    exited: str
    exit: float
    stopped: bool

    @property
    def move(self) -> float:
        """Percent gained before costs."""
        return (self.exit / self.entry - 1) * (100 if self.side == "BUY" else -100)


class Desk:
    """Everything a technique may look at: one morning, up to `time`. The future is not here."""

    def __init__(self, market: Market, day: str, time: str, history_days: int):
        self._market, self.day, self.time, self._days = market, day, time, history_days

    def symbols(self) -> list[str]:
        """Stocks with futures that opened today and traded on every one of the past sessions."""
        return [
            s
            for s in self._market.contracts(self.day)
            if self._opened(self.today(s))
            and len(past := self.history(s)) == self._days
            and all(self._opened(session) for session in past)
        ]

    def quote(self, symbol: str) -> Quote:
        quote = self._market.quote(symbol, self.day, self.time)
        if quote is None:
            raise LookupError(f"no price for {symbol} at {self.day} {self.time}")
        return quote

    def today(self, symbol: str) -> list[Candle]:
        """Today's finished 5-minute candles, oldest first."""
        return self._market.today(symbol, self.day, self.time)

    def history(self, symbol: str) -> list[list[Candle]]:
        """The past HISTORY sessions, oldest first, each a list of 5-minute candles."""
        return self._market.history(symbol, self.day, self._days)

    def oi_change(self, symbol: str) -> int:
        """Futures positions added (or closed, if negative) in the previous session."""
        return self._market.contracts(self.day)[symbol]["oi_change"]

    @staticmethod
    def _opened(candles: list[Candle]) -> bool:
        return bool(candles) and candles[0].time == OPEN


def names() -> list[str]:
    return sorted(f.parent.name for f in FOLDER.glob("*/technique.py") if not f.parent.name.startswith("_"))


def load(name: str) -> ModuleType:
    """A technique by name, or by the path of a folder kept anywhere else."""
    file = next(
        (f for f in (FOLDER / name / "technique.py", Path(name) / "technique.py") if f.exists()), None
    )
    if file is None:
        raise LookupError(
            f"no technique called {name}; found: {', '.join(names()) or 'none, run this in the repo'}"
        )
    spec = importlib.util.spec_from_file_location(f"technique_{file.parent.name.replace('-', '_')}", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    missing = [
        a
        for a in ("BY", "PICK_AT", "TRADE_AT", "EXIT_AT", "HISTORY", "pick", "signal")
        if not hasattr(module, a)
    ]
    if missing:
        raise LookupError(f"{file} is missing {', '.join(missing)}")
    if not OPEN < module.PICK_AT <= min(module.TRADE_AT) <= max(module.TRADE_AT) < module.EXIT_AT <= "15:30":
        raise LookupError(
            f"{file}: times must run from PICK_AT to TRADE_AT to EXIT_AT, between 09:20 and 15:30"
        )
    return module


def picks(market: Market, technique: ModuleType, day: str) -> list[str]:
    return technique.pick(Desk(market, day, technique.PICK_AT, technique.HISTORY))


def trade(market: Market, technique: ModuleType, day: str, symbol: str) -> Trade | None:
    """Follow the technique on one stock: enter at the last price, leave at the stop or at EXIT_AT."""
    for time in technique.TRADE_AT:
        desk = Desk(market, day, time, technique.HISTORY)
        signal = technique.signal(desk, symbol)
        if signal is None:
            continue
        side, stop = signal
        entry = desk.quote(symbol).last
        if side not in ("BUY", "SELL") or (stop >= entry if side == "BUY" else stop <= entry):
            raise ValueError(f"{symbol} {day} {time}: {side} at {entry:g} cannot have its stop at {stop:g}")
        candles = market.today(symbol, day, technique.EXIT_AT)
        hit = stop_fill(candles, time, stop, buying=side == "SELL")
        exited, price = hit or (technique.EXIT_AT, candles[-1].close)
        return Trade(symbol, side, time, entry, stop, exited, price, hit is not None)
    return None
