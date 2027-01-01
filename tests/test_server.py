import json
import socket
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from kite_paper_exchange import server


@pytest.fixture
def call(invented):
    exchange = server.Exchange(invented, "2026-12-25")
    running, _ = server.start(exchange, port=0)

    def send(path, method="GET", **form):
        body = urllib.parse.urlencode(form).encode() if form else None
        request = urllib.request.Request(f"http://127.0.0.1:{running.server_port}{path}", body, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as reply:
                text = reply.read().decode()
                return json.loads(text)["data"] if text.startswith("{") else text
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)["message"]

    send.exchange, send.port = exchange, running.server_port
    yield send
    running.shutdown()
    running.server_close()


def order(**changes):
    return dict(
        exchange="NFO",
        tradingsymbol="CHAI26DECFUT",
        transaction_type="BUY",
        order_type="MARKET",
        quantity=500,
        product="MIS",
    ) | {k: v for k, v in changes.items()}


def test_an_order_from_start_to_profit(call):
    call("/paper/clock", "POST", time="09:30")
    placed = call("/orders/regular", "POST", **order())
    assert call(f"/orders/{placed['order_id']}")[0]["status"] == "COMPLETE"
    call("/paper/clock", "POST", time="15:15")
    (position,) = call("/portfolio/positions")["net"]
    price = call("/quote?i=NFO:CHAI26DECFUT")["NFO:CHAI26DECFUT"]["last_price"]
    assert position["pnl"] == pytest.approx((price - position["average_price"]) * 500)
    assert call("/user/margins/equity")["utilised"]["span"] > 0


def test_changing_and_cancelling_a_waiting_order(call):
    call("/paper/clock", "POST", time="09:30")
    last = call("/quote?i=NSE:CHAI")["NSE:CHAI"]["last_price"]
    far = round(last * 0.96, 2)
    placed = call("/orders/regular", "POST", **order(order_type="LIMIT", price=far))["order_id"]
    call(f"/orders/regular/{placed}", "PUT", price=far + 1)
    assert call(f"/orders/{placed}")[0]["price"] == far + 1
    call(f"/orders/regular/{placed}", "DELETE")
    assert call(f"/orders/{placed}")[0]["status"] == "CANCELLED"


def test_errors_are_explained(call):
    assert call("/orders/regular", "POST", **order(quantity=7)) == (
        400,
        "paper exchange: quantity must be a multiple of the lot size 500",
    )
    assert call("/orders/regular", "POST", **order(tradingsymbol="NOPE"))[0] == 400
    assert call("/orders/regular", "POST", exchange="NFO")[0] == 400
    assert call("/baskets")[0] == 404


def test_candles_stop_at_the_clock(call):
    token = call.exchange.by_key["NSE:CHAI"].token
    call("/paper/clock", "POST", time="09:25")
    query = urllib.parse.urlencode({"from": "2026-12-24 15:20:00", "to": "2026-12-25 15:30:00"})
    times = [c[0][:16] for c in call(f"/instruments/historical/{token}/5minute?{query}")["candles"]]
    assert times == ["2026-12-24T15:20", "2026-12-24T15:25", "2026-12-25T09:15", "2026-12-25T09:20"]
    (_, today) = call(f"/instruments/historical/{token}/day?{query}")["candles"]
    assert today[0].startswith("2026-12-25")


def test_only_live_futures_are_listed(call):
    listed = call("/instruments/NFO")
    assert "CHAI26DECFUT" in listed and "CHAI27JANFUT" in listed
    assert "CHAI26NOVFUT" not in listed


def test_a_dropped_connection_is_quiet(call, capfd):

    client = socket.create_connection(("127.0.0.1", call.port))
    client.setsockopt(
        socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)
    )
    client.sendall(b"GET /orders HTTP/1.1\r\n")
    client.close()
    time.sleep(0.2)
    assert "Traceback" not in capfd.readouterr().err
    assert call("/orders") == []


def test_the_index_answers_to_the_token_kite_cli_knows(call):
    query = urllib.parse.urlencode({"from": "2026-12-24 09:15:00", "to": "2026-12-24 09:15:00"})
    assert len(call(f"/instruments/historical/256265/5minute?{query}")["candles"]) == 1


def test_ticker_packets_have_the_size_kite_uses(call):
    exchange = call.exchange
    assert len(exchange.packet(exchange.by_key["NSE:CHAI"].token)) == 184
    assert len(exchange.packet(exchange.by_key["NSE:NIFTY 50"].token)) == 28
    assert exchange.packet(1) == b""


def test_it_listens_on_this_computer_only():
    assert server.HOST == "127.0.0.1"
