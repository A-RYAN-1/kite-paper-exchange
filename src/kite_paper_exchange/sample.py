"""Invented prices, so the quick start and the tests need no download."""

from __future__ import annotations

import datetime as dt
import random

from .market import INDICES, Candle, Market

STOCKS = ("AMBA", "BANYAN", "CHAI", "DOSA", "EKTARA", "FALOODA", "GULMOHAR", "HALDI", "IMLI", "JALEBI")
SESSIONS = 40
TIMES = [f"{m // 60:02}:{m % 60:02}" for m in range(9 * 60 + 15, 15 * 60 + 30, 5)]


def market() -> Market:
    """The same made-up market every time: prices wander, and some mornings open wild."""
    dice = random.Random(7)
    days, day = [], dt.date(2026, 11, 2)
    while len(days) < SESSIONS:
        if day.weekday() < 5:
            days.append(day.isoformat())
        day += dt.timedelta(1)
    bars, fno = {}, {d: {} for d in days}
    for n, symbol in enumerate((*STOCKS, *INDICES)):
        price, oi, bars[symbol] = 200.0 * (n + 1), 1_000_000, {}
        for d in days:
            wild = dice.choice((1, 1, 1, 4))
            price *= 1 + dice.gauss(0, 0.004 * wild)  # the overnight gap
            rows = []
            for i, time in enumerate(TIMES):
                step = 0.0015 * (wild if i < 3 else 1)
                start, price = price, max(1.0, price * (1 + dice.gauss(0, step)))
                edge = [start * (1 + abs(dice.gauss(0, step)) * sign) for sign in (1, -1)]
                high, low = max(start, price, edge[0]), min(start, price, edge[1])
                rows.append(Candle(time, *(round(p, 2) for p in (start, high, low, price)), 1000))
            price = rows[-1].close
            bars[symbol][d] = rows
            if symbol in STOCKS:
                change = dice.randrange(-50_000, 50_000, 500)
                oi += change
                expiries = ["2026-11-24", "2026-12-29", "2027-01-26"]
                fno[d][symbol] = dict(lot=500, oi=oi, oi_change=change, close=price, expiries=expiries)
    return Market(bars, fno)
