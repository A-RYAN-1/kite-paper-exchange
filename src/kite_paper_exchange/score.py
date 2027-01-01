"""Does a technique beat luck? Same mornings, same rule, but the stocks are picked at random."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass
from types import ModuleType

from .market import Market
from .technique import Desk, picks, trade

COST = 0.12  # percent of the trade's value for brokerage, taxes and slippage, both ways together; an estimate
ROUNDS = 1000


@dataclass
class Score:
    name: str
    by: str  # GitHub user name
    first: str
    last: str
    mornings: int
    up: int
    down: int
    trades: int
    winners: int
    average: float | None  # percent per trade after costs
    everyone: float | None  # the same rule on every stock, percent per trade after costs
    lucky: int  # random rounds that did at least as well, of ROUNDS

    @property
    def verdict(self) -> str:
        if not self.trades:
            return "never traded"
        if self.trades < 30:
            return "too few trades to tell"
        if self.average <= 0:
            return "loses money"
        return "beats luck so far" if self.lucky < ROUNDS * 0.05 else "could be luck"


def score(market: Market, technique: ModuleType, name: str) -> Score:
    days = market.replayable(technique.HISTORY)
    if not days:
        raise LookupError(f"{name} needs {technique.HISTORY} past sessions and the data has fewer")
    mine, pools, trades, everyone = [], [], [], []
    for day in days:
        symbols = Desk(market, day, technique.PICK_AT, technique.HISTORY).symbols()
        net = {s: t.move - COST for s in symbols if (t := trade(market, technique, day, s))}
        picked = picks(market, technique, day)
        everyone += net.values()
        trades += [net[s] for s in picked if s in net]
        # A pick that never triggered earned nothing, for the technique and for luck alike.
        pools.append(([net.get(s, 0.0) for s in symbols], len(picked)))
        mine.append(sum(net.get(s, 0.0) for s in picked) / len(picked) if picked else 0.0)
    dice = random.Random(0)
    rounds = (sum(sum(dice.sample(pool, n)) / n for pool, n in pools if n) for _ in range(ROUNDS))
    return Score(
        name=name,
        by=technique.BY,
        first=days[0],
        last=days[-1],
        mornings=len(days),
        up=sum(m > 0 for m in mine),
        down=sum(m < 0 for m in mine),
        trades=len(trades),
        winners=sum(t > 0 for t in trades),
        average=statistics.mean(trades) if trades else None,
        everyone=statistics.mean(everyone) if everyone else None,
        lucky=sum(r >= sum(mine) for r in rounds),
    )


def table(scores: list[Score]) -> str:
    """The results as a Markdown table, the hardest to explain by luck first."""
    rows = [
        "| Technique | By | Mornings (up, down, no result) | Trades (winners) | Average trade "
        "| Same rule, every stock | Random rounds that did as well | Verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in sorted(scores, key=lambda s: s.lucky):
        flat = s.mornings - s.up - s.down
        average, everyone = (f"{x:+.2f}%" if x is not None else "-" for x in (s.average, s.everyone))
        rows.append(
            f"| [{s.name}](techniques/{s.name}/README.md) | [@{s.by}](https://github.com/{s.by}) "
            f"| {s.mornings} ({s.up}, {s.down}, {flat}) "
            f"| {s.trades} ({s.winners}) | {average} | {everyone} | {s.lucky:,} of {ROUNDS:,} | {s.verdict} |"
        )
    return "\n".join(rows)
