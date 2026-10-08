# A smaller universe: measure its spread before deciding anything

Phase 8, task 4. Our only **structural** advantage is being invisible, and it is worth
nothing in the thirty-one most traded names on earth, where size is no barrier to anyone.
The question is whether a thinner arena is **payable** — and the plan's own instruction is
that if it is not, that is the answer and no strategy gets written for it.

    python data/arena_sample.py --draws 1500        # needs the network: run on the Mac
    python data/arena_sample.py --read <parquet>    # describe a measurement already taken

## The paper arithmetic, and it decides more than I expected

**The tick floor is set by PRICE, not by liquidity.** A penny crossed on a $5 share is 20
basis points however deep the book is. That is arithmetic, not a measurement:

| share price | one tick | minimum possible spread |
|---|---|---|
| $5 (our `min_price`) | $0.01 | **20.0 bps** |
| $10 | $0.01 | 10.0 bps |
| $20 | $0.01 | 5.0 bps |
| $50 | $0.01 | 2.0 bps |
| $200 | $0.01 | 0.5 bps |

Our measured round trip today is **1.78 bps**. So our own `min_price = 5.0` admits names
whose spread cannot be better than **eleven times** what we pay now, before any question of
depth, volume or impact.

**And what that costs depends almost entirely on the holding horizon**, which is why this
task comes after task 2 and not before it. Task 2 measured the two stop geometries: a 5Min
level puts the stop 36 bps from the entry at the median, a 1D level 921 bps.

| round trip | cost in R, 5Min stop | cost in R, 1D stop |
|---|---|---|
| 1.78 bps (us today) | 0.049 | 0.0019 |
| 5 bps | 0.139 | 0.0054 |
| 10 bps | 0.278 | 0.0109 |
| 20 bps | **0.556** | 0.0217 |
| 50 bps | 1.389 | 0.0543 |

Against which: task 1 put the daily lever's required correlation at 0.060, and
0.060 × 807 bps (the standard deviation of a 20-session move) = **48.4 bps of gross edge**,
which on a 921 bps stop is **0.0526 R**.

**So the two boundaries are known before any download:**

- **At the two-hour horizon, a thinner universe is unpayable by arithmetic.** A 5 bps name
  costs 0.139 R per round trip, which is nearly four times the whole gross R interval we have
  ever measured ([−0.019, +0.037]). There is no band below us that works at 36 bps of stop.
- **At the daily horizon the break-even round trip is about 48 bps**, because that is where
  the cost equals the entire required edge. Anything near it is pointless; a tenth of it —
  about **4.8 bps** — is the most a cost should be allowed to take, and the price that keeps
  the tick floor under 4.8 bps is **$21**.

That last number is the useful one, and it is about the wrong axis from the one our config
screens on: **`min_price = 5.0` should be nearer $20, and `min_dollar_volume = 20M` may be
measuring the wrong thing entirely.** Both are currently labelled as written from principle
rather than measured, and this task is where that gets settled.

## What the download is still for

The tick floor is a **floor**. A thin name's real spread can sit far above it, and no
arithmetic says how far. So the measurement answers the one question that cannot be derived:
**for names in each band of dollar volume, how far above their own tick floor does the book
actually sit?**

## How the candidates are chosen, and why not by me

A hand-picked basket of thin names would be the purest form of cherry-picking available in
this project, so no name is chosen. The frame is a **random, seeded sample of tradable US
common stocks** from the broker's own asset list, stratified afterwards by **median daily
dollar volume** into bands that straddle our current floor:

    > $500M · $200–500M · $50–200M · $20–50M · $5–20M · < $5M

Our thinnest name trades $212M a day, so the first two bands describe where we already are
and the rest describe where we might go. A few names are measured per band, not a basket per
band: the output is a **curve against size**, not a verdict on one list, and a curve answers
phase 16 as well as this task.

The measurement method is phase 7's, unchanged: the moment is drawn **uniformly inside** a
randomly chosen RTH 5Min bar, and the basis points come from the quote's **own midpoint**,
never from a bar price. One documented difference, and it is the whole point of the task:
phase 7 drew its sample from our own filled signals because "the cost that matters is the one
paid where the rules actually fire". There are no signals in a universe we do not trade, so
this draws a **grid** — which that same docstring says "would measure the universe". Measuring
the universe is exactly what is wanted here.

