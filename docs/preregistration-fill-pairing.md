# Pre-registration: how fills become closed positions

**Written before the code that will do it. Task `p2f`.** 2026-10-13.

## The problem

Three of the four common futures exports give one row per fill, not one per
closed position (`docs/broker-exports-futures.md`). Turning fills into trades is
not parsing. Consider: bought 2 at 5312.25, sold 1 at 5317.00, sold 1 at
5315.00. That is either two trades of +4.75 and +2.75 points, or one of +3.75,
depending on a rule — and which rule is used changes the number of trades, the
spread between them, the clustered standard error and therefore the verdict.
The **total** profit is identical under every rule, which is exactly why this
looks harmless and is not.

A choice made after seeing a record's verdict would be a search over rules.

## The quantity

The clustered t-statistic of a submitted record, computed from closed positions
formed by the matching rule below.

## The chosen rule

**First in, first out. Always, with no option.**

Reason, fixed in advance: it is not our convention. Interactive Brokers'
documentation states plainly that **"FIFO is always used for futures, options on
futures and cryptocurrencies"** — for equities a trader may elect LIFO or
specific-lot, but for the markets this task is about, FIFO is not electable. It
is therefore external to us and external to any particular record, and it is
also what the submitter's own broker used when it computed the realized P&L
they have already seen. The same argument that chose 00:00 UTC for the session
boundary chooses FIFO here.

**A partial close makes a closed position of the size that closed**, and leaves
the remainder open. No averaging: averaging would collapse several decisions
into one row and throw away the per-trade structure the whole measurement rests
on.

## The falsification clause

The same record is also paired **last in, first out**.

**If the verdict (pass or fail against the record's own bar) is not the same
under both rules, the sheet reports the record as `pairing-sensitive` and issues
NO grade.**

Rationale, as with the session boundary: if the answer depends on a bookkeeping
choice, there is no answer, and a grade issued under those conditions would be
our artefact rather than a property of the record.

## The second decision, which is the dangerous one

**Positions still open at the end of the file have no exit, so they cannot be
measured, so they are dropped.** That is unavoidable and it is not neutral.

A trader who closes winners and holds losers — the disposition effect, which is
among the most replicated findings in household finance — has their losses
sitting in the open positions that get dropped. **Dropping them flatters exactly
the behaviour the sheet exists to catch.**

So: **the sheet reports the share of traded volume still open at the end of the
file, as a number, always.** And above some share the record is not gradeable,
because beyond that point the measured part is not the record.

**That share is PROVISIONAL at 10% and has not been measured.** The measurement
owed, written now so it cannot be redefined later: on records with a full
history, re-measure the verdict after artificially leaving the last N% of
volume open, and take the share at which the verdict starts to change. Until
then the sheet carries the 10% and the word PROVISIONAL in those words.

## What this does not do

- It does not claim FIFO is economically correct. It claims FIFO was chosen
  before any result was seen, that the brokers in these markets have no other
  option, and that the sheet refuses to grade a record whose verdict rests on
  the choice.
- It does nothing about fills that cross a contract roll — a September contract
  closed and a December one opened is two instruments, and pairing them would
  be wrong. Roots are matched including the expiry code, so a roll cannot be
  paired by accident; a record that is mostly rolls will therefore show a large
  open share and be refused a grade, which is the right outcome and not a good
  experience.
- It says nothing about an export whose rows are not even fills — an order log
  with cancelled and rejected orders in it. Those rows are excluded by the
  broker's own status column, and the count excluded is reported.

Sources: [IBKR lot matching
methods](https://www.ibkrguides.com/traderworkstation/lot-matching-methods.htm)
("FIFO is always used for futures, options on futures and cryptocurrencies",
and FIFO as the baseline default), [IBKR glossary:
FIFO](https://www.interactivebrokers.com/campus/glossary-terms/first-in-first-out-fifo/).
