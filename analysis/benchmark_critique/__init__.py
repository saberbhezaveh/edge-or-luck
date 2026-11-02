"""Path T: re-pricing published AI-trading claims under a measured cost model.

NAMED `benchmark_critique` AND NOT `benchmarks`: `analysis/benchmarks.py` is the
Buy & Hold comparison from phase 7, and a package of this name beside it
shadowed the module outright -- `tests/test_benchmarks.py` stopped importing the
moment the directory existed. The repository has a test for exactly this
(`tests/test_imports.py`) and it was still the first thing that went wrong.

`docs/preregistration-benchmark-critique.md` is the pre-registration and this
package is it in code. `plan.py` holds nothing but what that document fixed,
and a test reads the document and compares.
"""
