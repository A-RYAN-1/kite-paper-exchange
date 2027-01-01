<h1 align="center">kite-paper-exchange</h1>

<p align="center">
  <b>Test a trading idea on real Indian market mornings, with pretend money, against pure luck.</b><br>
  Then practise it with Zerodha's official <a href="https://github.com/zerodha/kite-cli">Kite CLI</a>, without an account.
</p>

<p align="center">
  <a href="https://github.com/A-RYAN-1/kite-paper-exchange/actions/workflows/ci.yml"><img src="https://github.com/A-RYAN-1/kite-paper-exchange/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="Python 3.11 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/techniques-wanted-2ea44f" alt="Techniques wanted"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#results">Results</a> ·
  <a href="#add-your-technique">Add your technique</a> ·
  <a href="#practise-with-kite-cli">Practise with Kite CLI</a> ·
  <a href="#how-the-scoring-works">Scoring</a> ·
  <a href="#questions">Questions</a>
</p>

![A terminal scoring the opening range breakout: 50 trades, half of them winners, and random picks did as well in 152 of 1,000 rounds. The verdict is that it could be luck.](assets/score.png)

Zerodha [has no practice environment](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)
for its trading API. This is one that runs on your computer. It replays past mornings, fills orders with pretend
money, and answers the question most backtests skip: **would random picks have done just as well?**

## Quick start

Needs Python 3.11 or newer. No account, no keys and no download: the first run uses invented prices.

```sh
git clone https://github.com/A-RYAN-1/kite-paper-exchange
cd kite-paper-exchange
pip install -e .
kpx score
```

For real prices, run `kpx fetch`. It took 43 seconds here and saves about 60 sessions of every stock with futures.

```sh
kpx fetch
kpx score opening-range-breakout
kpx run opening-range-breakout --day 2026-12-31
```

## Results

Every technique gets the same test. Yours can be the next row.

<!-- results -->

