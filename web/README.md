# The browser bundle

Everything the product does to a record happens here, in the reader's own tab.

```
python web/build.py           # -> web/dist
cd web/dist && python -m http.server 8000
```

Then open <http://127.0.0.1:8000/>. A `file://` URL will not work: the page is
an ES module and fetches `app.zip`, and browsers refuse both from a file.

## What is in it

| | |
|---|---|
| `pyodide/` | the Pyodide core, version pinned in `build.py`. Five files, about 6.1 MB on the wire |
| `app.zip` | the engine's own source, as its imports report it, plus `config.toml` |
| `door-one.html` | door one: six questions, no file |
| `inspect.html` | door two: a record, inspected -- closed positions or single fills |
| `directory.html`, `posts/<run>.html`, `charts/<run>/` | the directory and one article per run: built from `data/directory/entries.json`, `posts.json` and the charts at build time |

No wheels. The engine carries no numpy and no pandas -- that was task `p4c`,
and `tests/test_engine_imports.py` keeps it that way -- so a browser needs the
Python runtime and nothing else.

The file list in `app.zip` is not written down anywhere. `build.py` imports
`engine.browser` in a fresh interpreter and keeps every module that resolved
inside this repository. Add a market to `engine/browser.py` and its cost model
ships; a hand-maintained list would have gone stale on the first one.

## The two sentences the pages do not own

`engine.browser.PRIVACY` is the privacy promise and `engine.browser.WHAT_THIS_IS`
is what the product is for. Both pages ask the engine for them and neither
carries its own wording, because a sentence written twice is a sentence that
will disagree with itself. `tests/test_sheet_language.py` reviews them with
every other sentence a reader can see -- including the pages' own English, the
headline and the six questions and every status line -- against three rules:
words that never appear, words that appear only inside a denial, and (task
`p5d`) no sentence that blames the reader or talks down to them.

The positioning that second sentence carries: this inspects a *record*, not a
person's trading, and NOT PASSED is far more often "not enough record yet" than
"bad idea". Each page also links to the other one, because somebody with no
record who lands on the upload form is in the wrong place.

## The claim

The page fetches the runtime and the code at load, from its own origin, and
then asks for nothing. The record is read, measured and rendered in the tab.

That is not left to this file or to the comment in `index.html`:
`tests/test_browser_port.py` builds this bundle, serves it, drives it with a
browser, counts every request made while a sheet is produced, and fails on one.
It also compares the HTML the browser renders against the HTML the local Python
renders for the same record, byte for byte.

It is skipped unless `RUN_BROWSER_TESTS=1`, because it needs Playwright and a
Chromium:

```
RUN_BROWSER_TESTS=1 python -m pytest tests/test_browser_port.py
```

## The two shapes a file can have

`engine/mapping.py` reads the file's headers and says which of two shapes it is,
and the page behaves differently for each.

**Closed positions** (`p5b`): a row per trade, with an entry and an exit. The
page shows the mapping it guessed -- our name, the submitter's column, and the
first row's value under it, because a header called `Px` means nothing until you
see 5312.25 underneath. The submitter corrects it, and the corrections go back
through the same gate the guess went through, so confirming a mapping cannot
invent a column.

**Single fills** (`p5e`): a row per execution. There are no trades in such a
file until somebody pairs the fills up, and pairing is a decision of ours rather
than a reading of the file. So the page says so before it computes anything,
and the sheet comes out underneath three sentences: which rule was used, whether
the verdict moves under the other rule -- which makes the record
*pairing-sensitive* and not gradeable -- and the share of opened volume that
never closed, against the PROVISIONAL 10% above which no grade is issued. See
`docs/preregistration-fill-pairing.md`.

What this is not: a market other than CME futures. `engine/browser.py` has one
cost model and says so by name when asked for another.
