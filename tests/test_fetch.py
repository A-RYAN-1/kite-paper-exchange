import datetime as dt
import io
import json
import zipfile

from kite_paper_exchange import fetch
from kite_paper_exchange.market import IST, Market

HEADER = "FinInstrmTp,TckrSymb,XpryDt,UndrlygPric,OpnIntrst,ChngInOpnIntrst,NewBrdLotQty"
ROWS = (
    "STF,ACME,2027-01-26,101.5,900,100,50",
    "STF,ACME,2026-12-29,101.5,100,-20,50",
    "STO,ACME,2026-12-29,1,1,1,50",
)


def futures_file():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("fo.csv", "\n".join((HEADER, *ROWS)))
    return out.getvalue()


def chart(day, close):
    stamps = [int(dt.datetime(*day, 9, m, tzinfo=IST).timestamp()) for m in (15, 20)]
    prices = {k: [100.004, None] for k in ("open", "high", "low")} | dict(
        close=[close, None], volume=[5, None]
    )
    return json.dumps(
        {"chart": {"result": [{"timestamp": stamps, "indicators": {"quote": [prices]}}]}}
    ).encode()


def test_futures_are_added_up_across_expiries():
    stock = dict(lot=50, oi=1000, oi_change=80, close=101.5, expiries=["2026-12-29", "2027-01-26"])
    assert fetch.parse_futures(futures_file()) == {"ACME": stock}


def test_a_download_can_be_replayed_and_never_loses_old_days(tmp_path, monkeypatch):
    answer = {"body": chart((2026, 12, 30), 99)}
    monkeypatch.setattr(
        fetch,
        "get",
        lambda url: answer["body"] if "yahoo" in url else futures_file() if "20261230" in url else None,
    )
    fetch.fetch(tmp_path, today=dt.date(2026, 12, 31))
    answer["body"] = chart((2026, 12, 31), 103)
    saved, missing = fetch.fetch(tmp_path, today=dt.date(2026, 12, 31))
    assert (saved, missing) == (3, [])
    market = Market.load(tmp_path)
    assert market.replayable(1) == ["2026-12-31"]
    (candle,) = market.today("ACME", "2026-12-31", "09:20")
    assert candle == ("09:15", 100.0, 100.0, 100.0, 103, 5)
