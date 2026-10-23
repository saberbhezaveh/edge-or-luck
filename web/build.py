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

    total = sum(path.stat().st_size for path in out.rglob("*") if path.is_file())
    print("\n{} -> {:,} bytes on disk".format(out, total))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
