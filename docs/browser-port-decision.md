# Running the engine in a browser: what was measured, and what follows

Task `p4a`. The plan said the choice between Pyodide and a JavaScript
translation comes "after measuring the download size". This is the measurement.
Every number below says how it was obtained; the one number that could not be
obtained says so.

## What the engine actually needs — measured 18 October 2026

**The import graph, in a fresh interpreter, importing the twelve engine
modules.** Before the fix committed as `ae26081`, that pulled in `alpaca`,
`requests`, `websockets`, `pydantic` and `dotenv`: `analysis.sweep_report` took
one `Path` constant from `analysis.backtest_sweep`, which imports the
backtester, which imports the live decision path, which imports the broker SDK.
The constant moved to `analysis/paths.py` and the subtree went with it.
`tests/test_engine_imports.py` pins it.

What is left:

| | |
|---|---|
| Third-party modules the engine imports | `numpy`, `pandas`, and pandas's own `dateutil`, `pytz`, `six`, `pyarrow`, plus the TOML reader the config needs |
| Research functions the engine calls | 7 functions and 1 constant, **143 lines in total** |
| Of those, lines touching numpy or pandas | **18, all inside `cluster_test`** |
| Engine's own lines touching numpy or pandas | **14, all inside `engine/checks.py`** |

Everything else the engine borrows -- `expected_best_t`, `required_effect`,
`sidak_threshold`, `economic_threshold`, `mirror`, `reads_as_beta` -- is already
stdlib `math` and `statistics`.

**So the whole scientific-stack dependency rests on 32 lines**, and what those
lines do is a standard deviation, a mean, a square root, a NaN, and a grouping.
No linear algebra, no BLAS, no pandas parsing.

## What Pyodide costs — measured 18 October 2026

From the GitHub release assets for Pyodide **314.0.7** (read through the GitHub
API):

| Asset | Bytes |
|---|---|
| `pyodide-core-314.0.7.tar.bz2` | 6,757,104 |
| `pyodide-314.0.7.tar.bz2` (everything, 357 packages) | 337,536,678 |

From the `pyodide` npm package at the same version, the three files a page
actually fetches to start Python:

| File | Bytes | Gzipped |
|---|---|---|
| `pyodide.asm.wasm` | 9,598,218 | 3,542,413 |
| `python_stdlib.zip` | 2,545,637 | 2,501,808 (already compressed) |
| `pyodide.mjs` | 17,931 | 7,190 |

**About 6.1 MB on the wire to run Python in a browser at all, before any
package.**

Its lock file gives numpy 2.4.6 and pandas 3.0.2, and pandas there depends on
numpy, `python-dateutil` and `pytz` -- four wheels for the two imports.

**Not measured, and not guessed:** the size of those four wheels. The Pyodide
CDN is refused by the egress proxy in both of this project's shells, and the
only other copy is inside the 322 MB full distribution. Nothing in this document
depends on the figure, for the reason in the next section.

What is in hand for measuring it later, and was run to get the numbers above:
the npm package carries the lock file, and the lock file carries the exact wheel
names.

```
curl -sS -o pyodide.tgz https://registry.npmjs.org/pyodide/-/pyodide-314.0.7.tgz
tar xzf pyodide.tgz && python3 -c "import json;d=json.load(open('package/pyodide-lock.json'));print(d['packages']['numpy']['file_name'], d['packages']['pandas']['file_name'])"
```

That prints `numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl` and
`pandas-3.0.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl`. The base URL they
hang off is the one Pyodide computes at load time, and it was not reachable from
here, so it is deliberately not written down as a guess.

## The decision

**Pyodide, and first remove the reason it would be heavy.**

The measurement turns what looked like a two-way choice into a three-way one:

1. **Pyodide with numpy and pandas.** Ships a scientific stack to compute 32
   lines of arithmetic. Unmeasured, but certainly the largest of the three.
2. **Translate the engine to JavaScript.** 3,563 lines of engine plus 143 lines
   of research arithmetic, rewritten, and then **two implementations that have
   to stay identical forever.** `docs/brand-two-sites.md` already refused a
   split for exactly this reason: two copies drift, and the one that is
   measured stops being the one that is shipped. `p4b` exists to catch drift,
   but a test that catches drift is worse than not having drift.
3. **Remove numpy and pandas from the engine's path, then Pyodide core alone.**
   About 6.1 MB, one implementation, and the browser runs the same Python that
   `reproduce_phase_8` checks.

Three wins, and the thing that makes it credible is that the change is
checkable: the formulas involved are a standard deviation, a mean and a
grouping, and this project owns an instrument that reports agreement with the
research to 1.28e-13 across every measured form. A rewrite that moves that
number has failed, visibly, before anybody ships it.

**It is not a free move, and it is not part of `p4a`.** Principle two says the
engine writes no arithmetic of its own; it calls what the research was measured
with. Replacing `np.std(ddof=1)` with the same formula in `statistics` is the
smallest possible version of breaking that rule, and small versions of broken
rules are how rules go. So it gets its own task, its own criterion, and the
reproduction run as its gate -- rather than being done quietly inside the port.

That task is `p4c`, and `p4a` waits for it.

## What happened — 19 October 2026

`p4c` was done, in two halves.

