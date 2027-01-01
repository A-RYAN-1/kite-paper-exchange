"""A pretend trading account: checks orders, fills them from past prices, keeps the profit and loss."""

from __future__ import annotations

from dataclasses import dataclass, field

from .market import CLOSE, OPEN, Candle, Market

MARGIN = 0.2  # share of a position's value held as margin, a round figure and not the exchange's own
MAX_AWAY = 0.05  # refuse a price further than this from the last one
WORKING = ("OPEN", "TRIGGER PENDING")


class Refused(ValueError):
    """The paper exchange will not take this order."""


def stop_fill(candles: list[Candle], since: str, trigger: float, buying: bool) -> tuple[str, float] | None:
    """When and where a stop order placed at `since` fills. A price that jumps past the stop fills worse."""
    for c in candles:
        if c.time >= since and (c.high >= trigger if buying else c.low <= trigger):
            return c.time, max(trigger, c.open) if buying else min(trigger, c.open)
    return None


@dataclass
class Instrument:
    token: int
    symbol: str
    exchange: str
    kind: str  # EQ, FUT or INDEX
    underlying: str
    lot: int = 1
    expiry: str = ""

    @property
    def key(self) -> str:
        return f"{self.exchange}:{self.symbol}"


@dataclass
class Order:
    id: str
    instrument: Instrument
    side: str
    type: str
    quantity: int
    product: str
    placed_at: str
    price: float = 0.0
    trigger: float = 0.0
    status: str = "OPEN"
    average: float = 0.0
    tag: str | None = None
    variety: str = "regular"


@dataclass
class Position:
    instrument: Instrument
    product: str
    last: float
    bought: int = 0
    buy_value: float = 0.0
    sold: int = 0
    sell_value: float = 0.0

    @property
    def quantity(self) -> int:
        return self.bought - self.sold

    @property
    def average(self) -> float:
        if not self.quantity:
            return 0.0
        return self.buy_value / self.bought if self.quantity > 0 else self.sell_value / self.sold

    @property
    def pnl(self) -> float:
        return self.sell_value - self.buy_value + self.quantity * self.last


