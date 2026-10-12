"""Every entry point must still start when it is run as a script.

`python brains/technical.py` puts `brains/` first on the import path, where
`brains/technical.py` shadowed the whole `technical/` package -- which had no
`__init__.py`, so Python preferred the regular module anywhere on the path over
the namespace package. Every test passed, because pytest never launches a file
that way. These tests encode the rule instead of the symptom.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("analysis", "brains", "core", "data", "db", "engine", "risk", "scripts",
            "strategies", "technical")


def test_every_project_package_is_a_regular_package():
    """A namespace package loses to any regular module of the same name, anywhere."""
    missing = [name for name in PACKAGES if not (ROOT / name / "__init__.py").exists()]
    assert not missing, f"these packages have no __init__.py and can be shadowed: {missing}"


def test_no_module_is_named_after_a_package():
    """brains/technical.py may exist; technical.py on the import path may not win."""
    clashes = [
        str(path.relative_to(ROOT))
        for name in PACKAGES
        for path in (ROOT / name).glob("*.py")
        if path.stem in PACKAGES and path.parent.name != path.stem
    ]
    assert clashes, "expected brains/technical.py to be one of these"
    for path in clashes:
        directory = (ROOT / path).parent
        assert (directory / "__init__.py").exists(), (
            f"{path} shares a name with a package, so {directory.name}/ must be a regular "
            "package and every package it can shadow must be one too"
        )


@pytest.mark.parametrize("module", ["brains.technical", "brains.regime"])
def test_an_entry_point_imports_the_way_a_script_launch_loads_it(module):
    """Run with its own folder first on the path, exactly as `python <file>` does."""
    folder = module.split(".")[0]
    code = f"import sys; sys.path.insert(0, {str(ROOT / folder)!r}); import {module}"
    finished = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=os.environ.copy(),
                              capture_output=True, text=True)
    assert finished.returncode == 0, finished.stderr
