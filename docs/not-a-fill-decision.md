# A dividend is not a trade

Task `p5m`, 14 November 2026. `docs/number-format-decision.md` ended by naming
this as unfinished. Measuring it showed it was not a rough edge but a wall.

## What a real export is

A transactions export is an account's business, not a list of trades. Charles
Schwab's — the US stock file, and US stocks are the market the page offers
first — has `Qualified Dividend`, `MoneyLink Transfer`, `Reinvest Shares`,
interest and fee rows in among the buys and the sells. So does every other
broker's transactions file.

One of those rows refused the whole file. And the sentences were worse than the
refusal:

    row 3: the side is 'Qualified Dividend', and we could not tell whether that
    is a buy or a sell. Write buy or sell
    row 3: the price is empty
    row 3: the size is empty

Three of those, per row, telling somebody to write `buy` on a dividend.

## The rule, and why it is not a word list

A word list — Dividend, Transfer, Interest, Journal, Reinvest, Split — would
have to be complete, and it cannot be: it would need every word every broker
in every country uses, and the first one it missed would refuse a file again.
It would also be a list of our guesses about what a word means.

The rule needs none of that. **An execution has a price and a size.** A row
with neither is not an execution, whatever it is called, and that is a fact
about the row rather than an opinion about the word. A dividend has an amount
and no price. A transfer has neither a price nor a symbol. They are left out.

Half a fill is a different thing: a row with a price and no size, or a size
and no price, *looks* like an execution and is broken, and it stays a problem
with a sentence that says which half is missing.

## Left out, never dropped quietly

The rows that are not executions are counted, and the count is on the sheet:

> 2 rows in this file had neither a price nor a size. A dividend, a transfer,
> an interest line or a fee in among the fills is not an execution, so they
> were left out: nothing was measured from them, and they do not count toward
> the trades on this sheet.

This is the same arrangement as the rows a broker's own status column marks
cancelled, which has been there since `p5e`. The reason it has to be a
disclosure and not a silent skip: **the trade count sets the bar this record is
measured against.** A row this report decided to ignore is a row its submitter
is entitled to know about, and a count on the sheet is how they check it
against their own file.

## The word we cannot place

`Reinvest Shares` has a price and a size, so the rule above does not touch it.
It is an acquisition rather than a trade somebody chose, and we cannot tell
from the file which it was — so the file is refused, and the submitter decides.
What changed is the refusal: it used to be one sentence per row, so forty
reinvestment rows meant forty identical sentences. It is now one sentence per
distinct word, with the number of rows it covers:

> 2 rows in this file say the side is 'Reinvest Shares', and we cannot tell
> whether that is a buy or a sell. Those rows have a price and a size, so they
> are not obviously something other than a trade either, and guessing the
> direction would reverse every one of them if we guessed wrong. Leave only
> the rows that bought or sold, or export a report that says buy and sell.

The alternative is to ask, the way the column mapping and the date order are
asked: list each unplaceable word and let the submitter mark it buy, sell or
not a trade. That is the better answer and it is not in this task. It needs a
control that does not exist yet, and nobody has hit this wall in a real file —
`p5i` is what would show which words actually turn up. Refusing is the honest
holding position: it never reverses a trade and it never invents one.

`bid` and `ask` are untouched and stay per-row: those are not unknown words,
they are words that mean opposite things on different platforms, and that
sentence says so.

## What this does NOT fix

**It does not make a Schwab Transactions file measurable.** That file's `Date`
column has no time of day, and two fills on one date cannot be put in an order
— `p5k` wrote that down and the page says it. This task removes the wall in
front of that wall: the file is now read, its non-trade rows are counted, and
the refusal the submitter is left with is the one true thing remaining about it.

**The time column still has to be pointed at by hand.** The lookup will not
claim a date-only column as a fill's stamp, deliberately, so a submitter maps
`at` to `Date` on the mapping screen. That is a click in a step they were
already in.

**A row that is not a trade but does carry a price and a size is still read as
one** when its direction word is a buy or a sell: a reinvestment that a broker
labels `Buy`, a transfer in kind, an assignment. Nothing in the file separates
those from a trade, and no rule here pretends to.

Nothing here was measured on a file from a real submitter, because there has
never been one.
