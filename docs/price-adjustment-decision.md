# Decision: price adjustment for splits and dividends

**Date:** 2026-09-17 · **Status:** accepted · **Phase:** 1

## Context

Alpaca returns **raw** (unadjusted) bars unless told otherwise. Until now every
request used that default. On a split day raw prices jump: NVDA fell from about
$1,200 to $120 on 2024-06-10 (10-for-1) without any real loss. With 500 days of
daily history that fake crash breaks EMA200, 52-week highs and lows, ATR,
historical volatility, support/resistance and any backtest that spans a split.
Dividends cause smaller drops on ex-dates.

Alpaca's `adjustment` parameter accepts `raw`, `split`, `dividend`, `all`.
Adjusted history is restated backwards: past bars change, the latest bars stay
equal to the traded prices (until the next corporate action).

## Decision

| Request mode | Adjustment | Why |
|---|---|---|
| `live` (current analysis, entry levels) | `split` | Levels stay equal to prices actually printed on the tape; no split jumps. Dividend adjustment would shift recent support/resistance slightly off real prices. |
| `historical` (backtests, regime, research) | `all` | Splits and dividends: price changes reflect total return, so backtests are not biased against dividend payers. |

Set in `config.toml` → `[data]` → `live_adjustment`, `historical_adjustment`.
Volumes are split-adjusted together with prices.

## Consequences

- Stored or logged prices from different dates are not directly comparable
  once a later corporate action restates history; always re-fetch, never
  append new bars onto an old adjusted file without re-adjusting (relevant to
  the local data cache task).
- Live and historical bars for the same day can differ slightly for dividend
  payers (`split` vs `all`); do not mix them in one series.

## Verification

- Offline tests assert every request sends the configured adjustment.
- `tests/test_network_adjustment.py` (run with `RUN_NETWORK_TESTS=1` and API keys)
  fetches NVDA and AVGO around their 2024 10-for-1 splits: adjusted bars must
  have no daily move above 25%, raw bars must show the split.

## Sources

- Alpaca API reference, historical stock bars (`adjustment` default `raw`):
  https://docs.alpaca.markets/reference/stockbars