| Technique | By | Mornings (up, down, no result) | Trades (winners) | Average trade | Same rule, every stock | Random rounds that did as well | Verdict |
|---|---|---|---|---|---|---|---|
| [opening-range-breakout](techniques/opening-range-breakout/README.md) | [@A-RYAN-1](https://github.com/A-RYAN-1) | 46 (14, 18, 14) | 50 (25) | +0.17% | -0.06% | 152 of 1,000 | could be luck |
| [gap-fade](techniques/gap-fade/README.md) | [@A-RYAN-1](https://github.com/A-RYAN-1) | 59 (19, 26, 14) | 68 (32) | -0.01% | -0.06% | 420 of 1,000 | loses money |
| [narrow-range-breakout](techniques/narrow-range-breakout/README.md) | [@A-RYAN-1](https://github.com/A-RYAN-1) | 53 (21, 32, 0) | 124 (49) | -0.21% | -0.14% | 833 of 1,000 | loses money |

Real prices, 2026-10-06 to 2026-12-31.

<!-- /results -->

The average is per trade, after 0.12% for costs. Nothing here has earned real money, and sixty mornings is a small
sample.

## Add your technique

A technique is one folder: the rule in plain English and a short Python file. You do not write any tests, because every
folder runs through [the same ones](tests/test_techniques.py).

1. `kpx new my-idea` copies the template.
2. Write the rule in `techniques/my-idea/README.md`, before you look at any score.
3. Turn it into code in `technique.py`. Two functions are all it takes:

   ```python
   def pick(desk):
       """Which stocks to watch this morning."""
       return sorted(desk.symbols(), key=lambda s: desk.quote(s).volume, reverse=True)[:3]


   def signal(desk, symbol):
       """BUY or SELL with a stop price, or nothing."""
       quote = desk.quote(symbol)
       if quote.last > quote.open:
           return Signal("BUY", stop=quote.low)
   ```

4. `kpx score my-idea` tells you how it did.
5. Open a pull request. **A technique that loses money is welcome.** Knowing what does not work is the point.

No code? [Describe the rule in an issue](https://github.com/A-RYAN-1/kite-paper-exchange/issues/new?template=technique.yml)
and someone can build it. The full guide, with everything a `desk` can tell you, is in [CONTRIBUTING.md](CONTRIBUTING.md).

## Practise with Kite CLI

Start the exchange in one terminal. It opens at 9:15 and time stands still until you move it.

```sh
kpx serve --day 2026-12-31
```

In another, put `kpx` in front of any Kite CLI command:

```sh
kpx clock 09:25
kpx kite market quote NSE:YESBANK
kpx kite orders place --exchange NFO --tradingsymbol YESBANK27JANFUT --transaction-type SELL \
    --order-type LIMIT --price 20.39 --quantity 31100 --product MIS --validity DAY --confirm
kpx clock 15:15
kpx kite portfolio positions
```

`kpx kite` on its own opens the full screen. To let an AI agent trade, point it at [AGENTS.md](AGENTS.md).

**Your real account stays out of it.** `kpx kite` removes every `KITE_` setting it finds, keeps a separate config file,
refuses to sign in, and checks that the paper exchange is the one answering before it runs anything. The server listens
on your computer only.

What works: quotes, candles of 5 minutes and up, market, limit and stop-loss orders, changes, cancellations, positions,
margins and live prices on the full screen. What does not yet: options, GTT orders, alerts and the screener.

## How the scoring works

```mermaid
flowchart LR
    A[Past mornings] --> B[Your three picks]
    A --> C[Three random picks,<br>1,000 times]
    B --> D[Same rule,<br>same costs]
    C --> D
    D --> E{How often did<br>luck do as well?}
```

- **Luck plays too.** On every morning, random stocks replace your picks and follow your own entry, stop and exit. If luck
  did as well in fewer than 50 of 1,000 rounds, the technique beats luck so far. Otherwise it could be luck.
- **The scorer was tested on noise.** On 60 invented markets with nothing to find, luck matched the same technique in
  495 of 1,000 rounds on average, where a fair test gives 500.
- **No peeking.** A technique only sees candles that had finished by then. A test doubles every later price and checks
  that no decision changes.
- **The score and the exchange agree.** A test places the same trades through the real Kite CLI and compares the profit.

With many techniques in one table, one in twenty would pass the 50 mark by luck alone. Read a good score as a reason to
test on new mornings.

### What it leaves out

- It trades at the last price with no queue. In a fast market or a frozen stock, a real order may not fill.
- Futures use the stock's price, and the margin is a flat 20%.
- The 0.12% cost is an estimate, and the prices come from free sources that can have gaps.

## Questions

<details>
<summary>Is the market data included?</summary>

No. It belongs to its sources, so everyone downloads their own. `kpx fetch` reads NSE's daily futures file and Yahoo
Finance's unofficial chart service, for personal use. Yahoo keeps about 60 sessions of 5-minute prices; run it now and
then and the older days stay on your disk.
</details>

<details>
<summary>Can it place a real order?</summary>

No. Nothing here talks to Zerodha. To trade for real you would use Kite CLI directly, with your own sign-in.
</details>

<details>
<summary>How is this different from other tools?</summary>

[OpenAlgo](https://github.com/marketcalls/openalgo) is a full trading platform with a sandbox that runs on live prices
and a broker login. This is a small tool for replaying past mornings with no account, and a shared collection of
techniques that all take the same test.
</details>

<details>
<summary>Is this made by Zerodha?</summary>

No. It is an independent project. Kite and Zerodha are trademarks of their owner.
</details>

## Contributing

Techniques, fixes and questions are all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md) or a
[good first issue](https://github.com/A-RYAN-1/kite-paper-exchange/labels/good%20first%20issue).

## License

[MIT](LICENSE). Contributions come in under the same license.

## Before real money

This is for learning. It is not investment advice, and a good score on past mornings says little about the next one.
Exchanges have rules for automated orders, so ask your broker what applies to you.
