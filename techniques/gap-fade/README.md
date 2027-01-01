# gap-fade

## The idea

Overnight news can push the opening price too far. Once the first rush is over, part of that gap may close.

## The rule

1. At 9:20, measure how far each stock opened from yesterday's close. Keep the three largest gaps, up or down.
2. At 9:30, check that the price has started moving back: below the open after a gap up, above it after a gap down,
   and not yet past yesterday's close.
3. Trade towards yesterday's close. Put the stop at the morning's high when selling, at its low when buying.
4. Close everything at 12:00.

## Where it fails

Gaps with a real reason behind them, such as results or a takeover. Those often keep going.

## Source

A common trading idea. A University of Turku thesis
[found stocks giving back part of an overnight move](https://www.utupub.fi/bitstreams/88057d2a-1ee8-4c05-9592-c535a21b502c/download)
in US stocks from 2011 to 2024 and doubted that it can be traded for profit.
