# Decision: market data feed (IEX vs SIP)

**Date:** 2026-09-17 · **Status:** accepted · **Phase:** 1

## Context

Alpaca offers two feeds for US stock bars:

| | IEX | SIP |
|---|---|---|
| What it covers | One exchange (IEX) | All US exchanges (consolidated tape) |
| Share of volume | about 2.5% | 100% |
| Free (Basic) plan | real-time and historical | historical only if the request ends **at least 15 minutes ago** |
| Algo Trader Plus ($99/month) | yes | real-time, no delay; 10,000 API calls/min, unlimited stream symbols |

Free plan limits: 200 API calls/min, 30 symbols on the websocket.

Prices on IEX are close to SIP, but **volume is not**. Everything that uses
volume is distorted on IEX: RVOL, OBV, MFI, A/D line and above all VWAP
(Alpaca's per-bar `vwap` is computed from the chosen feed's trades). IEX bars
can also be missing entirely in quiet minutes.

## Decision

1. **Historical data, backtests, market regime and fundamentals price: SIP.**
   Free on the Basic plan because these requests can end 16 minutes ago.
   Backtests and research therefore see true market volume and VWAP.
2. **Live analysis (latest bars): IEX** while on the Basic plan, because it is
   the only real-time feed available.
3. **Never mix feeds in one series.** A live request is all IEX; a historical
   request is all SIP and simply stops 16 minutes before now.
4. **Revisit before phase 9 (Paper Trading MVP).** Live trading on IEX volume
   would make live signals differ from SIP backtests. Before the MVP runs daily,
   either subscribe to Algo Trader Plus (`subscription = "algo_trader_plus"`,
   `live_feed = "sip"`) or remove volume-based checks from live entry rules.

## Configuration

`config.toml`, section `[data]`:

```toml
subscription = "basic"      # or "algo_trader_plus"
historical_feed = "sip"
live_feed = "iex"           # "sip" only with algo_trader_plus (enforced in code)
sip_delay_minutes = 15
```

In code: `fetch_bars(..., mode="live" | "historical")` and
`get_all_timeframes(..., mode=...)`; `resolve_feed()` applies the rules.
The backtester, market regime and fundamentals use `mode="historical"`;
`mtf_technical`, `mtf_alignment`, `entry_risk` and `signal_logger` use live.

## Consequences

- Backtest volume and VWAP numbers will change versus the old IEX runs (the two
  CSVs in `logs/backtests/` from 2026-09-15 used IEX); compare only runs made
  with the same feed.
- Historical requests never include the last 16 minutes on the Basic plan.
- A live request with `live_feed = "sip"` on the Basic plan fails immediately
  with a clear message instead of an Alpaca permission error.

## Sources

- Alpaca, About Market Data API: https://docs.alpaca.markets/docs/about-market-data-api
- Alpaca, Market Data FAQ: https://docs.alpaca.markets/us/docs/market-data-faq
- Alpaca, Historical stock data: https://docs.alpaca.markets/docs/historical-stock-data-1
