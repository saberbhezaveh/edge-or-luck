# Survivorship bias: what was asked, what the vendor can do, and the bound we can get

> **RESULT, 2026-10-05.** The plan's criterion -- that stocks removed from the index
> are in the history too -- **cannot be met with our data vendor**, for a reason that is written down below
> with its source. So the task was amended rather than worked around: instead of removing
> the bias, we **bound** it, using the fact that fifteen of the thirty-one in-sample
> symbols are index products and an index product has no survivorship bias at all.
>
> **The bound says survivorship is not what is holding this result up.** The bias-free
> half carries gross R **+0.0098** (two-way t +0.45) and the bias-prone half **+0.0087**
> (t +0.75) — the same near-zero number. The difference, single name minus index product,
> is **−0.0011 R**, two-way t **−0.06**, 95% **[−0.0395, +0.0372]**, against a Šidák bar
> of **3.76** at 302 trials: far below it. If anything the survivable half is *lower*,
> which is the opposite of what the bias produces.
>
> **The bound is not tight and it is not an estimate.** ±0.04 R is wider than the whole
> effect we are arguing about, and the two halves differ in volatility, spread, dispersion
> and gap frequency as well as in survivorship. It is an upper bound on survivorship
> **plus everything else that separates an ETF from a single name**. What it rules out is a
> large one-directional bias, not a small one.

## What the plan asked for

Membership as of each date, with the names that left the index still in the history, so
that a strategy measured over 2021–2026 is measured on the names that *were* there and not
only on the ones still standing in 2026. That is the correct fix. Our universe was chosen
on **2026-09-28** precisely because those thirty-one names are large and liquid *now*; a
name that was large in 2021 and then collapsed, was acquired, or dropped out of its index
is absent from our results **and** from our benchmark basket.

## Why it cannot be done here — the vendor, not the code

Two separate things are needed: point-in-time **membership**, and point-in-time **prices
for the dead names**. The first is free. The second is what we do not have.

- **Membership is available.** Public, free, point-in-time S&P 500 constituent lists go
  back to 1996 — `fja05680/sp500` and `hanshof/sp500_constituents` on GitHub both keep a
  dated changelog of additions and removals. Checked 2026-10-05.
- **Prices for delisted names are not.** Alpaca, our market-data vendor, does not serve
  them. Alpaca staff, on their own forum: *"Unfortunately at the moment we do not have an
  endpoint for historical assets"*. Worse for an automated fix, **a delisted ticker has
  its symbol replaced by a number**, so even where some history survives it cannot be
  requested by the name the membership list knows it by.

So the honest statement of the blocker is: *we can learn who was in the index on any given
day in the past, and we cannot buy their prices.* No amount of work inside this repository
changes that.

### The condition for unparking this

The task becomes doable the day the project has a data source that serves **split- and
dividend-adjusted daily or intraday bars for delisted US tickers, addressable by the
symbol they traded under**. Then the work is:

1. Read a dated membership list into `data/` with its own provenance row.
2. Teach `config.toml`'s `[history.universe]` to be a function of date rather than a fixed
   list, and `data/history.py` to fetch per-date membership.
3. Re-run the sweep and every phase-7 measurement on the widened history, and compare the
   two gross-R numbers directly. **That comparison is the real answer**; the bound below
   is a stand-in for it.

Until then the measurement stands as a bound, labelled as one.

## The bound: an index product is free of the bias

`SPY` holds whatever the index holds. When a member is removed the fund sells it and buys
the replacement, and the fund's own price series carries that event — nothing about SPY's
2021 prices is contingent on which names survived to 2026. The same is true of every other
index product in the universe. Fifteen of the thirty-one in-sample symbols are index
products and sixteen are single names, which is nearly an even split, so the universe
contains its own control and no new data is needed to use it.

