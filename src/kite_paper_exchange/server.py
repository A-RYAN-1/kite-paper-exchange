"""The part of the Kite API that Kite CLI uses, answered from past prices. Listens on this computer only."""

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import io
import json
import struct
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .account import Account, Instrument, Order, Refused
from .market import INDICES, IST, Candle, Market, future_symbol

HOST, PORT, TICKER_PORT = "127.0.0.1", 8899, 8898
NAME = "kite-paper-exchange"
INDEX_TOKENS = (256265, 260105)  # Kite CLI asks for these two by their real numbers
COLUMNS = (
    "instrument_token exchange_token tradingsymbol name last_price expiry strike tick_size lot_size "
    "instrument_type segment exchange"
).split()
NOTHING = ("/portfolio/holdings", "/portfolio/holdings/auctions", "/gtt/triggers", "/alerts", "/trades")
EMPTY_DEPTH = [dict(price=0, quantity=0, orders=0)] * 5


def instruments(market: Market, day: str) -> list[Instrument]:
    """Every index, stock and live monthly future on `day`. Stock and future tokens are our own."""
    found = [
        Instrument(token, name, "NSE", "INDEX", name)
        for token, name in zip(INDEX_TOKENS, INDICES, strict=True)
    ]
    number = 1000
    for symbol, contract in sorted(market.contracts(day).items()):
        number += 1
        found.append(Instrument(number * 256 + 1, symbol, "NSE", "EQ", symbol))
        for month, expiry in enumerate(e for e in contract["expiries"] if e >= day):
            token = (number * 10 + month) * 256 + 2
            name = future_symbol(symbol, expiry)
            found.append(Instrument(token, name, "NFO", "FUT", symbol, contract["lot"], expiry))
    return found


