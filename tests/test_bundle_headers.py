"""The one header without which the published page never starts. `p5f`.

Found on the first real deployment rather than reasoned about: Cloudflare's
direct upload typed every file correctly except the WebAssembly runtime, which
it served as `application/octet-stream`. A browser REFUSES to compile
WebAssembly that did not arrive as `application/wasm` -- so the page did not
get slower, it sat at "loading the engine…" for ever, with one line in the
console and nothing on the screen to say why.

So the bundle now ships `_headers`, and these tests keep it correct. The file
is generated from what is actually in the output, never from a list: a list
goes stale the first time the runtime adds a file, and the failure it causes
is a blank page for everybody.
"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _build():
    spec = importlib.util.spec_from_file_location("web_build", ROOT / "web" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def build():
    return _build()


def test_every_wasm_in_the_output_is_given_its_type(build, tmp_path):
    (tmp_path / "pyodide").mkdir()
    (tmp_path / "pyodide" / "pyodide.asm.wasm").write_bytes(b"\0")
    (tmp_path / "later" ).mkdir()
    (tmp_path / "later" / "something-new.wasm").write_bytes(b"\0")
    (tmp_path / "index.html").write_text("x", encoding="utf-8")

    build.headers_file(tmp_path, tmp_path)
    written = (tmp_path / "_headers").read_text(encoding="utf-8")

    assert written == (
        "/later/something-new.wasm\n"
        "  Content-Type: application/wasm\n"
        "/pyodide/pyodide.asm.wasm\n"
        "  Content-Type: application/wasm\n")


def test_the_file_is_found_and_not_listed(build, tmp_path):
    """A runtime that adds a second .wasm must not need anybody to remember."""
    import inspect
    source = inspect.getsource(build.headers_file)
    assert "rglob" in source
    assert "pyodide.asm.wasm" not in source, "no filename is written down here"


def test_a_bundle_with_no_wasm_gets_no_file(build, tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    build.headers_file(tmp_path, tmp_path)
    assert not (tmp_path / "_headers").exists()


def test_the_reason_is_written_beside_the_code(build):
    """It is one line of configuration that looks like a nicety and is not."""
    import inspect
    source = inspect.getsource(build)
    assert "REFUSES to compile WebAssembly" in source
    assert "application/octet-stream" in source
    assert "5 November 2026" in source


def test_the_build_writes_it_at_the_root_of_the_output(build):
    """Cloudflare reads `_headers` from the root of the assets directory, so a
    bundle that put it anywhere else would be a bundle that silently has no
    headers at all."""
    import inspect
    source = inspect.getsource(build.main)
    assert "headers_file(out, out)" in source
    assert build.HEADERS == "_headers"


# --- and the page's own refusal to depend on a host ----------------------


def _pages():
    return {name: (ROOT / "web" / name).read_text(encoding="utf-8")
            for name in ("inspect.html", "door-one.html")}


def test_both_pages_fall_back_when_the_runtime_arrives_mistyped():
    """`_headers` asks a host politely. This does not ask.

    The fallback is in BOTH doors, because door one loads the same runtime and
    a visitor who lands there first would meet the same blank page.
    """
    for name, page in _pages().items():
        assert "instantiateStreaming" in page, name
        assert "compileStreaming" in page, name
        assert "arrayBuffer()" in page, name
        assert "must not depend on a host's MIME table" in page, name


def test_the_fast_path_is_still_tried_first():
    """Re-fetching 9.6 MB is the price of a host that mistypes it, and is not
    a price anybody else should pay."""
    for name, page in _pages().items():
        streaming = page.index("return await streaming(")
        fallback = page.index("await fetch(answer.url)")
        assert streaming < fallback, name
