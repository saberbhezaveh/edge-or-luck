# Retail forex: the market with no price of its own

Task `p8b`, 14 November 2026. It stood on the plan as "waiting for demand"
and Saber overruled that: he decides what the demand is, and the demand is to
be made rather than waited for.

## What was read before anything was written

Four regulator pages, and the sentences below are quoted from them rather than
remembered:

* "there is no exchange or central clearinghouse" and "there is no central
  marketplace in the retail off-exchange forex market" — SEC/investor.gov,
  investor bulletin on forex.
* "you are trading only against your dealer" and "When you buy, your dealer is
  the seller; when you sell, your dealer is the buyer" — CFTC, *Eight Things
  You Should Know Before Trading Forex*.
* "Some dealers charge a per-trade commission, while others charge a mark-up by
  widening the spread", and "some dealers may charge both a commission and a
  mark-up" — SEC.
* a dealer "may not provide the best price available in the market" — SEC.

**And one thing the pages do NOT say**, which was going to be written before
they were read: that a dealer's price cannot be verified. The CFTC says the
opposite — "Compare prices with third-party sources to verify you are seeing
legitimate market price movements and levels". So the sheet says the narrower,
sourced thing: the price came from the dealer who was the counterparty, it may
not have been the best available, and *nothing in this report checks it*.

**And one the pages do not cover at all**: overnight financing. None of the
four documents a rollover, swap or carry convention; the nearest is a generic
"all credits, financing charges, fees, and other expenses". So no rate of ours
exists for it, and that decided the model.

## What the model charges

| part | where it comes from |
| --- | --- |
| spread | the submitter, **in the units of the price** |
| commission | their own file |
| financing | their own file, and only if the position was held past a day |

**The spread is not in pips.** A pip is the last decimal place a platform shows
for a pair — the submitter's platform's convention, not a fact this engine may
assert. The regulator pages define none, and a model assuming 0.0001 would be
out by a hundred on a yen pair. The page asks for the same units as the price
and explains the relation in the submitter's own terms.

**A position held overnight must carry its financing or it is not priced.**
The same `funding` column a crypto perpetual uses: one column, two markets.
Signed, because a carry trade really is paid to hold, and the cost interface
has allowed a negative part since the first real crypto records were read.

**An intraday trade needs none**, and the sheet says so rather than leaving the
reader to wonder what was charged.

## Three things declared on the sheet

The structure (no exchange, no clearing house, the dealer as counterparty),
both legs crossing the spread, and this:

> The size column was read exactly as your file wrote it, whether that is lots
> or units of the base currency.

That is the honest answer to a real ambiguity — an export writes 0.10 meaning a
tenth of a lot, or 10,000 meaning units, and nothing in the file says which. It
does not have to: every number this report prints is a ratio and the size is on
both sides of it, so a size in lots rather than units cancels. There is a test
that computes the cost per unit of notional both ways and asserts they are the
same number.

## The window, and the contract that caught me

The first version of this model covered every date, on the argument that it
publishes no rate at all. `engine/cost_contract.py` refused it: "a model that
covers every date has no dated rates". **The contract was right.** This model
publishes no number, but it does publish the market's STRUCTURE, and that was
read from bulletins — the oldest dated 20 July 2011. A record from before them
is refused rather than priced on a market nobody here looked at.

## What this does NOT do

* It does not check a price against anything. The submitter can, and the sheet
  tells them how.
* It does not know what a lot is, and does not need to.
* It does not reconstruct financing from any rate, in any direction.
* It says nothing about leverage, margin or stop-outs, which are what the
  regulator pages spend most of their words on and are not costs.

## Correction, 14 November 2026: the sheet contradicted itself

Found by reading the sheet the live page produced, not by a test. C1 printed
the sourced line — retail forex has no exchange and no central clearing house
— and then, eight lines further down, the generic commission sentence every
market shared: "Exchange and regulatory fees were added on top of it". Both
sentences were on the same sheet, and one of them was false.

Neither of the two sentences the shared switch (`CostModel.adds_its_own_fees`)
chooses between was available here. Nothing of ours goes on top of the
dealer's commission, so the "added on top" sentence was wrong — but the other
one says nothing of ours was added at all, and the declared spread IS charged,
so it was wrong too. The market now writes the line itself
(`CostModel.about_the_commission`), and what it says is the thing that is
true: every figure in the cost came from the submitter — the spread they gave,
their dealer's commission, the financing their file carried — and if the
dealer charged something none of those carry, the figure is too low and the
sheet is wrong in their favour.

The two tests are named after the bug. The lesson is the one the ritual
exists for: the contradiction was in no single function, so no unit test was
ever going to see it. It was visible on the finished sheet in one reading.
