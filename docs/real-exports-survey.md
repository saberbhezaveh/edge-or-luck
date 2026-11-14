# Twenty-nine real export files. None of them produced a sheet.

Task `p5n`, 14 November 2026.

## Why this, and why now

`p5i` is "a stranger with their own broker file". Asked for one, Saber had
nobody to ask — so the task cannot happen, and the four tasks before it
(`p5j`, `p5k`, `p5l`, `p5m`) had all reached the same edge: everything measured
so far was measured against **header lists from documentation**, and
`docs/broker-headers-survey.md` said so in as many words — "not one of them is
a file somebody exported".

Real files were available without a stranger. `dickwolff/Export-To-Ghostfolio`
keeps one sample export per broker in its repository: twenty-nine of them,
real formats, committed as the project's own test material.

    https://github.com/dickwolff/Export-To-Ghostfolio/tree/main/samples

They were read, never redistributed — the rule the third-party papers are
under. What is in this repository is each file's header line and the shape its
values had, with our own invented values underneath
(`tests/test_real_exports.py`).

## The result

**Of twenty-nine real export files, none produced a sheet.**

| what happened | how many |
| --- | --- |
| read as a known shape, stopped only by the time of day | 4 |
| read as a known shape, missing columns we do not know by name | 1 |
| refused: one column name used twice, for real | 1 |
| refused: two number conventions in one column | 1 |
| refused: nothing in it we recognise as a trade record | 22 |

The twenty-two are mostly not trade records at all. They are account
statements: deposits, withdrawals, dividends, interest, savings-plan
instalments, pension contributions, staking income. A report about a trading
track record has nothing to say about those, and the file is not at fault.
What was at fault was the sentence they got.

## What this changed

**The refusal that told nobody anything.** Twenty of the twenty-nine were
refused with:

> We could not find an entry and an exit in this file's columns, and nothing in
> it looks like a fill either.

That names nothing: not what was wanted, not what was recognised, not that the
file may simply not be a record of trades. It now names all three — what each
of the two shapes needs, which of those we found in their file, which we could
not, the file's own column names so they can point at one themselves, and the
sentence that a statement of deposits and dividends is not a fault in the file.

**A blank header is not a name used twice.** DEGIRO's export has blank header
cells carrying the currency of the amount beside them; Directa's has an account
line padded with commas. Both hit the repeated-name guard from `p5j` and were
refused with a sentence that named nothing at all — literally "the same column
name more than once: .". A blank header is not a name, so two of them are not a
repeat, and those files now fall through to the sentence above. A real repeat
(`cointracking`, which has two columns called `Cur.`) is still caught.

**A first line that reads like a title.** Directa pads its account line with
commas to the width of the table, so the width check from `p5l` cannot see it.
When the row we read as column names has one filled cell and the rest blank, the
refusal now says so and says what to delete. It is a suggestion inside a
truthful refusal, not a guess that changes a number.

**Two conventions in one column.** Saxo Bank's sample has `-2379,35` on a trade
and `1.83` on a dividend, in the same `Amount` column: one of those is only a
number if the comma is the decimal point, the other only if the dot is. The
refusal from `p5l` was right to fire, but it named one cell; it names both now,
because a submitter looking for the inconsistency needs both.

## The finding that matters more than those

**Of the four files the reader got as far as naming, every single one was
stopped by the time of day.** Schwab and IBKR's flex trades have a date and no
time. Investimental's time is in a column called `Last Trade Time`. Revolut's
is a date.

`p5k` wrote that wall down as a sentence — two fills on one date cannot be put
in an order, and pairing fills needs an order, so using the order the rows
happen to be in would be a decision of ours that moves every number. That was
correct and it is still correct. What this survey adds is **how often it is the
wall: four times out of four.**

The files people actually have are transaction statements. One row per side,
one date, no clock. Until that is faced, the product cannot read the files that
exist, and no amount of column synonyms will change it. The honest way to face
it is the way the pairing rule itself was faced: pre-register the decision,
disclose it on the sheet, and measure the verdict under the alternative — if
the verdict moves when the order moves, the record is sensitive to it and gets
no grade. That is task `p5o` and it is next.

## What this does NOT establish

* Not a random sample. They are the brokers one open-source project's users
  asked for, which is a European and crypto-heavy list, and each file is one
  sample rather than one person's whole history.
* Several of the twenty-two contain buys and sells in among the cash rows, so
  they could in principle be read as fill files. They are refused because
  their columns are under names we do not know — `No. of shares`, `Antal`,
  `Unit price`, `Koers` — and a word list in four languages is a different
  task, with its own argument about what we are entitled to guess.
* The date formats found in these files and not supported — `19-12-2022`,
  `18.01.2025`, `20230522`, `02-Apr-2025`, `23/12/24` — were measured and are
  written down here, not fixed. Three of them carry the same ambiguity the
  slashes do and belong in the machinery `p5k` built; the two-digit year
  carries a worse one.

Nothing here was measured on a file from a real submitter, because there has
still never been one.
