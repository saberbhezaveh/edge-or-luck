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
| `index.html` | door two: a record, inspected |

No wheels. The engine carries no numpy and no pandas -- that was task `p4c`,
and `tests/test_engine_imports.py` keeps it that way -- so a browser needs the
Python runtime and nothing else.

The file list in `app.zip` is not written down anywhere. `build.py` imports
`engine.browser` in a fresh interpreter and keeps every module that resolved
inside this repository. Add a market to `engine/browser.py` and its cost model
ships; a hand-maintained list would have gone stale on the first one.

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

## What this is not

It is not yet the upload flow. The page takes a CSV whose headers are already the
names in `engine.record.COLUMNS`. Working out that a broker called the entry
price `FillPx` is `engine/mapping.py`'s job and task `p5b`'s.
