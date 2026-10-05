# The readable backtest report — 2026-10-05

> **RESULT.** One command, one file:
> `cd ~/trading-ai && .venv/bin/python reports/backtest_report.py`
> writes a **self-contained HTML report** into `logs/backtests/`. No CDN, no web fonts, no
> fetch, no images — inline SVG charts and one short theme toggle — so it opens from a disk
> years from now with the network off.
>
> **The page and the terminal render the same structure.** `analysis/portfolio.py::assemble`
> now returns the numbers; `_report` prints them and `reports/backtest_report.py` draws them.
> Neither computes a figure of its own, so the HTML cannot disagree with the console — the
> same rule the decision path got from the one-code-path task, for the same reason: two things that each
> work out the same answer are two things that can drift, and the one nobody is watching is
> the one that goes wrong.

## What is in it

The headline verdict, then stat tiles; the account against all four benchmarks on **one
axis** in one chart; the drawdown in its own panel below it; year by year; what the gate
refused and by which rule; the standard ratios in **both readings**; the Monte Carlo
distribution with the realised drawdown marked inside it and the bleed expressed as years;
the stress windows; **every closed position** in a scrollable table; and last, the section
that matters most.

## The last section is the point

A report that quietly drops its caveats is a worse artefact than no report, because it reads
as though there were none. So the page carries, in the file rather than in whoever wrote it:

- **the six rules the simulation could not apply**, each named, so the 18.9% approval rate
  reads as the **upper bound** it is — plus the one thing assumed, that every short was easy
  to borrow, which the gate would otherwise have refused outright and made this long-only
  without saying so;
- **the seal**: the holdout window, the 16 symbols never analysed, and `openings: 0`;
- **the bar**: 302 searches run against this data in all, so a claim needs |t| ≥ 3.76 against
  the 2.90 that luck alone supplies at that many looks;
- **the two warnings over the stress table** — those rows have no error bars and are in
  dollars, so a sign there is not a sign in R, with the high-VIX row as the worked example of
  exactly that mistake;
- **the 2020 crash** named as a hole the data cannot reach;
- the equal-weighted basket of our own 31 names marked **survivorship-inflated**, pointing at
  `docs/survivorship.md` and at SPY as the row to read instead;
- and **the calibration curve**, which this page is supposed to carry and cannot: across five
  years the swept `confidence` column holds exactly two values because the entry engine
  refuses LOW outright, so the end of the scale the question is most about was never traded.
  Printed as a hole with its blocker, because a chart that is silently absent reads as a
  chart nobody needed.

## Choices worth defending

- **One axis, never two.** The five equity curves are all in dollars from the same starting
  cash, so they share a scale. A second y-scale would invent a relationship the data does not
  contain; the drawdown is a different unit and gets its own panel, sharing the x range.
- **Hover is `<title>`, not a script.** A native tooltip needs no JavaScript, survives being
  opened from `file://` years from now, and keyboard users reach the same text. No value is
  reachable **only** by hover: every chart has a table beside it. That is also what satisfies
  the relief rule — three of the five series colours sit below 3:1 on the light surface.
- **One colour for the refusal bars.** A ramp there would double-encode bar length as hue.
  The year bars are the only diverging pair (up blue, down red) because a year's sign is the
  whole point; the status colours are left alone so they never impersonate a series.
- **Whole days, not trades, in the Monte Carlo chart** — and the trade-level band printed
  beside it, so the cost of assuming independence is measured rather than argued about.
- **Every closed position, not a sample.** 3,006 rows is 550 KB and the table is the record.

The palette is the validated default from the data-viz reference, used unchanged; the five
slots were re-run through its validator in both modes before shipping (all checks pass; the
light-mode contrast warning is the documented relief case, answered by the tables).

## What it is not

- **In-sample only.** The holdout is sealed and nothing on the page was read from it.
- **Not a measurement of anything new.** Every number on it was already produced by phase 7;
  this task made them legible, not truer. No new trial, so the ledger stays at 302.
- **Not yet the full phase-7 story**: the calibration curve is missing for the reason above,
  and it is the one section that will change when the confidence calibration is finally done.

## Running it

```
cd ~/trading-ai && .venv/bin/python reports/backtest_report.py
```

It reads the cached sweep and the cached bars, needs **no network**, and takes a few minutes
— most of it loading the bars for 31 symbols to mark open positions. `--out PATH` chooses
where the file goes; `--equity` and `--no-liquidity` mirror `analysis/portfolio.py`.