class Exchange:
    """One replay day, one pretend account, in the JSON shapes Kite CLI expects."""

    def __init__(self, market: Market, day: str):
        if day not in market.replayable():
            raise LookupError(
                f"no replay data for {day}; the data covers {', '.join(market.replayable()[-5:])}"
            )
        self.market, self.day, self.account = market, day, Account(market, day)
        self.instruments = instruments(market, day)
        self.by_key = {i.key: i for i in self.instruments}
        self.by_token = {i.token: i for i in self.instruments}

    @property
    def now(self) -> str:
        return f"{self.day} {self.account.time}:00"

    def status(self) -> dict:
        return dict(server=NAME, day=self.day, time=self.account.time, pnl=round(self.account.pnl, 2))

    def instruments_csv(self, exchange: str | None) -> bytes:
        out = io.StringIO()
        write = csv.writer(out, lineterminator="\n").writerow
        write(COLUMNS)
        for i in self.instruments:
            if exchange in (None, i.exchange):
                segment = {"INDEX": "INDICES", "FUT": "NFO-FUT"}.get(i.kind, "NSE")
                kind = "EQ" if i.kind == "INDEX" else i.kind
                write(
                    (i.token, i.token >> 8, i.symbol, i.underlying, 0, i.expiry, 0, 0.05, i.lot, kind)
                    + (segment, i.exchange)
                )
        return out.getvalue().encode()

    def quote(self, instrument: Instrument) -> dict | None:
        q = self.market.quote(instrument.underlying, self.day, self.account.time)
        if q is None:
            return None
        return dict(
            instrument_token=instrument.token,
            timestamp=self.now,
            last_trade_time=self.now,
            last_price=q.last,
            last_quantity=0,
            buy_quantity=0,
            sell_quantity=0,
            volume=q.volume,
            average_price=0,
            oi=0,
            oi_day_high=0,
            oi_day_low=0,
            net_change=round(q.last - q.previous_close, 2),
            lower_circuit_limit=round(q.previous_close * 0.6, 2),
            upper_circuit_limit=round(q.previous_close * 1.4, 2),
            ohlc=dict(open=q.open, high=q.high, low=q.low, close=q.previous_close),
            depth=dict(buy=EMPTY_DEPTH, sell=EMPTY_DEPTH),
        )

    def candles(self, token: int, interval: str, start: str, end: str, with_oi: bool) -> dict:
        if token not in self.by_token:
            raise Refused(f"no instrument with token {token}")
        if interval == "minute":
            raise Refused("the smallest candle here is 5minute")
        symbol, rows = self.by_token[token].underlying, []
        size = 10_000 if interval == "day" else max(1, int(interval.removesuffix("minute")) // 5)
        for day in self.market.bars.get(symbol, {}):
            if day > self.day:
                continue
            past = self.market.today(symbol, day, self.account.time if day == self.day else "24:00")
            for i in range(0, len(past), size):
                group: list[Candle] = past[i : i + size]
                at = f"{day} {'00:00' if interval == 'day' else group[0].time}"
                length = 10 if interval == "day" else 16
                if start[:length] <= at[:length] <= end[:length]:
                    high, low = max(c.high for c in group), min(c.low for c in group)
                    row = [f"{at.replace(' ', 'T')}:00+0530", group[0].open, high, low, group[-1].close]
                    rows.append(row + [sum(c.volume for c in group)] + [0] * with_oi)
        return dict(candles=sorted(rows))

    def order(self, o: Order) -> dict:
        done = o.quantity if o.status == "COMPLETE" else 0
        cancelled = o.quantity if o.status == "CANCELLED" else 0
        placed = f"{self.day} {o.placed_at}:00"
        return dict(
            placed_by="PAPER1",
            order_id=o.id,
            exchange_order_id=o.id,
            parent_order_id=None,
            status=o.status,
            status_message=None,
            status_message_raw=None,
            order_timestamp=placed,
            exchange_update_timestamp=placed,
            exchange_timestamp=placed,
            variety=o.variety,
            modified=False,
            exchange=o.instrument.exchange,
            tradingsymbol=o.instrument.symbol,
            instrument_token=o.instrument.token,
            order_type=o.type,
            transaction_type=o.side,
            validity="DAY",
            product=o.product,
            quantity=o.quantity,
            disclosed_quantity=0,
            price=o.price,
            trigger_price=o.trigger,
            average_price=o.average,
            filled_quantity=done,
            pending_quantity=o.quantity - done - cancelled,
            cancelled_quantity=cancelled,
            market_protection=0,
            meta={},
            tag=o.tag,
            guid="",
        )

    def order_detail(self, order_id: str, part: str = "") -> list:
        found = [self.order(o) for o in self.account.orders if o.id == order_id]
        if not found:
            raise Refused(f"no order {order_id}")
        # shortcut: no list of single trades; add it when someone needs `kite orders trades`
        return [] if part == "trades" else found

    def positions(self) -> dict:
        rows = []
        for p in self.account.positions():
            buy, sell = (v / q if q else 0 for v, q in ((p.buy_value, p.bought), (p.sell_value, p.sold)))
            sides = {}
            for day in ("", "day_"):
                sides |= {
                    f"{day}buy_quantity": p.bought,
                    f"{day}buy_price": buy,
                    f"{day}buy_value": p.buy_value,
                }
                sides |= {f"{day}sell_quantity": p.sold, f"{day}sell_price": sell}
                sides |= {f"{day}sell_value": p.sell_value}
            rows.append(
                dict(
                    tradingsymbol=p.instrument.symbol,
                    exchange=p.instrument.exchange,
                    instrument_token=p.instrument.token,
                    product=p.product,
                    quantity=p.quantity,
                    overnight_quantity=0,
                    multiplier=1,
                    average_price=p.average,
                    close_price=0,
                    last_price=p.last,
                    value=p.sell_value - p.buy_value,
                    pnl=p.pnl,
                    m2m=p.pnl,
                    unrealised=p.pnl if p.quantity else 0,
                    realised=0 if p.quantity else p.pnl,
                    buy_m2m=p.buy_value,
                    sell_m2m=p.sell_value,
                    **sides,
                )
            )
        return dict(net=rows, day=rows)

    def margins(self) -> dict:
        def segment(cash: float, used: float, pnl: float) -> dict:
            live = cash - used + pnl
            available = dict(cash=cash, opening_balance=cash, live_balance=live)
            available |= dict.fromkeys(("adhoc_margin", "collateral", "intraday_payin"), 0)
            utilised = dict(debits=used - pnl, span=used, m2m_unrealised=pnl)
            utilised |= dict.fromkeys(
                ("exposure", "m2m_realised", "option_premium", "payout", "holding_sales", "turnover")
                + ("liquid_collateral", "stock_collateral", "delivery"),
                0,
            )
            return dict(enabled=True, net=live, available=available, utilised=utilised)

        account = self.account
        return dict(
            equity=segment(account.cash, account.margin_used, account.pnl), commodity=segment(0, 0, 0)
        )

    def get(self, path: str, query: dict[str, list[str]]) -> dict | list:
        first = {k: v[0] for k, v in query.items()}
        if path == "/paper":
            return self.status()
        if path.startswith("/instruments/historical/"):
            token, interval = path.split("/")[3:5]
            return self.candles(int(token), interval, first["from"], first["to"], first.get("oi") == "1")
        if path in ("/quote", "/quote/ohlc", "/quote/ltp"):
            asked = {k: self.quote(self.by_key[k]) for k in query.get("i", []) if k in self.by_key}
            return {k: q for k, q in asked.items() if q}
        if path == "/portfolio/positions":
            return self.positions()
        if path == "/orders":
            return [self.order(o) for o in self.account.orders]
        if path.startswith("/orders/"):
            return self.order_detail(*path.split("/")[2:])
        if path.startswith("/user/margins"):
            segment = path.removeprefix("/user/margins").strip("/")
            return self.margins()[segment] if segment else self.margins()
        if path.startswith("/user/profile"):
            return dict(
                user_id="PAPER1",
                user_type="individual",
                email="",
                user_name="Paper Trader",
                user_shortname="Paper",
                broker="ZERODHA",
                exchanges=["NSE", "NFO"],
                products=["CNC", "NRML", "MIS"],
                order_types=["MARKET", "LIMIT", "SL", "SL-M"],
                avatar_url=None,
                meta=dict(demat_consent="physical"),
            )
        if (
            path in NOTHING
            or path.startswith("/mf/")
            or path in ("/portfolio/holdings/mf", "/bids/ipo/instruments")
        ):
            return []
        raise LookupError(path)

    def change(self, method: str, path: str, form: dict[str, str]) -> dict:
        parts = path.strip("/").split("/")
        if method == "POST" and path == "/paper/clock":
            self.account.move_clock(form["time"])
            return self.status()
        if parts[0] != "orders" or len(parts) != (2 if method == "POST" else 3):
            raise LookupError(path)
        number = dict(price=float(form.get("price") or 0), trigger=float(form.get("trigger_price") or 0))
        if method == "POST":
            key = f"{form['exchange']}:{form['tradingsymbol']}"
            if key not in self.by_key:
                raise Refused(f"no such instrument {key}")
            order = self.account.place(
                self.by_key[key],
                form["transaction_type"],
                form["order_type"],
                int(form["quantity"]),
                product=form["product"],
                tag=form.get("tag"),
                variety=parts[1],
                **number,
            )
        elif method == "PUT":
            sent = dict(type=form.get("order_type"), quantity=int(form.get("quantity") or 0)) | number
            order = self.account.modify(parts[2], **{k: v for k, v in sent.items() if v})
        else:
            order = self.account.cancel(parts[2])
        return dict(order_id=order.id)

    def packet(self, token: int) -> bytes:
        """One quote in Kite's binary ticker format, prices in paise."""
        instrument = self.by_token.get(token)
        quote = instrument and self.quote(instrument)
        if not quote:
            return b""
        paise = [round(quote["ohlc"][k] * 100) for k in ("open", "high", "low", "close")]
        last, change = round(quote["last_price"] * 100), round(quote["net_change"] * 100)
        if instrument.kind == "INDEX":
            return struct.pack(">7i", token, last, paise[1], paise[2], paise[0], paise[3], change)
        at = int(dt.datetime.fromisoformat(self.now).replace(tzinfo=IST).timestamp())
        volume = min(quote["volume"], 2**31 - 1)
        return struct.pack(">16i", token, last, 0, 0, volume, 0, 0, *paise, at, 0, 0, 0, at) + bytes(120)


def handler(exchange: Exchange, lock: threading.Lock) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def reply(self, body: bytes, code: int = 200, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def fail(self, code: int, message: str, kind: str) -> None:
            body = dict(status="error", message=f"paper exchange: {message}", error_type=kind)
            self.reply(json.dumps(body).encode(), code)

        def handle_any(self) -> None:
            url = urllib.parse.urlsplit(self.path)
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            try:
                with lock:
                    if self.command == "GET" and url.path in (
                        "/instruments",
                        "/instruments/NSE",
                        "/instruments/NFO",
                    ):
                        name = url.path.removeprefix("/instruments").strip("/") or None
                        return self.reply(exchange.instruments_csv(name), kind="text/csv")
                    if self.command == "GET":
                        data = exchange.get(url.path, urllib.parse.parse_qs(url.query))
                    else:
                        form = dict(urllib.parse.parse_qsl(body))
                        data = exchange.change(self.command, url.path, form)
                self.reply(json.dumps(dict(status="success", data=data)).encode())
            except Refused as error:
                self.fail(400, str(error), "InputException")
            except KeyError as error:
                self.fail(400, f"missing {error}", "InputException")
            except ValueError as error:
                self.fail(400, str(error), "InputException")
            except LookupError:
                self.fail(404, f"{self.command} {url.path} is not supported", "GeneralException")

        do_GET = do_POST = do_PUT = do_DELETE = handle_any

        def log_message(self, *args) -> None:
            pass

    return Handler


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        # Closing Kite CLI cuts its open connections, which is not worth a traceback.
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


async def ticker(exchange: Exchange, lock: threading.Lock, port: int) -> None:
    """Live prices for Kite CLI's full screen, resent every second."""
    from websockets.asyncio.server import serve
    from websockets.exceptions import ConnectionClosed

    async def client(socket) -> None:
        wanted: set[int] = set()

        async def push() -> None:
            while True:
                with lock:
                    packets = [p for p in map(exchange.packet, wanted) if p]
                body = b"".join(struct.pack(">H", len(p)) + p for p in packets)
                await socket.send(struct.pack(">H", len(packets)) + body if packets else b"\0")
                await asyncio.sleep(1)

        sender = asyncio.create_task(push())
        try:
            async for message in socket:
                request = json.loads(message)
                if request.get("a") == "subscribe":
                    wanted.update(request["v"])
                elif request.get("a") == "unsubscribe":
                    wanted.difference_update(request["v"])
                elif request.get("a") == "mode":
                    wanted.update(request["v"][1])
        except ConnectionClosed:
            pass
        finally:
            sender.cancel()

    async with serve(client, HOST, port):
        await asyncio.Future()


def start(exchange: Exchange, port: int = PORT) -> tuple[ThreadingHTTPServer, threading.Lock]:
    """Answer requests in the background; the caller keeps the process alive."""
    lock = threading.Lock()
    server = Server((HOST, port), handler(exchange, lock))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, lock


def run(exchange: Exchange) -> None:
    _, lock = start(exchange)
    asyncio.run(ticker(exchange, lock, TICKER_PORT))
