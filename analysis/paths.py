"""Where the research wrote its files. Config and nothing else.

This module exists because of one import. `analysis.sweep_report` needed
`SWEEP_DIR` -- a folder path, used for a command-line default and two log
lines -- and took it from `analysis.backtest_sweep`, which imports the
backtester, which imports the live decision path, which imports the broker
SDK. The inspection engine calls three functions in `sweep_report` for its
own arithmetic, so importing the engine imported Alpaca, requests,
websockets, pydantic and dotenv: about thirty megabytes of machinery for a
`Path`.

Nothing here computes anything. Anything that is only a location belongs in
this file, so that reading a number never drags a broker client in behind it.
"""
from pathlib import Path

from core.config import CONFIG, project_path

BACKTEST = CONFIG["backtest"]

#: Where `analysis.backtest_sweep` writes its sweep output, and where
#: `analysis.sweep_report` looks for it when it is not told otherwise.
SWEEP_DIR: Path = project_path(BACKTEST["output_dir"]) / "sweep"

__all__ = ["BACKTEST", "SWEEP_DIR"]
