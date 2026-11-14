# A comma, a dollar sign, a total line, and a file that is not commas at all

Task `p5l`, 14 November 2026. The rest of what the `p5k` probe found, and one
of the five was worse than the date order.

## The wrong number

`engine.record._number` read every cell like this:

    float(str(value).replace(",", "").replace("$", ""))

A comma is the thousands separator in one convention and the decimal point in
the other. So:

| the cell | what it means | what we read |
| --- | --- | --- |
| `1,000` (US) | one thousand | 1000 ✓ |
| `40,5` (most of Europe) | forty and a half | **405** |
| `40,51` | forty and a half-ish | **4051** |

A hundredfold error in a price, through the reader that EVERY path uses -- the
page, the signing server, the real-record study -- and nothing said anywhere.
That is the third bug of this family in two days: the repeated column (`p5j`),
the date order (`p5k`), and this.

## Settled from the file, not from the cell

The same argument as `engine/dates.py`, and the same shape of answer. Each
numeric cell is asked which decimal points it ALLOWS, and the answers are
intersected:

* `40.51` -- a dot with two digits after it is a decimal point; no grouping
  puts two digits in a group.
* `1,234,567` -- two commas are grouping.
* `1.000,50` -- both characters appear, so the LAST one is the point.
* `0,100` -- grouping never follows a lone zero, so that is a decimal comma.
* `1,000` -- genuinely either. One thousand, or one.

One survivor settles the file, and the sheet says which reading was used and
which cell settled it. Both surviving means the file does not settle it, and
the page asks -- beside the column mapping and the date question, which are the
same kind of thing: a guess of ours that only the submitter can settle. None
surviving means the file contradicts itself, and it is refused.

And a reader that was told `dot` will not quietly accept `40,5`: that cell is
not a number under that reading, and saying so is the whole point of being
told.

## The other four

**`$40.51`** is read. A currency symbol is stripped, not interpreted -- every
number this report puts on a sheet is a ratio, a count or a share, so the
symbol carries nothing we could use. It is worth being explicit that **no part
of this product knows what currency a record is in**, and a file mixing two
currencies is a real problem this does not catch.

**`(40.51)`** is read as `-40.51`. The accounting negative is a convention, not
a guess; nothing else in a column of money is written in brackets. In a price
column the result is then refused by the rule that already existed -- "the entry
price is -40.51, which is not a price" -- which is the right answer and a
readable one.

**A total line at the foot of a statement** used to reach the number reader and
come back as `could not convert string to float: 'None'` -- a Python exception
shown to a submitter whose only crime was not deleting the last row of their
own statement. A row with no times and no prices in it is not a trade, and it
is now named as such, with the thing to do about it.

It is NOT skipped. Skipping would have been easier and it is not available:
the trade count sets the bar the record is measured against, so a row this
report decided to ignore is a row its submitter has to know about. The rule
needs no threshold either -- a real trade row always has at least one time or
one price in it, and a total line has neither.

**A line above the header row** (an account number, a title) was refused with
"nothing in it looks like a fill", which was not why -- and to get there, every
row's extra cells had been dropped in silence, which is what made the file look
one column wide. It is now caught by comparing the header line's width against
the rest, and the refusal says what to delete.

## And a fifth thing, found while fixing the first

A file separated by **semicolons** -- which is what a spreadsheet exports in
every country that writes `40,5` -- was read as one column, and then refused
with a sentence about a line above the header that was simply untrue. The
separator is now read off the header line: the character that splits it into
more than one column, with the comma winning a tie. It is a fact about the
file, not a choice about how to read it, so nothing is disclosed about it.

The combination a real European export is -- semicolons between the columns,
commas inside the numbers -- now goes from file to sheet, and a real browser
test does exactly that on the published page.

## Where the disclosure had to travel

The mapped path turns cells into numbers before `read` ever sees them, so by
the time the reader could write the disclosure, the commas are gone. The
sentence therefore travels with the rows (`measure_rows(also_say=...)`) and is
put on the sheet. On the sheet, not only on the page: the sheet is what gets
screenshotted.

## What this does NOT fix

* **Currency.** Nothing here knows what currency a record is in, and a file in
  two of them is read as if it were in one.
* **Other separators.** `1 000` and `1'000` are refused as "not a number".
  Nothing was found to source them from, and inventing support for a format
  nobody has sent us is how an untested path gets written.
* **Which cells a statement's preamble had.** A file with something above its
  header is refused, not repaired. We do not know which of the lines above are
  furniture and which are data, and guessing would be guessing at numbers.
* **Rows that are not trades but do carry times and prices** -- a dividend line,
  a transfer, a fee row. Those are read as trades today. Nothing in the surveyed
  header sets gives a reliable way to tell, and the first real file is what will
  show which ones occur.

Nothing here was measured on a file from a real submitter, because there has
never been one.