`config.toml` now records which is which, under `[history.universe]`, with the date the
universe was chosen. `analysis/survivorship.py` reads that list; the split is a recorded
fact about the universe, not a judgement made at measurement time.

### Method

The two halves are compared with the **same two-way clustered estimator** used everywhere
else in this project — `V(symbol) + V(day) − V(both)`, plus the unweighted mean of
per-symbol means as a second bar — so the number is comparable to every other t in the
ledger. The difference between the halves is obtained with the difference-as-a-mean trick:
build `z_i = r_i × (1[prone]/p − 1[free]/(1−p))` and run the same `cluster_test` on `z`, so
the difference inherits the clustering rather than being compared by eye.

The comparison is on **gross R**, not net. Net would be worse than confounded: the cost
model charges a measured per-symbol spread, SPY pays 0.22 bps and LIN pays 6.35, so a net
comparison between ETFs and single names would mostly be measuring our own cost table.

### What came out, in-sample only, seal intact

| half | gross R | two-way t | per-symbol t | n |
|---|---|---|---|---|
| index product (free of the bias) | +0.0098 | +0.45 | +0.39 | 8,951 |
| single name (prone to it) | +0.0087 | +0.75 | +0.98 | 8,783 |
| **difference (prone − free)** | **−0.0011** | **−0.06** | **+0.17** | — |

95% interval on the difference **[−0.0395, +0.0372]**; Šidák bar **3.76** at **302**
cumulative trials; **below the bar**, and below the expected-best-by-luck floor of **2.90**
as well — the largest |t| anywhere in this measurement is 1.27, and a search of this size
expects to turn up 2.90 on pure noise. The
mirror control, which has caught beta masquerading as skill twice in this project, says
nothing either way here: LONG −0.0193 (t −0.73), SHORT +0.0493 (t +1.27), the two sides
disagreeing in sign with both intervals covering zero.

### How to read that

Survivorship bias inflates results on the bias-prone half. Here the bias-prone half is
*marginally lower*, and the bias-free half gives the same near-zero gross R as the whole
sample. The result we have — gross R indistinguishable from zero, net R negative because
the spread eats it — is **not an artefact of having chosen the survivors**. It is what the
rules do on names that cannot have been chosen that way.

That is a negative finding about a possible explanation for a negative finding, which is
the least exciting kind of result there is, and it is still worth having written down: it
closes off the one reading under which the strategy secretly works and only looks dead
because the universe was picked in 2026.

## What this does not prove

- **Not an estimate of survivorship.** Upper bound on survivorship plus volatility,
  spread, dispersion, gap frequency, dividend behaviour, and every other way an ETF
  differs from a single stock.
- **Not tight.** ±0.04 R on the difference is wider than the +0.0093 whole-sample gross R
  the project is arguing about. A bias of 0.03 R would sit comfortably inside this
  interval.
- **Not a statement about the benchmark basket.** The equal-weighted 31-name row in
  `analysis/benchmarks.py` is still built from the 2026 universe and is still
  survivorship-inflated. It is the row that prompted this task. The SPY row is not, which
  is why the like-for-like benchmark comparison uses SPY.
- **Nothing was read from the sealed window.** `load()` withholds the held-out symbols and
  the date window by default and this measurement did not open them; `openings: 0`.

## Files

- `analysis/survivorship.py` — the bound, and `main()` prints the table above.
- `tests/test_survivorship.py` — the labelling, the difference trick, the bar, and the
  direction of the sign.
- `config.toml` `[history.universe]` — `chosen_on` and `index_products`.
- `docs/trials-ledger.md` — this measurement is recorded there as **5 trials**: the two
  half-means, the difference, and the difference again on each side of the mirror. Each of
  those is a t that would have been reported as a finding had it come out large, so each is
  counted. Say so if that accounting is wrong.

Run it with:

```
cd ~/trading-ai && .venv/bin/python analysis/survivorship.py
```

It reads the cached sweep from disk, needs no network, and writes nothing.
