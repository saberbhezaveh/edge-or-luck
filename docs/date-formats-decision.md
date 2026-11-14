# The date formats real exports use

Task `p5p`, 14 November 2026. `docs/real-exports-survey.md` listed these and
fixed nothing; this is the fixing, and the measurement first.

## What the reader did with them

Measured through `engine.record._moment`, before anything changed:

| the cell | the file it is from | before |
| --- | --- | --- |
| `19-12-2022` | DEGIRO | refused |
| `18.01.2025 15:18:55` | CoinTracking | refused |
| `12.04.2024 13:01:45` | XTB | refused |
| `20230522` | IBKR flex trades | refused |
| `02-Apr-2025` | Saxo | refused |
| `May 5, 2020, 10:10:57 PM` | Revolut | refused |
| `23/12/24 15:18:12` | InvestEngine | refused |
| `2024-04-18T18:09:12.259Z` | Freetrade | **refused here, parsed on the Mac** |
| `2023-06-02 16:06:47-04:00` | Delta | parsed, and **timezone-aware** |

## Three different answers, not one list

**A dash and a dot are as ambiguous as a slash.** `19-12-2022` and `18.01.2025`
are two numbers and a year, exactly like `03/02/2026`, and carry exactly the
two readings `p5k` built the machinery for. Adding `%d-%m-%Y` to the format
list would have read a European file day-first in silence — the same silent
wrong day, with a dash. So the separator is part of the pattern now
(`/`, `-`, `.`), and such a file goes through the same three answers: the file
settles it, the submitter is asked, or the file contradicts itself. The
question's wording stopped claiming the dates have slashes in them.

**A format with no second reading is simply read.** `20230522` is one date in
every convention; so is `02-Apr-2025`, because a month's name cannot be
mistaken for a day; so is `May 5, 2020, 10:10:57 PM`, twelve-hour clock and
all. Each was sourced from a real file and nothing was added that no file
needed.

**A two-digit year is refused by name.** `23/12/24` has THREE readings — the
23rd of December 2024, the 24th of December 2023, and more if the year is in
the middle — and one of them is not even in the same year. Asking the
submitter which way round two numbers go is fair; asking which of three
readings of their own file is right is asking them to do our job. The refusal
says what it is and what to do: export with four-digit years.

## The offset, and the thing that would have been worse

`2023-06-02 16:06:47-04:00` parsed into a **timezone-aware** datetime, which
cannot be compared with the naive ones beside it — a Python error waiting for
the first mixed file. And `2024-04-18T18:09:12.259Z` was refused by the Linux
check on Python 3.10 and read on the Mac on 3.13, because
`datetime.fromisoformat` learned to read a trailing `Z` in 3.11. The page runs
Pyodide 3.14.

**An engine that reads a file differently depending on where it runs is worse
than one that cannot read it.** So the offset is taken off by
`engine/dates.without_offset`, by us, before anything parses it — and
`tests/test_browser_port.py` puts the same nine stamps through the page and
through the check that built it and asserts they agree, one by one.

What is kept is the clock, and the offset is dropped rather than applied.
That is not a loss of anything this report uses: `engine/sessions.py` has said
since `p0b` that a file's clock is read as the file's own — "00:00 UTC" means
00:00 in whatever zone the file is written in — and the three-boundary clause
stands in for the zone the file does not state. The day a trade belongs to is
the day the trader was in. The sheet says the offset was there and was not
applied.

## A bug of mine, found by a real format

The first version of the offset pattern was `[+-]\d{2}:?\d{2}$`. That matches
the `-2025` of `02-Apr-2025` — a sign and four digits — so it ate the year off
a date Saxo really writes and left `02-Apr`. An offset follows a clock and
nothing else does, so the clock is now part of the pattern. The test that
catches it is named after it.

## What this does NOT fix

* **Column names in other languages.** `Antal`, `Koers`, `Kurs`, `Unit price`,
  `No. of shares` — twenty-two of the twenty-nine files in `p5n` are refused
  partly for this, and the page already lets a submitter point at a column by
  hand, so nobody is blocked. A committed word list in four languages is a
  different task with its own argument about what we are entitled to guess.
* **A date with no separator and no four-digit year** (`230522`), and dates
  written in words in a language other than English. Nothing was found to
  source them from.
* **What zone a naive stamp is in.** Still unknown, still disclosed, still
  stood in for by three boundaries.