Two biases, stated rather than discovered later. The asset list is **today's**, so a name that
delisted is absent: the sample is of survivors and its spreads are therefore **optimistic**.
And the broker's tradable list contains trusts, ADRs and shells as well as operating
companies; they are part of the real arena and are kept, with the composition of each band
printed so the reader can see what is in it.

## Pre-registered, before the module existed

**P1 — the tick floor binds.** Every measured spread is at or above 10000 × tick ÷ mid, and
for most names under $20 the measured median sits within 20% of that floor. *Falsified by
spreads below the floor (which would be a data error) or by cheap names quoting far wider
than the floor, which would mean depth matters more than the tick even at $5.*

**P2 — no band below our current universe is payable at the two-hour horizon.** Every band's
median cost exceeds **0.10 R** on a 36 bps stop. *Falsified by any band under 0.10 R.*

**P3 — at the daily horizon, bands down to $20M a day stay payable**, meaning a median round
trip under 48 bps. *Falsified if the $20–50M band's median round trip exceeds 48 bps, which
would put the boundary above our own config floor.*

**P4 — the median round trip rises monotonically as the band gets thinner.** *Falsified by any
inversion between adjacent bands with enough names to compare.*

**P5 — price explains the spread better than dollar volume does.** This is the prediction
that matters, because it says our config screens on the wrong axis. Specifically: in
log(bps) against log(price) and log(dollar volume), **price carries the larger standardised
coefficient**, and its coefficient is near −1, which is the tick floor's own signature.
*Falsified if volume carries the larger one — in which case `min_dollar_volume` is the right
screen after all and `min_price` is a side issue.*

## The verdict this task is allowed to reach

An explicit yes or no on whether a thinner arena is payable, **per horizon**, with the
boundary named in dollars of daily volume and in dollars of share price. If the answer is no,
that is the answer and no strategy is written for that arena — and the honest reading of the
arithmetic above is that the answer is **no at two hours and conditional at a day**, which
makes this a question about the *price* screen rather than about the *volume* screen.

Nothing here changes the live universe. `[history].symbols` is not touched by this task.

## Runs 1 and 2, and why neither of them answers the question

Written after run 2 and before run 3, so the record is not assembled once the answer is
known.

**Run 1 (24 names) measured its own sampling flaw.** Alpaca's `us_equity` class holds ETFs,
warrants, rights, units and preferreds, and the filter kept every one of them, so the two
thinnest bands came back mostly funds. That matters because of one asymmetry: **a thin
fund's spread is held tight by arbitrage against its basket, and a thin stock's is held
tight by nothing.** Split by hand, the names under $20M a day gave 51.70 bps for stocks
against 14.67 for funds — three and a half times — so the pooled band median described
neither instrument. P4 failed (the $500M band came back worse than the $200M one, because
the tick floor binds on cheap high-volume names) and P5 failed as stated, with volume
carrying −0.548 standardised against price's −0.179.

**Run 2 (36 names) was built to fix exactly that, and did not.** The frame was typed
correctly — 331 funds, 227 stocks, 42 preferreds of 600 candidates — and then every one of
the 36 measured names came back labelled `stock`, EFA, SQQQ, XPP, VLUE, CGMU, BSCV, FLKR
and IMTB among them. `liquidity()` builds its rows from the bar dict's keys, so the `kind`
column never crossed into the readings, and `main()` never joined it back. Nothing raised,
because three separate places had a default ready: `to_measure` grouped on band alone,
`grid_legs` wrote `getattr(name, "kind", STOCK)`, and `per_name` read `if "kind" in part`.

Each of those turned an absent fact into a plausible word, which is the lesson worth more
than the run: **the missing merge was survivable.** The sample is wrong as well as the
labels, so this is not a relabelling job — six names per band pooled is not six per band
per kind, and with funds three in five of the frame a pooled draw comes back mostly funds
again. Run 2's band medians (500M 5.88 bps, 200M 15.11, 50M 9.41, 20M 5.27, 5M 22.48,
0M 76.14) are **run 1's pooling flaw wearing the word "stock"**, and no verdict is taken
from them.

