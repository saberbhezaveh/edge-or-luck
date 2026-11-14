# The example record: what the page shows somebody who has no file

Task `p5h`. Written 14 November 2026, after the first stranger opened the
published page.

## What happened

The page went up, a link was sent to one person outside this project, and the
report back was: *he only saw the page. He did not give a file and he did not
get a sheet.* Which is the whole of the problem. The product asks for a
broker's trade export before it will do anything at all, and almost nobody has
one in a browser tab at the moment they first hear about this. `p5g` -- one
stranger, no help, gets a sheet -- had no way to happen.

So the page carries twenty-four trades nobody made.

## The decision, and the argument against it

`engine/gates.py` already says why a sheet that does not count may not print
numbers:

> a number printed beside the word "void" gets quoted without the word.

That argues against an example record, not for one: inventing trades and then
measuring them teaches a reader to read a figure that is not about anything,
and the first person who screenshots it has a screenshot of a measurement of
nothing.

The decision keeps the argument and keeps the example: **the example is a third
provenance, and it is VOID.**

* `engine/record.py` gains `EXAMPLE` beside `LIVE` and `BACKTEST`, and
  `NOT_A_RECORD = (BACKTEST, EXAMPLE)`.
* G1 fails it with its own banner, which says we invented the trades, that
  nothing in them happened, and that the sheet is not a result.
* It therefore carries ONE finding and no measurements at all -- the same
  mechanism a backtest goes through, for a reason that is stronger here.

What the example demonstrates is the PATH: choose a file, see that the columns
were read correctly, press the button, get a sheet that explains itself.
Nobody is asked to pretend an invented record is a real one, and there is no
number on the output to quote.

A public example that carries real measurements has to come from a submitter
who consented to it. That is gate `G3`, it is still shut, and this is not it.

## Two things that are not decoration

**The file is inside the page, not fetched by it.** `engine.browser.PRIVACY`
invites the reader to leave their network tab open and see no requests at all
once the page has loaded. An example that arrived over the network would put
one request in the tab of the reader who took us up on that invitation. So the
rows sit in a `<script type="text/plain">` block, and a test asserts the page
contains no fetch for them.

**The symbols are seven letters long.** No US ticker is. A reader who
screenshots the example screenshots names that do not trade anywhere.

## A thing this found

`engine/sheet.py` decided the VOID verdict by comparing the provenance against
the literal string `"backtest"`. The first run with the new provenance produced
a sheet that carried the invented-example banner in its words and the NOT
PASSED stamp in its heading -- a sheet saying at once that it counted for
nothing and that it had been inspected and failed. The provenance names live in
`engine.record` now and `engine/sheet.py` imports them; a test reads
`engine/sheet.py` and fails if a provenance is spelt out in its code again.

## What was verified, and where

* `tests/test_example_record.py` -- the file is read out of the page, the
  engine reads it, every required column is guessed without the reader
  correcting anything, the sheet is VOID with one finding and no figures, and
  the page carries the rows rather than fetching them.
* `tests/test_browser_port.py::test_a_visitor_with_no_file_can_press_one_button_and_get_a_sheet`
  -- the real bundle, served, driven by a real browser: press the button,
  the mapping comes up filled in, press the second button, read a VOID sheet,
  and the request log for all of it is empty.
