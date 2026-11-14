# 03/02/2026, and which day that was

Task `p5k`, 14 November 2026. Found by probing the reader with the awkward
files `docs/broker-headers-survey.md` said were coming, not by reading it.

## The wrong number

`_TIME_FORMATS` held both slashed orders -- `%d/%m/%Y` and then `%m/%d/%Y` --
and `_moment` tried them in turn and took whichever parsed first. So every date
that could be read either way was read day-first, silently:

| the cell | what a US broker meant | what we read |
| --- | --- | --- |
| `03/02/2026` | 2 March | 3 February |

No warning, no note, nothing on the sheet. And it is not cosmetic. The day is
what the clustered standard error groups by, so scattering a record's trades
into other months moves the one quantity `G2` is about -- the thing this whole
product exists to measure. US stocks are the market the page now offers first.

This is the same family as the repeated-column bug in `p5j`: not a refusal, not
a crash, a number that is simply wrong and says nothing.

## Why a per-row parse cannot fix it

The evidence is not in the row. `03/02/2026` is two different days and nothing
about that cell settles which. What settles it is somewhere else in the file:
**one date with a day above 12 fixes the order for all of them.** `13/03/2026`
can only be day-first; `03/13/2026` can only be month-first.

So the order is read off every date cell in the file at once (`engine/dates.py`,
`order_in`), and `engine.record._moment` is then allowed to try only that
order's formats. A reading is a restriction on the reader, not a different
reader: an ISO date still means one thing under either answer.

## The three answers

**The file settles it.** Read that way, and the sheet says so *and says why*:
which order, and the cell that could only be read that way. The reading was a
choice, so it is disclosed like every other choice this report makes -- the
pairing rule, the day boundary, the spread. A reader can check it instead of
believing it.

**The file does not settle it.** Then it is asked, not assumed. The page shows
the question beside the column mapping, because both are guesses of ours that
only the submitter can settle, and the sentence explaining why it is being
asked goes with it -- a control with no reason beside it gets a shrug and a
click, and this one decides which month a trade happened in. Until it is
answered the file is not measured. When it is answered, the sheet says the
order came from the submitter and that nothing in the file settles it.

**The file contradicts itself.** One date that can only be day-first and
another that can only be month-first: refused, naming both cells. One file
cannot be in two conventions, and nothing here can tell which rows are in
which.

A submitter who answers in a way one of their own dates rules out is
overridden, and the sheet says which way it was read and why. They mis-clicked;
reading it their way would be reading it wrong on purpose.

## Two things this task was taught by existing tests

`test_every_problem_is_reported_at_once_not_the_first_one` broke, and it was
right twice.

First, `13/40/2025` is not a date in either order, and the first version read it
as evidence of BOTH orders -- turning one broken cell into a lecture about
conventions. A number above 12 is evidence only if the other component could be
a month.

Second, the date refusal was raised the moment it was found, which handed a
submitter with a 900-row file one sentence at a time. It is collected with
every other problem now, and the reader falls back to what it always did for
the rest of the pass -- which cannot mislead anyone, because a record with any
problem in it is refused at the end and never measured.

## A bug this surfaced, which was nobody's new code

`sheet_from_fills` did `fills, problems = read_fills(...)` and refused the file
if that second value was non-empty. But `read_fills` RAISES what is wrong with
a file and RETURNS what the submitter should be told about one it could read --
rows the broker marked cancelled, for one. So a readable export was refused,
with the note about those rows printed as the refusal. The date disclosure
became the second thing to travel that way, which is how it was noticed.
`tests/test_browser_port.py` now pins it: a file with a cancelled row comes
back as a sheet, and the note about that row is on the sheet.

## What this does NOT fix

The rest of what the probe found, none of which is handled and none of which is
dressed up as handled. Measured on 14 November 2026, through the real reader:

| the file | what happens now |
| --- | --- |
| `$40.51` in a price column | refused: `could not convert string to float: '$40.51'` |
| `1,000` in a size column | refused the same way |
| `(40.51)` for a negative | refused the same way |
| a total line at the foot | refused with a Python error about `NoneType` |
| a line above the header row | refused as "nothing in it looks like a fill", which is not why |
| a blank line in the middle | read correctly, and the count is right |

Three of those are a money format a broker really writes, and the refusals name
a Python exception rather than the thing to do about it. The total line is
worse than ugly: a row that is not a trade gets most of the way through the
reader. That is task `p5l`, and it is next.

Nothing here was measured on a file from a real submitter, because there has
never been one.
