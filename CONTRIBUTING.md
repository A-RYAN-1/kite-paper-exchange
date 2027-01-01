# Contributing

Thank you for helping. The best first contribution is a technique, and it can be a losing one.

## Set up

```sh
git clone https://github.com/YOUR-NAME/kite-paper-exchange   # your fork
cd kite-paper-exchange
python -m venv .venv && source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e . pytest ruff
pytest
```

The tests use invented prices, so they need no download. They take about ten seconds.

## Add a technique

1. Look through [techniques/](techniques) and the
   [open ideas](https://github.com/A-RYAN-1/kite-paper-exchange/labels/technique). Comment on an issue to take it.
2. `git switch -c my-idea`, then `kpx new my-idea`.
3. **Write the rule first**, in the folder's `README.md`. Fix it before you look at a score. If you tune the rule until
   the score looks good, the score stops meaning anything.
4. Write `technique.py`, with your GitHub name in `BY`.
5. Run `pytest`, `ruff format .` and `ruff check .`.
6. Run `kpx fetch` and `kpx score my-idea`, and paste the score into the pull request, whatever it says.

Leave the results table alone. A maintainer updates it with `kpx score --write`, so that every row covers the same
mornings.

### What a desk can tell you

`pick` and `signal` both get a `desk`. It knows one morning up to one moment, and nothing after it.

| Call | Gives you |
|---|---|
| `desk.day`, `desk.time` | the date and the time, such as `"2026-12-31"` and `"09:20"` |
| `desk.symbols()` | stocks with futures that opened today and traded on all the past sessions you asked for |
| `desk.quote(symbol)` | `last`, `open`, `high`, `low`, `previous_close`, `volume` |
| `desk.today(symbol)` | today's finished 5-minute candles: `time`, `open`, `high`, `low`, `close`, `volume` |
| `desk.history(symbol)` | the past `HISTORY` sessions, oldest first, each a list of candles |
| `desk.oi_change(symbol)` | futures positions added or closed in the previous session |

### What a technique must do

- `signal` works for any stock, not only the ones you picked. Luck gets to pick too, and it uses your `signal`.
- The stop is a price that proves the idea wrong: below the entry for a BUY, above it for a SELL.
- The same morning always gives the same answer. No random numbers, network calls or files.
- It uses the standard library only.

The shared tests check most of this, including that the future stays hidden.

## Change the exchange

- One change per pull request, with a test that fails without it.
- To run the Kite CLI test, [install Kite CLI](https://github.com/zerodha/kite-cli#installation) and set `KPX_KITE` to
  the path of the program. CI always runs it.
- Anything that could send an order to a real account will not be merged.

| File | Does |
|---|---|
| `market.py` | past prices, cut off at the replay clock |
| `account.py` | orders, fills, positions and margin |
| `technique.py` | the desk, and following one technique for a morning |
| `score.py` | the test against luck |
| `server.py` | the Kite API that Kite CLI talks to |
| `fetch.py`, `sample.py` | real prices and invented ones |
| `cli.py` | the `kpx` command |

## Using an AI assistant

Fine. Point it at [AGENTS.md](AGENTS.md), read what it wrote, and be ready to explain it in review.

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md).
