import pytest

from kite_paper_exchange import sample
from kite_paper_exchange.market import Candle, Market


@pytest.fixture(scope="session")
def invented():
    return sample.market()


@pytest.fixture
def one_stock():
    """ACME on one morning: 100, then up to 110, then a jump down past 95."""

    def rows(*prices):
        times = ("09:15", "09:20", "09:25", "09:30")
        return [Candle(t, o, max(o, c), min(o, c), c, 10) for t, (o, c) in zip(times, prices, strict=True)]

    flat = rows(*[(100, 100)] * 4)
    bars = {
        "ACME": {
            "2026-12-29": flat,
            "2026-12-30": flat,
            "2026-12-31": rows((100, 100), (100, 110), (90, 92), (92, 98)),
        }
    }
    contract = dict(lot=50, oi=1000, oi_change=100, close=100.0, expiries=["2026-12-29", "2027-01-26"])
    return Market(bars, {d: {"ACME": contract} for d in ("2026-12-29", "2026-12-30")})