The clustered error moved to `analysis/clustering.py`, on plain sequences, with
`sweep_report.cluster_test` left as the DataFrame adapter in front of it. The
sheet's own table operations moved to `engine/table.py`. Three things the engine
took from `sweep_report` -- `SIDES`, `FEWEST_FOR_A_SHAPE` and `reads_as_beta` --
went to `clustering` too, since importing that module for them brought numpy and
pandas back in by the side door. Two further module-level imports were made lazy:
`core.timestamps` in `analysis/robustness`, needed only by the line that writes
the trials ledger, and pandas in `analysis/costs`, needed only to turn a value
into a date, which is stdlib for every case the engine passes.

What the engine's import graph carries now, measured in a fresh interpreter:

```
analysis, core, engine, tomllib
```

Nothing else. `tomllib` is stdlib from Python 3.11. **So the browser fetches the
Pyodide core and no wheels at all** -- about 6.1 MB, and the figure that could
not be measured no longer matters.

`reproduce_phase_8 --strict` reports **1.26e-13**, against 1.28e-13 before any
of this. The arithmetic is not bit-identical -- `statistics.stdev` and a plain
sum round differently from numpy in the last places -- and the agreement with
the research moved slightly closer rather than further.

## It runs — 23 October 2026

`p4a` is done. `web/build.py` assembles the bundle, `web/index.html` is the
page, and `engine/browser.py` is the seam between them: CSV text in, sheet HTML
out, nothing else.

Measured on a real Chromium, driven by Playwright:

| | |
|---|---|
| Bundle on disk | 13,609,562 bytes, of which `app.zip` is 75,103 |
| Files in `app.zip` | 18 -- the engine's own imports, plus `config.toml` |
| Load, to the point the page says it is ready | about 3 seconds |
| A 24-trade record, read to rendered sheet | **13 ms** |
| **Network requests while the sheet was produced** | **0** |
| The HTML against what local CPython renders for the same record | **identical, byte for byte** |

The byte-for-byte agreement is the useful surprise. CPython on wasm and CPython
on the machine produced the same 13,419 bytes, which means every float in the
sheet printed the same -- the thing `p4b` exists to check, seen once on one
record. `p4b` is still owed the rest: twenty records, and the awkward ones.

The last fetch of any kind happens before the page says it is ready. That is
the claim the free tier is sold on, so `tests/test_browser_port.py` builds this
bundle, serves it, puts a record through it with the network under watch, and
fails on a single request.

## Twenty-three records — 23 October 2026

`p4b`. One page load, every shape through it, compared on the bytes. All
twenty-three agree: twenty priced sheets, one void, two where nothing could be
priced. They are kept in `tests/equivalence_records.py` and a test that runs
everywhere asserts they really do render twenty-three different sheets, because
twenty copies of one record would pass quietly and mean nothing.

**A correction to the paragraph above.** The single record `p4a` was measured on
was never priced. The futures model will not invent a broker's commission, the
page had no way to supply one, and so C1 through C5 all came back NOT RUN: the
two sides agreed byte for byte on a sheet that had no cost arithmetic in it.
The equivalence held, but it exercised far less than the paragraph implied.
`engine/browser.py` now takes the commission, the page has a field for it, and
twenty of the twenty-three shapes are priced sheets with the numbers in them.

**And a bug these shapes found, which is not fixed here.** A record the cost
model cannot price at all does not produce a sheet -- it raises. Two ways in:
a symbol the model has no rates for (`point_value` is called outside the
`try` in `to_frame`), and a trade outside the window the rates were checked for
(`OutOfRange` is not caught by `except MissingInput`). A stranger who uploads a
crude-oil book, or one from 2023, gets a traceback rather than a sheet saying
we could not price it. What the sheet should say instead is a decision about
wording and about whether such a record is readable at all, so it was task
`p3e` rather than a quiet fix inside an equivalence task. It is done, and the
answer is below.

## A record we have no rates for — p3e, 23 October 2026

Two ignorances, and they are not the same, so they do not get the same answer.

**Outside the window the rates were checked for.** The gross is known -- the
move is in points, the point value is known, the money follows -- and only the
cost is missing. That is exactly what `priced` is for, so `OutOfRange` is now
caught beside `MissingInput`, the record gets its whole sheet, and C1 reports
how many trades could not be priced. Two of the equivalence shapes are records
like this, and they used to raise.

**An instrument the report has no rates for.** Without a point value there is
no gross either, so nothing about the trade can be measured. The record is
refused, by name:

> row 1: CLZ5 is not a contract this model has rates for. It knows ES, MES,
> MNQ, NQ, and it will not price one contract at another's tick value

Every unknown instrument is named, not only the first. The alternative --
measuring the trades we happened to understand -- is a result over a subset the
submitter did not choose, which is the selection this project refuses
everywhere else.

**And the page shows sentences rather than a stack trace.**
`engine.browser.sheet_or_refusal` hands the answer over as
`{"ok": false, "refused": [...]}`, because a browser renders an exception as a
trace with our source in it. A bug of ours still raises, which is right: a bug
is not a message to a stranger. The refusals are compared browser-to-machine
the same way the sheets are.

## What is still open after this

- The exact wheel sizes, if the proxy ever allows them. They would change how
  bad option 1 is, not which option wins.
- **Whether CPython on wasm agrees with CPython on the Mac digit for digit.**
  Pyodide removes the second implementation but not this question: the same
  source over a different libm can differ in the last place. That is `p4b`, and
  it is now the only equivalence question left rather than one of two.
- `pyarrow` was in the graph because pandas imported it at module load. Pandas
  left, and it went with it.
