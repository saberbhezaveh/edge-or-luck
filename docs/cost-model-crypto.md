# Crypto: the cost model, and the table that is not in it

Tasks `p7a` (the model) and `p7b` (the session boundary). Written 25
October 2026.

## Why this market at all

It is the only one where a **real record is obtainable**. `G3` -- the first
stamped sheet for a record somebody actually traded -- is blocked on `p2b`,
which is blocked on a stranger handing over a redacted futures statement,
because nobody here can open a futures account. Crypto venues export fill
histories to anybody who asks for their own.

Second: funding. A perpetual charges the whole notional at every settlement for
as long as the position is open, so unlike a fee it is not bounded by the
trade. That is the clearest case in the whole product of telling somebody
something true that they did not count.

## What the model publishes: nothing

There is no table of rates in `engine/markets/crypto.py`, and that is a
decision.

For CME futures we publish the exchange fee, because CME is one venue with one
schedule anybody can check, and the thing we refuse to invent is the
**broker's** commission. In crypto the venue *is* the broker. The fee is
Binance's or Bybit's or OKX's; it varies by tier, by whether it was paid in the
venue's own token, and by the month. There is no fee here that is independent
of who the submitter traded with, so there is nothing we could publish that
would be true of their fills -- and a table would be stale within a quarter, at
which point `covers()` would start refusing the dates people actually trade on.

So every figure in a crypto cost comes out of the submitter's own export, which
carries it: a futures trade history has a fee on each fill, and funding is a
separate record in the transaction ledger (on Binance, income type
`FUNDING_FEE`). The second file is the one people forget, and the refusal names
it.

## What it refuses

* **Funding, if it is not supplied.** It is not reconstructed. Rebuilding it
  would need the venue's settlement times, its rate at each of them, the mark
  price at each of them, and the exact minutes the position was open. Three of
  those are in no export we have seen, and the convention itself differs by
  venue: OKX settles at 00:00, 08:00 and 16:00 UTC and charges only a position
  open at the mark; Deribit accrues continuously and pays at 08:00 UTC daily.
* **The fee, if it is not supplied.** See above.
* **The spread, if it is not supplied.** Unlike futures there is no exchange
  minimum to fall back on, and charging nothing is the assumption that makes a
  record look best -- the one direction a cost may not be wrong in. A record
  whose submitter cannot say what they crossed comes back unpriced, with C1
  saying so, which is what `p3e` decided happens when we do not know something.
* **Coin-margined (inverse) contracts, by name.** Their position value is size
  DIVIDED by price, so a stop measured in price units is not the multiple of
  risk the rest of the sheet treats it as. One source documents the formula.
  That is not enough to price somebody's record by.

## The one claim it makes about magnitude, and the one it does not

It says the **mechanism**: funding is charged on the notional, every
settlement, for as long as the position is held.

It does not say funding is usually larger than the fees. The plan's own
description said so, and we did not find it measured. The academic source read
for this task -- *Fundamentals of Perpetual Futures* (arXiv 2212.06888,
Bitcoin perpetuals on five venues, January 2020 to December 2022) -- plots
annualised funding but states no average, and nowhere compares funding against
trading fees. So the sheet says the mechanism and not a number nobody measured.

## The criterion that had to be amended

`p7a`'s criterion was: *pass the contract test; the funding rate must match on
a real leveraged position.* The second half assumed a model that COMPUTES
funding from rates. This one does not, for the reasons above, so "match on a
real position" would be true by construction and would test nothing.

What stands in its place: the venue's own worked example, reproduced exactly.
From OKX's funding documentation -- ten BTCUSDT contracts of 0.01 BTC at a mark
of 60,000 USDT is 6,000 USDT of position value, and at a funding rate of 0.1%
the fee is 6 USDT -- and `tests/test_engine_crypto.py` pins that 6 USDT in
gives 6 USDT charged, untouched.

**A real submitted ledger has still not been seen.** That is the same blockage
as `p2b` and `G3`, and it is not closed by this task.

## The day (`p7b`)

Crypto has no session, so the day the clustered error groups by is ours.
`docs/preregistration-day-boundary.md` fixed 00:00 UTC before any code was
written, with 08:00 and 16:00 as the falsification: if the verdict is not the
same under all three, the record is `session boundary`-sensitive and gets no
grade.

`engine/sessions.py` is that document in code, and
`tests/test_session_boundary.py` reads the document and checks the numbers
against it -- which is `p7b`'s criterion, written as a test.

Two things worth saying plainly:

* At the chosen boundary the session is the calendar date, which is exactly
  what the engine did before any of this existed. Nothing changed for a market
  that supplies its own day, and `CostModel.supplies_its_own_day` keeps the
  clause off those sheets entirely.
* **It fires on ordinary records.** The test that proves it is not constructed:
  trades at 23:30, 07:30 and 15:30 on two symbols give one verdict at 00:00 and
  a different one at 08:00. The clause was written before any record was seen
  and it was not written for nothing.

**What it cannot do:** a file's timestamps are naive. An export says 09:35 and
not which zone 09:35 is in. Crypto venues export UTC by default, but a trader
who set the display to their own city gets their own city, and nothing in the
file says which happened. So "00:00 UTC" is really "00:00 as this file is
written", and the sheet says so. The three-boundary clause is what stands in
for the missing fact.

## What is not here

The upload flow. A crypto record cannot yet be submitted through the page:
there is no funding column in the mapping schema, no spread field on the form,
and no market chooser. That is task `p7c`, added for the purpose. A perpetual
submitted as a FILL export is a further gap -- pairing produces closed
positions without the funding ledger joined to them, so funding would be
absent and the record would come back unpriced.

## Sources read

* OKX, *Perpetual funding fee mechanism* -- settlement interval, the formula,
  and that only a position open at assessment is charged.
* Deribit, *Funding Specifications* -- continuous accrual, daily settlement at
  08:00 UTC, the damper and the caps. Read to establish that the convention
  differs by venue, which is why funding is not reconstructed.
* *Fundamentals of Perpetual Futures*, arXiv 2212.06888 -- the magnitude
  question, and the answer that it is not stated there.
* A Binance futures export guide -- that the trade history carries a fee per
  fill and that funding is a separate transaction-ledger record.