Fixed in `58aedaf`: `typed()` joins the kind and raises for any name it cannot type, all
three defaults are gone, a single-kind result now warns loudly, and the report prints each
name's text beside its kind so a misclassification is visible rather than averaged.

**What survives both runs, because it is a property of price and not of instrument type:**

- The tick floor binds *exactly* — within 3% — on 9 of run 2's 36 names: EFA, SQQQ, KDP,
  MAT, CGMU, GNTX, SHC, KOS, BSCV. These names are not paying for depth. They are paying
  for the smallest increment the exchange allows.
- **KOS at $2.26 quotes 44.15 bps from the penny alone**, against the 48.4 bps break-even
  where cost equals task 1's whole required edge. Nothing about that name's book is thin;
  it is simply cheap.
- The thinnest names do not reliably *have* a quote at a random moment: AVLN returned 7
  usable quotes of 20 asked for, PLUT 6, HTCR 11, SMTI 17. A name that cannot be quoted at
  a uniformly drawn moment inside the session cannot be traded at one either, and that is a
  cost the spread does not show.
- P5 failed again as stated, label-free: volume −0.678 standardised against price −0.155.
  The framing was the wrong shape, and that is my fault rather than the data's — **price
  sets a floor and volume drives how far above it the book sits.** Asking which "explains
  more" forces a comparison between a floor and a driver. Run 3 reports both, and the
  question it answers is the one the config actually turns on: *where is the boundary*, in
  dollars of volume and in dollars of price, per horizon.

Trials: run 1 counted 2, run 2 counted 1 (P5 alone, the only label-free claim in it).
Cumulative 334, Šidák bar 3.79.

## Run 3: the measurement, and the answer

77 names, 1,540 quotes in 405 seconds, seed 11. 600 candidates drawn at random,
572 with usable daily bars, composition of the banded frame `{'fund': 322,
'stock': 217, 'preferred': 33}` — so the draw was per band **and** per kind, which is
what runs 1 and 2 both failed to be. 1,401 of the 1,540 quotes were usable (9.0% were
not; see the limits below, because that number is itself a finding).

The frame is **not comparable name-for-name with run 2's**. Widening `FUND_WORDS` changed
which rows `eligible()` keeps — a five-letter symbol ending in W/R/U whose name says
"ProShares" is now a fund rather than a dropped warrant — and a seeded sample of a
list whose length changed is a different sample. Run 2's draw was invalid anyway.

### Eight names were relabelled after the run, and the printed name column is why

The name text was printed beside each kind precisely so a provisional classifier could be
caught, and it caught itself three ways:

| names | the text | read as | is actually |
|---|---|---|---|
| BHP, SE, FUTU | "… **American Depositary** Shares" | preferred | **stock** — an ADR is a foreign company's common stock in a US wrapper, and `"depositary"` caught all three |
| PGX, PFFD, FPFD | "Invesco **Preferred** ETF", etc. | preferred | **fund** — `PREFERRED_WORDS` was tested *before* `FUND_WORDS`, so every preferred-stock ETF read as preferred stock |
| LOGI, SKK | "… Ordinary **Shares**" | fund | **stock** — `" shares"` matched "Ordinary Shares", and both are operating companies |

The measurements are per name and the labels do not touch them, so this is a regrouping of
the same 77 readings, not a re-measurement. It is **not** a one-way improvement: it widened
the stock/fund gap at $50M (4.8× → 5.2×) and at $0M (8.2× → 12.9×) and **narrowed** it at
$20M (2.5× → 2.2×). The cost is that the relabelled cells no longer hold six names each —
they hold 5 to 8 — so the design is "the same 77 names, regrouped", not a balanced draw.
All three faults are fixed in the classifier with tests.

### The split is real, and it is the largest effect in this task

Median round trip, basis points, relabelled:

| band $M/day | fund | stock | stock ÷ fund |
|---|---|---|---|
| $500M+ | 1.56 | 6.10 | **3.9×** |
| $200M+ | 0.71 | 5.34 | **7.6×** |
| $50M+ | 2.47 | 12.89 | **5.2×** |
| $20M+ | 9.07 | 20.08 | **2.2×** |
| $5M+ | 9.05 | 45.23 | **5.0×** |
| $0M+ | 12.59 | 162.27 | **12.9×** |

