"""Assemble the browser bundle: the Pyodide core, the engine, and one page.

    python web/build.py                       # fetches Pyodide from npm
    python web/build.py --pyodide pyodide.tgz # or from a file already here

What comes out of `web/dist` is the whole product: static files, no server, no
build step at the other end. Open `index.html` over HTTP and it runs.

The file list is NOT written down here. It is taken by importing the engine in
a fresh interpreter and keeping every module that resolved inside this
repository, which is the same method `tests/test_engine_imports.py` uses to
prove nothing heavy is in there. A hand-written list goes stale quietly; this
one cannot.
"""
import argparse
import importlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent

#: Pinned. The sizes in docs/browser-port-decision.md were measured on this
#: version, and an unpinned runtime is a different product on a different day.
PYODIDE = "314.0.7"
NPM = "https://registry.npmjs.org/pyodide/-/pyodide-{}.tgz"

#: What a page fetches to start Python. The rest of the npm package is types,
#: source maps and a console demo.
CORE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm",
        "python_stdlib.zip", "pyodide-lock.json")

ENTRY = ("engine.browser", "engine.door_one")

#: Data the engine reads at import time. Everything else it needs is source.
DATA = ("config.toml",)


def engine_files():
    """Every file in this repository that importing the entry point touches."""
    out = subprocess.run(
        [sys.executable, "-c",
         "import importlib, json, pathlib, sys;"
         "root = pathlib.Path({!r});"
         "[importlib.import_module(name) for name in {!r}];"
         "found = set();"
         "[found.add(str(pathlib.Path(m.__file__).resolve().relative_to(root)))"
         " for m in list(sys.modules.values())"
         " if getattr(m, '__file__', None)"
         " and pathlib.Path(m.__file__).resolve().is_relative_to(root)];"
         "print(json.dumps(sorted(found)))".format(str(ROOT), list(ENTRY))],
        cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit("could not read the engine's import graph:\n" + out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


def pyodide_core(into: Path, archive: Path = None):
    if archive is None:
        url = NPM.format(PYODIDE)
        print("fetching", url)
        raw = urllib.request.urlopen(url, timeout=120).read()
    else:
        raw = archive.read_bytes()
    into.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for name in CORE:
            member = tar.extractfile("package/" + name)
            if member is None:
                raise SystemExit("{} is not in the Pyodide package".format(name))
            (into / name).write_bytes(member.read())
            print("  {:22s} {:>10,} bytes".format(name, (into / name).stat().st_size))


#: One header, and it is not a nicety: a browser REFUSES to compile WebAssembly
#: that did not arrive as `application/wasm`, so a host that serves the runtime
#: as `application/octet-stream` does not make the page slower, it makes the
#: page never start. Measured on the first real deployment (5 November 2026,
#: Cloudflare direct upload): every other file was typed correctly and that one
#: was not, the console said "Incorrect response MIME type. Expected
#: 'application/wasm'", and the engine sat at "loading" for ever.
#:
#: `_headers` is the file Cloudflare reads for this (Pages and Workers static
#: assets both). A host that ignores it is not harmed by its presence.
HEADERS = "_headers"


def headers_file(into: Path, root: Path):
    """Say the type of every .wasm we shipped -- found, never listed.

    The paths come from what is actually in the output, for the same reason
    the engine's file list does: a hand-written one goes stale the first time
    the runtime adds a file, and the failure it causes is a blank page.
    """
    wasm = sorted(path.relative_to(root).as_posix()
                  for path in root.rglob("*.wasm"))
    if not wasm:
        return
    lines = []
    for name in wasm:
        lines.append("/" + name)
        lines.append("  Content-Type: application/wasm")
    (into / HEADERS).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("  {:22s} {:>10,} bytes  ({})".format(
        HEADERS, (into / HEADERS).stat().st_size,
        ", ".join(wasm)))


def app_zip(target: Path, names):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name in list(names) + list(DATA):
            zipped.write(ROOT / name, name)
    print("  {:22s} {:>10,} bytes  ({} files)".format(
        target.name, target.stat().st_size, len(names) + len(DATA)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(HERE / "dist"))
    parser.add_argument("--pyodide", help="a pyodide-*.tgz already on disk")
    args = parser.parse_args(argv)

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    print("Pyodide", PYODIDE)
    pyodide_core(out / "pyodide", Path(args.pyodide) if args.pyodide else None)

    names = engine_files()
    print("the engine, as its own imports report it:")
    app_zip(out / "app.zip", names)
    for page in sorted(HERE.glob("*.html")):
        shutil.copy(page, out / page.name)
        print("  {:22s} {:>10,} bytes".format(page.name, page.stat().st_size))

    # The directory is built from data, not copied: what it says is whatever
    # data/directory/entries.json holds, which cannot hold an address.
    sys.path.insert(0, str(ROOT))
    from analysis.directory import render
    page = render.write(out)
    print("  {:22s} {:>10,} bytes".format(page.name, page.stat().st_size))

    headers_file(out, out)

    total = sum(path.stat().st_size for path in out.rglob("*") if path.is_file())
    print("\n{} -> {:,} bytes on disk".format(out, total))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