@dataclass
class Account:
    market: Market
    day: str
    time: str = OPEN
    cash: float = 1_000_000.0
    orders: list[Order] = field(default_factory=list)

    def last(self, instrument: Instrument) -> float:
        quote = self.market.quote(instrument.underlying, self.day, self.time)
        return quote.last if quote else 0.0

    def move_clock(self, time: str) -> None:
        if time < self.time:
            raise Refused(f"the clock is at {self.time} and cannot go back to {time}")
        self.time = time
        for order in self.orders:
            self._try_fill(order)

    def place(
        self,
        instrument: Instrument,
        side: str,
        type: str,
        quantity: int,
        product: str = "MIS",
        price: float = 0.0,
        trigger: float = 0.0,
        tag: str | None = None,
        variety: str = "regular",
    ) -> Order:
        self._check(instrument, side, type, quantity, price, trigger)
        self._check_margin(instrument, side, quantity, product)
        order = Order(
            id=f"{self.day.replace('-', '')}{len(self.orders) + 1:07d}",
            instrument=instrument,
            side=side,
            type=type,
            quantity=quantity,
            product=product,
            placed_at=self.time,
            price=price,
            trigger=trigger,
            tag=tag,
            variety=variety,
            status="TRIGGER PENDING" if type.startswith("SL") else "OPEN",
        )
        self.orders.append(order)
        self._try_fill(order)
        return order

    def modify(self, order_id: str, **changes: float | int | str) -> Order:
        order = self._working(order_id)
        new = {k: changes.get(k, getattr(order, k)) for k in ("type", "quantity", "price", "trigger")}
        self._check(order.instrument, order.side, **new)
        for name, value in new.items():
            setattr(order, name, value)
        order.placed_at = self.time
        order.status = "TRIGGER PENDING" if order.type.startswith("SL") else "OPEN"
        self._try_fill(order)
        return order

    def cancel(self, order_id: str) -> Order:
        order = self._working(order_id)
        order.status = "CANCELLED"
        return order

    def positions(self) -> list[Position]:
        found: dict[tuple[str, str], Position] = {}
        for order in self.orders:
            if order.status != "COMPLETE":
                continue
            key = (order.instrument.key, order.product)
            if key not in found:
                found[key] = Position(order.instrument, order.product, self.last(order.instrument))
            position, value = found[key], order.quantity * order.average
            if order.side == "BUY":
                position.bought += order.quantity
                position.buy_value += value
            else:
                position.sold += order.quantity
                position.sell_value += value
        return list(found.values())

    @property
    def pnl(self) -> float:
        return sum(p.pnl for p in self.positions())

    @property
    def margin_used(self) -> float:
        return sum(abs(p.quantity) * p.average * MARGIN for p in self.positions())

    def _working(self, order_id: str) -> Order:
        for order in self.orders:
            if order.id == order_id and order.status in WORKING:
                return order
        raise Refused(f"order {order_id} is not open")

    def _check(self, instrument, side, type, quantity, price, trigger) -> None:
        if instrument.kind == "INDEX":
            raise Refused(f"{instrument.key} is an index and cannot be traded")
        if not OPEN <= self.time < CLOSE:
            raise Refused(f"the market is closed at {self.time}")
        if side not in ("BUY", "SELL"):
            raise Refused(f"unknown side {side}")
        if type not in ("MARKET", "LIMIT", "SL", "SL-M"):
            raise Refused(f"unknown order type {type}")
        if quantity <= 0 or quantity % instrument.lot:
            raise Refused(f"quantity must be a multiple of the lot size {instrument.lot}")
        if type in ("LIMIT", "SL") and price <= 0:
            raise Refused(f"a {type} order needs a price")
        if type.startswith("SL") and trigger <= 0:
            raise Refused(f"a {type} order needs a trigger price")
        last = self.last(instrument)
        if not last:
            raise Refused(f"no price yet for {instrument.key}")
        if type == "LIMIT" and abs(price / last - 1) > MAX_AWAY:
            raise Refused(f"price {price:g} is more than {MAX_AWAY:.0%} away from the last price {last:g}")
        if type.startswith("SL") and (trigger <= last if side == "BUY" else trigger >= last):
            where = "above" if side == "BUY" else "below"
            raise Refused(f"a {side} stop must trigger {where} the last price {last:g}")

    def _check_margin(self, instrument, side, quantity, product) -> None:
        held = sum(
            p.quantity
            for p in self.positions()
            if p.instrument.key == instrument.key and p.product == product
        )
        extra = abs(held + (quantity if side == "BUY" else -quantity)) - abs(held)
        needed, free = extra * self.last(instrument) * MARGIN, self.cash + self.pnl - self.margin_used
        if extra > 0 and needed > free:
            raise Refused(f"needs {needed:,.0f} rupees of margin and {free:,.0f} is free")

    def _try_fill(self, order: Order) -> None:
        if order.status not in WORKING:
            return
        buying, last, at = order.side == "BUY", self.last(order.instrument), None
        if order.type == "MARKET":
            at = last
        elif order.type == "LIMIT":
            candles = self.market.today(order.instrument.underlying, self.day, self.time)
            since = [c for c in candles if c.time >= order.placed_at]
            touched = any(c.low <= order.price if buying else c.high >= order.price for c in since)
            if order.price >= last if buying else order.price <= last:
                at = order.price if since else last
            elif touched:
                at = order.price
        else:
            candles = self.market.today(order.instrument.underlying, self.day, self.time)
            hit = stop_fill(candles, order.placed_at, order.trigger, buying)
            # shortcut: an SL order fills like SL-M, ignoring its limit; split them when a technique needs it
            at = hit[1] if hit else None
        if at is not None:
            order.status, order.average = "COMPLETE", at
