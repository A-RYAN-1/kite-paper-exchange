# Guide for AI agents

Two jobs bring you here. Pick one.

## Trade a technique on the paper exchange

A person starts the exchange with `kpx serve`, or you run it in the background. Then:

- Use `kpx kite ...` for every Kite CLI command. Never run plain `kite`: that is the person's real account.
- `kpx clock` shows the time and the profit so far. `kpx clock 09:20` moves it forward. It never goes back; restart the
  server for a new morning.
- Put `--json` straight after `kpx kite` for output you can read: `kpx kite --json market quote NSE:CHAI`. One call takes
  up to 500 stocks.
- `kpx kite market instruments --out instruments.json` lists symbols, tokens and lot sizes. Futures are on `NFO`.
- Past candles: `kpx kite --json historical candles --instrument-token TOKEN --interval 5minute --from "2026-12-30 09:15:00"
  --to "2026-12-30 15:30:00"`. A candle appears once it has finished.
- An order without `--confirm` is a dry run. Here `--confirm` spends pretend money only.
- `SL-M` and `MARKET` orders need `--market-protection -1`.
- After every entry, place the stop. Before the day ends, cancel stops that are still waiting, then close positions.

If the person wants to go from here to real money, stop and tell them that it is their decision, and that Kite CLI's own
guide asks for their approval of every order.

## Add or change a technique

Follow [CONTRIBUTING.md](CONTRIBUTING.md). The rules people break most:

- Write the rule in the technique's `README.md` before the first score, and do not tune it afterwards.
- `signal` must work for any stock. Do not remember the picks between calls.
- Report the score you got. Do not hide a bad one.
- Leave the results table in the main `README.md` alone.

Check your work with `ruff format . && ruff check . && pytest`.
