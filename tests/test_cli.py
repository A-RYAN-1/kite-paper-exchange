import os
import shutil
import subprocess
import sys

import pytest

from kite_paper_exchange import cli, server
from kite_paper_exchange.technique import load, picks, trade


def kpx(*arguments, **more):
    command = [sys.executable, "-c", "from kite_paper_exchange.cli import main; main()", *arguments]
    return subprocess.run(command, capture_output=True, text=True, **more)


def test_the_quick_start_works():
    result = kpx("score", "opening-range-breakout", "--sample")
    assert result.returncode == 0, result.stderr
    assert "verdict" in result.stdout


def test_invented_prices_never_reach_the_results():
    result = kpx("score", "--sample", "--write")
    assert result.returncode and "real prices only" in result.stderr


def test_an_unknown_technique_lists_the_known_ones():
    assert "gap-fade" in kpx("run", "nope", "--sample").stderr


def test_a_new_technique_runs_before_it_is_edited(tmp_path, monkeypatch, invented):
    monkeypatch.setattr(cli, "FOLDER", tmp_path)
    shutil.copytree("techniques/_template", tmp_path / "_template")
    cli.new("my-idea")
    assert picks(invented, load(str(tmp_path / "my-idea")), "2026-12-25")
    with pytest.raises(LookupError, match="already exists"):
        cli.new("my-idea")
    with pytest.raises(LookupError, match="lowercase"):
        cli.new("../escape")


def test_kite_cli_gets_nothing_of_the_real_account(monkeypatch):
    for name in ("KITE_ACCESS_TOKEN", "KITE_USER_ID", "kite_api_root"):
        monkeypatch.setenv(name, "real")
    environment = cli.kite_environment()
    assert "real" not in environment.values()
    assert environment["KITE_API_ROOT"] == "http://127.0.0.1:8899"
    assert server.NAME in environment["KITE_CONFIG"]


@pytest.mark.parametrize(
    "arguments", [["auth", "login"], ["--json", "auth", "login"], ["--config=x", "orders", "list"]]
)
def test_kite_cli_cannot_sign_in(arguments):
    with pytest.raises(LookupError, match="never signs in"):
        cli.kite(arguments)


@pytest.mark.skipif(not os.environ.get("KPX_KITE"), reason="set KPX_KITE to the Kite CLI program")
def test_the_real_kite_cli_earns_what_the_score_says(invented, monkeypatch):
    breakout = load("opening-range-breakout")
    day, t = next(
        (day, t)
        for day in reversed(invented.replayable(breakout.HISTORY))
        for symbol in picks(invented, breakout, day)
        if (t := trade(invented, breakout, day, symbol)) and not t.stopped
    )
    exchange = server.Exchange(invented, day)
    running, _ = server.start(exchange, port=0)
    monkeypatch.setattr(cli, "URL", f"http://127.0.0.1:{running.server_port}")

    def order(side, *more):
        what = [
            "--exchange",
            "NSE",
            "--tradingsymbol",
            t.symbol,
            "--transaction-type",
            side,
            "--quantity",
            "5",
        ]
        what += ["--product", "MIS", "--validity", "DAY", "--market-protection", "-1", "--order-type", *more]
        return cli.kite(["orders", "place", *what])

    other = "SELL" if t.side == "BUY" else "BUY"
    try:
        cli.ask("/paper/clock", dict(time=t.entered))
        assert order(t.side, "MARKET") == 0
        assert exchange.account.orders == [], "a dry run must not reach the exchange"
        assert order(t.side, "MARKET", "--confirm") == 0
        assert order(other, "SL-M", "--trigger-price", str(t.stop), "--confirm") == 0
        cli.ask("/paper/clock", dict(time=breakout.EXIT_AT))
        assert order(other, "MARKET", "--confirm") == 0
        assert exchange.account.pnl / 5 / t.entry * 100 == pytest.approx(t.move)
        for command in (
            ["portfolio", "positions"],
            ["orders", "list"],
            ["user", "margins"],
            ["market", "quote", f"NSE:{t.symbol}"],
        ):
            assert cli.kite(command) == 0
        assert cli.kite(["orders", "get", exchange.account.orders[0].id]) == 0
        assert cli.kite(["orders", "cancel", "--order-id", exchange.account.orders[1].id, "--confirm"]) == 0
    finally:
        running.shutdown()
        running.server_close()
