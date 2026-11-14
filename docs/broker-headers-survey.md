# Real brokers' column names, measured against our lookup

Task `p5j`, 14 November 2026. The half of `p5i` that must not wait for a
stranger to turn up.

## Why this exists

`p5h` put an invented example record on the page and `p5g` watched a stranger
press the button and get a sheet. Neither of those says anything about the
hardest step in this product. The example's headers are ours: we chose them, so
of course we recognise them. What nobody had ever tested is a file we have never
seen, with a broker's own column names on it.

## What was measured, and how

Five header sets from real exports, each with its source, in
`analysis/mapping_survey.py`. Every set carries what its own source says each of
our columns is, so the lookup can be caught being WRONG and not merely
incomplete -- a refusal is survivable, a wrong column is not.

| who | what | source |
| --- | --- | --- |
| Interactive Brokers | Activity Flex Query, Trades section | the broker's documentation |
| Interactive Brokers | Trades Confirmation Report | the broker's documentation |
| MetaTrader 4 | statement, closed trades | the platform's documentation |
| MetaTrader 4 | Account History tab | the platform's documentation |
| Charles Schwab | Transactions export | an open-source importer of that file |

Schwab do not publish their column names, so that set comes from the literal
header line in somebody else's parser of the file. That is a weaker level of
evidence and it is labelled as such on the set. No set was written from memory:
a plausible-looking header we invented would make the survey say the opposite of
what it is for.

**The result before anything was changed: one of the five was read with no help
and no model.** The other four were refused.

## What each failure actually was

Three different things, and only one of them was a missing synonym.

**A missing synonym (two of them).** MetaTrader calls the instrument `Item`;
Interactive Brokers' confirmation report writes one combined stamp called
`Trade Date/Time`. Both are now in the lookup, each with its source in a comment
beside it.

**A wrong question (Schwab).** Its Transactions file has one row per execution:
`Action` holds Buy or Sell, there is one price and one quantity. Our `shape()`
called it unreadable because it looks for either an entry/exit pair or one of a
short list of fill-ish header names, and this file has neither. It is now read
as what it is: a file that answers every question the fill schema asks is a fill
export, whatever its headers are called. The round-trip shape is still tested
first, so a file that really does carry an entry and an exit on one row is not
dragged in.

That file is still not measured, and for a reason worth writing down. It has a
date and no time of day. Two fills on the same date cannot be put in an order,
and pairing fills requires an order -- using the order the rows happen to be in
would be a decision of ours that moves every per-trade number, which is the same
kind of decision as first-in-first-out, and this product pre-registers and
discloses that kind rather than making it quietly. So the page now says exactly
that (`NO_TIME_OF_DAY`) and still shows the mapping table, in case a time column
is there under a name we do not know.

**A file we could have read wrong (MetaTrader).** Its statement has two columns
called `Price` and its history tab has two called `Price` and two called `Time`.
This is not a synonym problem and no lookup can fix it: a reader that puts rows
under their column names keeps the LAST column of a repeated name, so by the
time rows exist, one of the two is gone silently -- and the one that survives is
the closing price. A mapping pointing our entry price at it would have been
reading the exit and calling it the entry. A wrong number, with no complaint.

So the repeated name is now checked on the raw header line, which is the only
place the duplication is still visible, and such a file is refused on every way
in. The refusal names the columns and says the thing to do: rename one of each
pair. We do not rename them ourselves and we do not take the file's order as the
answer, because which of two columns called `Price` is the exit would be a guess
at a price.

**And the refusal is worth something.** With that one rename, MetaTrader's
statement is read completely -- symbol, both times, both prices, size,
direction, and the stop from `S/L`. MetaTrader is the platform most retail
traders have ever used, so this is the difference between "we cannot read your
file" and one rename.

## Where it stands now

**Two of the five are read with no help at all.** Of the other three: two are
refused with a sentence whose instruction is enough to fix them (rename a
column), and one is refused for something its file genuinely does not contain (a
time of day).

`tests/test_broker_headers.py` pins all of it, per export. These numbers are a
measurement: when one of them changes, something about a real file changed with
it, and the survey has to be re-run and the change argued -- not the assertion
edited.

## Amended 14 November 2026 (`p5o`)

**Two of the five became three.** Schwab's Transactions export was counted
above as refused, for the one thing it genuinely does not contain: a time of
day. `p5n` then measured that this is the wall on four real exports out of
the four it could name, and `p5o` faced it -- such a file is now read in the
order of its rows, pre-registered, disclosed on the sheet and tested against
the reverse. The headline number above is the measurement as it stood on the
day; it is not edited away, because the sequence is the point.

## What this does NOT establish

It is a survey of **column names**, not of files. Every set here is a list of
headers from documentation; not one of them is a file somebody exported, and
the values are where the next crop of failures will be. Two are already visible
in the evidence collected for this task: Schwab writes some dates as
`11/16/2018 as of 11/15/2018`, and its amounts can carry a currency symbol.
Neither is handled and neither was invented to look handled.

It also says nothing about rows that are not trades -- a total line at the foot
of a statement, a preamble above the header, a `Journal` or transfer row in
among the fills. Those are the next measurement, on real files, and `p5i` is
still the only thing that produces real files: one stranger, their own export.

Nothing here was measured on a file from a real submitter, because there has
never been one.
