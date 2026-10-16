# Pre-registration: how the sportsbook's margin is taken out

**Written before the code that uses it. Task `pbb`.** 2026-10-16.

## The problem

In every other market this engine covers, the cost has to be modelled. In
betting it is **announced before the bet**: the margin is the gap between the
price offered and a fair price, and it is sitting in the two sides of the
market. That is the one place this product gets an easier job.

But splitting the margin between the two sides is not arithmetic, it is a
choice. At −110 against −110 every method agrees the fair price is even money.
On a long price they do not agree, and **a record built on underdogs is scored
differently by each one**. A method chosen after seeing which flatters a record
would be a search over methods.

## The quantity

The cost charged on one bet:

    cost = stake x (1 - decimal_taken x p_fair)

where `p_fair` is the taken side's probability with the margin removed. At −110
against −110 that is **4.55% of the stake**, which is the figure this industry
calls the vig.

## The chosen method

**Proportional.** `p = q_taken / (q_taken + q_other)` — each side loses the same
**share** of its implied probability.

Reason, fixed in advance: it is the simplest and the most transparent of the
standard methods, it is the baseline in published work on bookmaker margins, and
it cannot produce a probability outside zero and one on any pair of prices. It
is also the only one with no free parameter — nothing in it can be tuned.

**When the two prices carry no margin between them** — they sum to one or less,
which happens when the two sides come from different sportsbooks and is what an
arbitrage is — **nothing is removed and no cost is charged.** Inventing a margin
there would be charging money nobody took.

## The falsification clause

The same record is also priced by the **additive** method, `p = q - (total-1)/2`,
where each side loses the same **number** of probability points. It moves more
of the margin onto the long price, so it is the method that disagrees most
exactly where it matters.

**If the verdict is not the same under both methods, the sheet reports the
record as `devig-sensitive` and issues NO grade.** The machinery for that
already exists: `engine.checks.inspected_two_ways`, the same mechanism that
holds the futures spread and the fill-pairing rule to account.

## A claim of mine that was wrong, and is recorded because it was

Writing this, I said the additive method can push a long price below zero and
that the model therefore has to refuse it. **On a two-way market it cannot.**
Going negative needs `q_long < (q_long + q_other - 1) / 2`, which rearranges to
`q_long < q_other - 1`, and `q_other` is at most one. The guard stays in the
code and a test pins the algebra, because the day a three-way market arrives —
a soccer draw — it can happen, and that is the market where the published
warning about it comes from.

## What this does not do

- **It does not claim the proportional method is right.** It claims the method
  was chosen before any record was scored, that the choice is printed on every
  sheet in the submitter's own words, and that a record whose verdict rests on
  the choice is refused a grade.
- **It says nothing about a price that was never two-sided.** A bet placed at a
  price with no opposing quote recorded cannot be de-vigged at all, and the
  model raises rather than guessing one.
- **It does not address closing line value**, which this industry treats as its
  own leading indicator of skill and which we do not compute. That is recorded
  in `docs/betting-arena-survey.md` as a gap, not solved here.

Sources: [methods for removing a bookmaker's
margin](https://impliedscore.com/bookmaker-margin-removal-methods/) (the
formulas and the warning about the additive method on many-outcome markets),
[Murphy v. NCAA, decided 14 May
2018](https://www.faegredrinker.com/en/insights/publications/2018/5/supreme-court-decides-murphy-v-national-collegiate-athletic-association),
which is where this model's window starts.
