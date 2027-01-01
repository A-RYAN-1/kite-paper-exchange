"""The kpx command."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import fetch, sample, server
from .market import Market
from .score import ROUNDS, score, table
from .technique import FOLDER, load, names, picks, trade

DATA = Path("data")
README = Path("README.md")
MARKS = ("<!-- results -->", "<!-- /results -->")
URL = f"http://{server.HOST}:{server.PORT}"


def open_market(invented: bool) -> Market:
    if not invented and (DATA / "bars").exists():
        return Market.load(DATA)
    print("Using invented sample prices. Run `kpx fetch` to download real ones.", file=sys.stderr)
    return sample.market()


def ask(path: str, form: dict | None = None) -> dict:
    """Talk to our own server, and make sure it is ours."""
    body = urllib.parse.urlencode(form).encode() if form else None
    try:
        with urllib.request.urlopen(URL + path, data=body, timeout=5) as reply:
            data = json.load(reply)["data"]
    except urllib.error.HTTPError as error:
        raise LookupError(json.load(error)["message"]) from None
    except OSError:
        raise LookupError("the paper exchange is not running; start it with `kpx serve`") from None
    if not isinstance(data, dict) or data.get("server") != server.NAME:
        raise LookupError(f"something else is answering at {URL}")
    return data


def kite_environment() -> dict[str, str]:
    """Nothing of the real account gets through: no inherited KITE_ setting, and a config file of our own."""
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith("KITE_")}
    folder = Path(tempfile.gettempdir()) / server.NAME
    folder.mkdir(exist_ok=True)
    return clean | dict(
        KITE_API_ROOT=URL,
        KITE_TICKER_URL=f"ws://{server.HOST}:{server.TICKER_PORT}",
        KITE_API_KEY="paper",
        KITE_ACCESS_TOKEN="paper",
        KITE_CONFIG=str(folder / "config.json"),
        KITE_NO_UPDATE_CHECK="1",
    )


def kite(arguments: list[str]) -> int:
    if "auth" in arguments or any(a.startswith("--config") for a in arguments):
        raise LookupError("`kpx kite` never signs in and keeps its own config file")
    program = os.environ.get("KPX_KITE") or shutil.which("kite")
    if not program:
        raise LookupError("Kite CLI is not installed: https://github.com/zerodha/kite-cli#installation")
    ask("/paper")
    return subprocess.run([program, *arguments], env=kite_environment()).returncode


def show_run(market: Market, name: str, day: str | None) -> None:
    technique = load(name)
    days = market.replayable(technique.HISTORY)
    day = day or days[-1]
    if day not in days:
        raise LookupError(f"cannot replay {day}; choose from {days[0]} to {days[-1]}")
    chosen = picks(market, technique, day)
    print(f"{day}  {name}\n{technique.PICK_AT}  picked {', '.join(chosen) or 'nothing'}")
    for symbol in chosen:
        t = trade(market, technique, day, symbol)
        if t is None:
            print(f"       {symbol:<12} no trade")
            continue
        print(f"{t.entered}  {symbol:<12} {t.side} at {t.entry:g}, stop at {t.stop:g}")
        why = "stopped out" if t.stopped else "closed"
        print(f"{t.exited}  {symbol:<12} {why} at {t.exit:g}, {t.move:+.2f}% before costs")


def show_scores(market: Market, chosen: list[str], write: bool) -> None:
    scores = [score(market, load(n), Path(n).name) for n in chosen or names()]
    if not scores:
        raise LookupError("no techniques found; run this in the repo")
    for s in scores:
        print(f"\n{s.name}  ({s.first} to {s.last})")
        print(f"  mornings  {s.up} up, {s.down} down, {s.mornings - s.up - s.down} with no result")
        if s.trades:
            print(f"  trades    {s.trades}, {s.winners} made money, {s.average:+.2f}% each after costs")
        if s.everyone is not None:
            print(f"  control   {s.everyone:+.2f}% each when the same rule trades every stock")
        print(f"  luck      random picks did as well in {s.lucky:,} of {ROUNDS:,} rounds")
        print(f"  verdict   {s.verdict}")
    if write:
        text = README.read_text(encoding="utf-8")
        if not all(mark in text for mark in MARKS):
            raise LookupError(f"{README} has lost its {' and '.join(MARKS)} lines")
        head, tail = text.split(MARKS[0])[0], text.split(MARKS[1])[1]
        window = f"Real prices, {min(s.first for s in scores)} to {max(s.last for s in scores)}."
        block = f"{MARKS[0]}\n\n{table(scores)}\n\n{window}\n\n{MARKS[1]}"
        README.write_text(f"{head}{block}{tail}", encoding="utf-8", newline="\n")
        print(f"\nupdated the results in {README}")


def new(name: str) -> None:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise LookupError("use lowercase words with dashes, such as gap-fade")
    target = FOLDER / name
    if target.exists():
        raise LookupError(f"{target} already exists")
    shutil.copytree(FOLDER / "_template", target, ignore=shutil.ignore_patterns("__pycache__"))
    readme = target / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("NAME", name), encoding="utf-8", newline="\n"
    )
    print(f"Created {target}. Write the rule in README.md, then technique.py, then run `kpx score {name}`.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="kpx", description="A practice stock exchange for Kite CLI.")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, text: str, market: bool = False) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text)
        if market:
            command.add_argument("--sample", action="store_true", help="use invented prices")
        return command

    command = add("score", "test techniques on every morning, against random picks", market=True)
    command.add_argument("technique", nargs="*", help="a name or a folder; all of them when left out")
    command.add_argument(
        "--write", action="store_true", help="update the results in README.md (every technique, real prices)"
    )
    command = add("run", "follow one technique through one morning", market=True)
    command.add_argument("technique")
    command.add_argument("--day", help="YYYY-MM-DD, the latest when left out")
    add("new", "start a technique from the template").add_argument("name")
    add("fetch", "download past prices into data/")
    command = add("serve", "start the exchange on this computer", market=True)
    command.add_argument("--day", help="YYYY-MM-DD, the latest when left out")
    command = add("clock", "show the exchange's clock, or move it forward")
    command.add_argument("time", nargs="?", help="HH:MM")
    add("kite", "run Kite CLI against the exchange: kpx kite market quote NSE:CHAI")

    # argparse would try to read Kite CLI's own flags, so hand those over first.
    if sys.argv[1:2] == ["kite"]:
        args, rest = argparse.Namespace(command="kite"), sys.argv[2:]
    else:
        args, rest = parser.parse_args(), []
    try:
        if args.command == "kite":
            sys.exit(kite(rest))
        elif args.command == "score":
            if args.write and args.technique:
                raise LookupError("--write scores every technique; leave the names out")
            if args.write and (args.sample or not (DATA / "bars").exists()):
                raise LookupError("the results take real prices only; run `kpx fetch` first")
            show_scores(open_market(args.sample), args.technique, args.write)
        elif args.command == "run":
            show_run(open_market(args.sample), args.technique, args.day)
        elif args.command == "new":
            new(args.name)
        elif args.command == "fetch":
            saved, missing = fetch.fetch(DATA)
            print(f"saved {saved} symbols in {DATA}/; no candles for: {', '.join(missing) or 'none'}")
        elif args.command == "serve":
            market = open_market(args.sample)
            exchange = server.Exchange(market, args.day or market.replayable()[-1])
            print(
                f"Paper exchange at {URL}, {exchange.day} {exchange.account.time}. Ctrl+C stops it.",
                flush=True,
            )
            print(
                "In another terminal: `kpx kite` for the full screen, `kpx clock 09:20` to move time.",
                flush=True,
            )
            server.run(exchange)
        elif args.command == "clock":
            state = ask("/paper/clock", dict(time=args.time)) if args.time else ask("/paper")
            print(f"{state['day']} {state['time']}, profit and loss {state['pnl']:+,.2f} rupees")
    except KeyboardInterrupt:
        pass
    except (LookupError, ValueError, OSError) as error:
        sys.exit(f"kpx: {error}")
