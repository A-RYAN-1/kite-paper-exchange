"""Download past prices for your own use: futures from NSE, 5-minute candles from Yahoo Finance."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .market import IST

NSE = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{}?interval=5m&range=60d"
INDEX_NAMES = {"NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK"}
DAYS = 90  # calendar days of futures files, a little more than Yahoo's 60 sessions


def get(url: str) -> bytes | None:
    """The body, or None when the source has no such file."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                return reply.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            failure = error
        except OSError as error:
            failure = error
        time.sleep(2**attempt)
    raise OSError(f"{url}: {failure}")


def parse_futures(body: bytes) -> dict[str, dict]:
    archive = zipfile.ZipFile(io.BytesIO(body))
    found: dict[str, dict] = {}
    for row in csv.DictReader(io.TextIOWrapper(archive.open(archive.namelist()[0]))):
        if row["FinInstrmTp"] != "STF":
            continue
        lot, close = int(row["NewBrdLotQty"]), float(row["UndrlygPric"] or 0)
        stock = found.setdefault(row["TckrSymb"], dict(lot=lot, oi=0, oi_change=0, close=close, expiries=[]))
        stock["oi"] += int(row["OpnIntrst"] or 0)
        stock["oi_change"] += int(row["ChngInOpnIntrst"] or 0)
        stock["expiries"] = sorted({*stock["expiries"], row["XpryDt"]})
    return found


def parse_bars(body: bytes) -> dict[str, dict[str, list]]:
    result = json.loads(body)["chart"]["result"][0]
    quote, days = result["indicators"]["quote"][0], {}
    for i, stamp in enumerate(result.get("timestamp", [])):
        row = [quote[k][i] for k in ("open", "high", "low", "close")]
        if None in row:
            continue
        at = dt.datetime.fromtimestamp(stamp, IST)
        days.setdefault(f"{at:%Y-%m-%d}", {})[f"{at:%H:%M}"] = [
            *(round(p, 2) for p in row),
            quote["volume"][i] or 0,
        ]
    return days


def save_bars(file: Path, days: dict) -> None:
    """Add to what is saved, because Yahoo forgets 5-minute candles after about 60 sessions."""
    old = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    file.write_text(json.dumps(old | days), encoding="utf-8")


def fetch(folder: Path, today: dt.date | None = None) -> tuple[int, list[str]]:
    """Fill the folder. Returns how many stocks were saved and which had no candles."""
    (folder / "fno").mkdir(parents=True, exist_ok=True)
    (folder / "bars").mkdir(exist_ok=True)
    today = today or dt.datetime.now(IST).date()

    def futures(day: dt.date) -> None:
        file = folder / "fno" / f"{day}.json"
        if not file.exists() and (body := get(NSE.format(day=day))):
            file.write_text(json.dumps(parse_futures(body)), encoding="utf-8")

    def candles(symbol: str) -> str | None:
        ticker = INDEX_NAMES.get(symbol, f"{symbol}.NS")
        body = get(YAHOO.format(urllib.parse.quote(ticker)))
        days = parse_bars(body) if body else {}
        if not days:
            return symbol
        save_bars(folder / "bars" / f"{symbol}.json", days)
        return None

    with ThreadPoolExecutor(4) as pool:
        dates = (today - dt.timedelta(n) for n in range(DAYS))
        list(pool.map(futures, (d for d in dates if d.weekday() < 5)))
        files = sorted((folder / "fno").glob("*.json"))
        if not files:
            raise OSError("NSE returned no futures files; try again later")
        symbols = {*INDEX_NAMES, *(s for f in files for s in json.loads(f.read_text(encoding="utf-8")))}
        missing = [s for s in pool.map(candles, sorted(symbols)) if s]
    return len(symbols) - len(missing), missing