**Six bands out of six, the same direction, 2.2× to 12.9×.** A thin fund's spread is held
tight by arbitrage against its basket; a thin stock's is held tight by nothing. Pooling them
was the first run's flaw and the second run's accident, and the size of the effect is why
neither of those runs could answer anything.

The five genuine preferreds — all under $3M a day — median **50.32 bps**, which is above
break-even. Real preferred stock at that size is not payable either.

### The verdict

**At two hours: NO, everywhere, by arithmetic.** Not one band of one instrument comes near.
The cheapest cell in the whole sample, funds at $200M+ a day, costs **0.020 R** on the 36 bps
stop task 2 measured, against a total gross R interval for this project of [−0.019, +0.037].
Every band *below* our own $20M floor costs more than 0.10 R in every instrument.

**At a day: break-even is cleared down to $5M a day and fails at $0M.** Stocks at $5M a day
cost 45.23 bps against the 48.4 bps break-even — 93.5% of the entire required edge, which is
clearing the bar by having nothing left. At $0M, stocks cost 162.27 bps, **3.4× the whole
required edge**.

**Affordable — a tenth of the edge, 4.8 bps — is reached by no stock band at any volume.**
Not at $20M, not at $50M, not at $500M+ a day. The best stock cell in the sample, $200M+/day,
costs 5.34 bps, or 11.0% of everything the strategy would need to earn.

**The boundary, named as the task required:**

- **In dollars of daily volume:** for stocks, break-even is crossed between **$5M and $0M** a
  day. Affordability is crossed **nowhere in the sample** — it is above $500M a day. For
  funds, affordable down to **$50M** a day and break-even throughout.
- **In dollars of share price,** on the penny increment in force: **$2.07** to clear
  break-even on the tick alone, **$20.66** to keep the tick floor inside a tenth of the edge.
  Our `[risk.liquidity].min_price = 5.0` admits names whose penny alone is 20 bps, 41% of the
  required edge, before depth is asked about.

**So: no. A thinner arena is not payable, at either horizon, and no strategy is written for
one.** The sharpest form of the answer is not about thin names at all — it is that *even the
most liquid single stocks in a 600-name random sample cost 11–13% of the entire required
edge.* The cost problem is not at the thin end of the universe. It is everywhere, and the
thin end is merely where it becomes arithmetic.

### The predictions, scored

**P1 — FAILED, in its second half.** The first half holds exactly: **0 of 77** spreads sit
below their own floor, and 22 of 77 sit at it within 5%. The second half said "for most names
under $20 the measured median sits within 20% of that floor", and it is **9 of 21 (43%)** —
"most" needs more than half. Its own falsification clause names the right conclusion: *"cheap
names quoting far wider than the floor … would mean depth matters more than the tick even at
$5"*, and that is what the data says. PIII at $10.34 quotes **31.8×** its floor, SKK at $4.26
**22.0×**, LEE at $8.10 **12.6×**.

**P2 — FAILED as written, held as intended, and the gap between those two is my fault.** The
headline said "no band *below our current universe*" and the falsification line said "any band
under 0.10 R". Three cells come in under 0.10 R — funds at $500M (0.043), $200M (0.020) and
$50M (0.069) a day — every one of them **at or above** our own $20M floor, so none of them is
"below our current universe". Every band genuinely below it exceeds 0.10 R in every instrument.
This is the **fourth task running** in which my prediction's wording was looser than my own
code: P3 in `docs/resting.md` conflated two gaps in one sentence, P5 here compared a floor with
a driver, run 2's framing survived a bug it should have caught, and now P2 falsifies itself on a
clause its own headline contradicts. The pattern is not bad luck. It is that I write the
sentence after I know what the code will do and before I know what the data will say, and that
is exactly the moment to be most literal.

**P3 — HELD.** The $20–50M band's median round trip is 12.89 bps for stocks and 2.47 for funds,
and at $20M itself 20.08 and 9.07 — all under 48 bps. Break-even survives down to our own
config floor. Affordability does not.

