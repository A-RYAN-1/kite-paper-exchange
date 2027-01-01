# opening-range-breakout

## The idea

When a stock has an unusually wild opening and then pushes past it, the push may continue.

## The rule

1. At 9:20, note the high and low of each stock's first five minutes. That is its range.
2. Divide the size of that range by the stock's usual one over the last 14 mornings. Keep the three largest, and only
   stocks where traders added futures positions yesterday.
3. At 9:25 and 9:30, look at each of the three. Above the range, buy. Below it, sell. Inside it, do nothing.
4. Put the stop on the other side of the range.
5. Close everything at 15:15.

## Where it fails

Mornings that swing both ways. The price leaves the range, you follow, and it comes straight back.

## Source

The opening range breakout is old. Limiting it to stocks with unusual activity follows Zarattini, Barbon and Aziz,
[A Profitable Day Trading Strategy For The U.S. Equity Market](https://doi.org/10.2139/ssrn.4729284), who measured
activity by volume. This version uses the size of the range.
