"""Past prices, cut off at a replay clock.

Everything a technique or the exchange can see comes through here, and nothing here
returns a candle that had not finished by the time asked for.

A data folder holds:
  bars/<SYMBOL>.json   {"2026-12-31": {"09:15": [open, high, low, close, volume], ...}, ...}
  fno/<DAY>.json       {"<SYMBOL>": {"lot", "oi", "oi_change", "close", "expiries"}, ...}
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import NamedTuple

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
OPEN, CLOSE = "09:15", "15:30"
INDICES = ("NIFTY 50", "NIFTY BANK")


class Candle(NamedTuple):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class Quote(NamedTuple):
    last: float
    open: float
    high: float
    low: float
    previous_close: float
    volume: int


class Market:
    def __init__(self, bars: dict[str, dict[str, list[Candle]]], fno: dict[str, dict[str, dict]]):
        self.bars = bars
        self.fno = fno
        self.sessions = sorted({day for days in bars.values() for day in days})

    @classmethod
    def load(cls, folder: Path) -> Market:
        bars = {}
        for file in sorted((folder / "bars").glob("*.json")):
            days = json.loads(file.read_text(encoding="utf-8"))
            bars[file.stem] = {
                day: [Candle(time, *row) for time, row in sorted(rows.items())] for day, rows in days.items()
            }
        fno = {
            file.stem: json.loads(file.read_text(encoding="utf-8"))
            for file in sorted((folder / "fno").glob("*.json"))
        }
        if not bars or not fno:
            raise FileNotFoundError(f"no market data in {folder}")
        return cls(bars, fno)

    def replayable(self, history_days: int = 0) -> list[str]:
        """Sessions with a futures file from an earlier day and enough sessions before them."""
        first = min(self.fno)
        return [day for i, day in enumerate(self.sessions) if day > first and i >= history_days]

    def contracts(self, day: str) -> dict[str, dict]:
        """Lot size and open interest as published after the session before `day`."""
        earlier = [d for d in self.fno if d < day]
        if not earlier:
            raise ValueError(f"no futures data before {day}")
        return {s: c for s, c in self.fno[max(earlier)].items() if s in self.bars}

    def today(self, symbol: str, day: str, time: str) -> list[Candle]:
        """Candles of `day` that had finished by `time`. A 09:15 candle finishes at 09:20."""
        return [c for c in self.bars.get(symbol, {}).get(day, []) if c.time < time]

    def history(self, symbol: str, day: str, sessions: int) -> list[list[Candle]]:
        """The market's last `sessions` sessions before `day`, skipping any the stock did not trade in."""
        end = next((i for i, d in enumerate(self.sessions) if d >= day), len(self.sessions))
        own = self.bars.get(symbol, {})
        return [own[d] for d in self.sessions[max(0, end - sessions) : end] if d in own]

    def previous_close(self, symbol: str, day: str) -> float:
        own = self.bars.get(symbol, {})
        earlier = [d for d in own if d < day and own[d]]
        last_bar = own[max(earlier)][-1].close if earlier else 0.0
        official = self.contracts(day).get(symbol, {}).get("close", 0.0)
        # Price sources adjust old bars for splits and the exchange file does not, so distrust a big gap.
        if official and (not last_bar or abs(official / last_bar - 1) < 0.1):
            return official
        return last_bar

    def quote(self, symbol: str, day: str, time: str) -> Quote | None:
        before = self.previous_close(symbol, day)
        candles = self.today(symbol, day, time)
        if candles:
            return Quote(
                candles[-1].close,
                candles[0].open,
                max(c.high for c in candles),
                min(c.low for c in candles),
                before,
                sum(c.volume for c in candles),
            )
        return Quote(before, before, before, before, before, 0) if before else None


def future_symbol(symbol: str, expiry: str) -> str:
    """The name Kite gives a monthly future, such as YESBANK27JANFUT."""
    return f"{symbol}{dt.date.fromisoformat(expiry):%y%b}FUT".upper()