**P4 — FAILED, again, in the same place.** Stocks invert once ($500M 6.10 → $200M 5.34), funds
twice ($500M → $200M and $20M 9.07 → $5M 9.05). The reason is visible in the table: the top
band holds expensive names whose books are many pennies wide — GS at $904 quotes 8.38 bps,
MTD at $1,346 quotes 16.18 — while the $200M band happens to hold cheap tick-bound ones, TFC
at 1.03× its floor and HL at 1.01×. Dollar volume at the top is driven by price × shares, and
price pushes basis points down while a many-penny book pushes them up. Above about $200M a day
the band ordering stops carrying information.

**P5 — FAILED, decisively, and in the same direction for the third time.** Over 77 names,
log dollar volume carries **−0.848** standardised against log price's **−0.146** — 5.8 times
the weight. And the tick floor's own signature is absent: price's coefficient is **−0.113 per
log unit**, nowhere near the −1 the prediction named. P5's falsification clause says what to
conclude: *"`min_dollar_volume` is the right screen after all and `min_price` is a side issue."*

### So the task's own thesis was wrong

The section above this one says the honest reading "makes this a question about the *price*
screen rather than about the *volume* screen". **Measured, it is the other way round.** Price
sets a floor, it binds on 22 of 77 names, and for those names the cost is exactly tick ÷ price
— but away from the floor depth dominates, and across the sample volume carries nearly six
times the weight. `min_dollar_volume = 20M` is on the dominant axis and sits just above where
the stock median goes 20 → 45 → 162. `min_price = 5.0` is still too low as arithmetic, and
raising it toward $20 is a change that can only reduce cost — but it is a floor condition, not
the thing that was driving the spread, and I predicted the reverse twice.

### One fact about the outside world that this run corrected

`[backtest.costs.tick].half_penny_from` said **2025-11-03**. Checked on the SEC's own pages on
2026-10-08: the amended Rule 612 half-penny increment was adopted in September 2024 for the
first business day of November 2025, and the SEC then granted temporary exemptive relief
moving compliance to **the first business day of November 2026**. So the penny is still the
increment, and this project believed otherwise for eleven months of simulated dates.

What it cost, measured rather than estimated:

- `describe()`'s `ticks_wide` divided every 2026 quote by half a penny, so **every "ticks"
  figure printed for 2026 data was double**. EEM's "2.0 ticks" is one penny.
- `per_name` was passing **no date** to `tick_floor` while `describe` passed one, so a single
  printed table compared one spread against two different floors — the reason run 3's output
  shows "2.0 ticks" and "1.00× floor" on the same row. That is the **sixth** bug in the
  stamp-versus-date family.
- Two tests asserted the bug outright, one of them with the comment *"a penny, in half-pennies,
  in 2026"*.
- On the headline net figure it is worth **+0.000072 R**: net R over the 17,734 swept fills
  moves from −0.044437 to −0.044509. **No reported result changes.** 35.3% of those fills sit
  at the tick floor, but only 3.5% fall in the window where the date mattered.
- Correcting it newly rejects **0 of 8,049** stored quotes as implausible, so the change is free.
- And `tick_floor`'s docstring claimed the undated penny was "the looser of the two, so an
  unknown date cannot make a spread look impossible". That is backwards: `implausible` flags a
  spread *below* the floor, so the penny is the **stricter** answer. Left strict, because no
  caller relies on it, and recorded rather than quietly changed.

When the half-penny does arrive in November 2026, the affordability price boundary halves from
$20.66 to **$10.33** — but only for names the exchange designates, and designation goes to
names whose average spread is already $0.015 or less, which is the opposite of a thin one.

### What this does not establish

- **Six names per cell, and five to eight after relabelling. This is a shape, not a
  distribution.** The medians carry no standard error and none is claimed for them.
- `required_edge_bps = 48.4` is derived from task 1, and `affordable_share = 0.1` is **a
  choice I made**, not a measurement. The verdicts move if either moves.
- The asset list is **today's**, so delisted names are absent and every spread here is
  optimistic.
- **19 of 77 names could not be quoted at every moment drawn** — 9.0% of quotes came back
  unusable, and the losses are concentrated where the question lives: EFSCP 3 of 20, SKDD 4,
  SPCQ 6, STDN 6, WHR.PRA 9, SKK 10, QBKV/PIII/LEE 11. A name that has no quote at a
  uniformly drawn moment inside the session cannot be traded at one either. **That is a cost
  the spread does not show, and this task does not measure it.**
- Nothing here changes the live universe. `[history].symbols` is untouched.
