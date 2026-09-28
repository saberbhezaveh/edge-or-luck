"""A holdout can be spent once, so spending it must be hard and must be recorded.

The tests that matter here are not about arithmetic. They are about the default:
a loader that quietly returned the held-out rows would spend the window within a
week and nobody would notice it had happened.
"""
import ast
import re
from pathlib import Path

import pandas as pd
import pytest

from analysis import out_of_sample
from analysis.out_of_sample import Sealed, held_out, in_sample, openings, record, split

ROOT = Path(__file__).resolve().parents[1]
SEAL = pd.Timestamp(out_of_sample.HOLDOUT["starts"], tz="UTC")


def signals(days):
    """One row per offset in days from a week before the seal."""
    stamps = [SEAL + pd.Timedelta(days=day) for day in days]
    return pd.DataFrame({"entry_timestamp": stamps, "gross_r": 0.0})


@pytest.fixture(autouse=True)
def ledger_in_a_temp_dir(tmp_path, monkeypatch):
    """Never write the real ledger from a test -- a line in it is a spent holdout."""
    monkeypatch.setattr(out_of_sample, "ledger_path", lambda: tmp_path / "ledger.md")


# ---------------------------------------------------------------- the line itself

def test_the_seal_is_the_first_moment_of_the_window_not_the_last_before_it():
    studied, withheld = split(signals([-1, 0, 1]))
    assert len(studied) == 1 and len(withheld) == 2
    assert studied["entry_timestamp"].iloc[0] < SEAL
    assert withheld["entry_timestamp"].iloc[0] == SEAL      # the boundary day is held out


def test_the_window_comes_from_config_and_not_from_the_data():
    # A holdout chosen from the data is a holdout chosen to flatter something.
    assert out_of_sample.starts() == SEAL
    assert "starts" in out_of_sample.HOLDOUT and "why" in out_of_sample.HOLDOUT


def test_nothing_to_split_is_not_an_error():
    assert split(None) == (None, None)
    empty = pd.DataFrame({"entry_timestamp": []})
    studied, withheld = split(empty)
    assert studied.empty and withheld.empty


# ---------------------------------------------------------------- the default

def test_in_sample_is_what_analysis_gets_and_it_stops_at_the_seal():
    studied = in_sample(signals([-10, -1, 0, 5]))
    assert len(studied) == 2
    assert (studied["entry_timestamp"] < SEAL).all()


def test_the_sweep_reader_withholds_the_window_by_default(tmp_path):
    from analysis.sweep_report import load

    rows = {"symbol": ["AAPL", "AAPL"], "outcome": ["STOP", "STOP"],
            "signal_entry": [100.0, 100.0], "stop_loss": [98.0, 98.0],
            "gross_pnl_per_share": [1.0, 1.0], "estimated_costs_per_share": [0.1, 0.1],
            "net_pnl_per_share": [0.9, 0.9], "r_multiple": [0.45, 0.45],
            "entry_timestamp": [SEAL - pd.Timedelta(days=1), SEAL + pd.Timedelta(days=1)],
            "setup": ["breakout"] * 2, "mtf_score": [50.0] * 2,
            "confidence": ["HIGH"] * 2, "direction": ["LONG"] * 2}
    pd.DataFrame(rows).to_parquet(tmp_path / "AAPL.parquet")
    assert len(load(tmp_path)) == 1                                  # the default
    assert len(load(tmp_path, include_held_out=True)) == 2           # the machinery


# ---------------------------------------------------------------- opening it

def test_the_window_cannot_be_opened_by_accident():
    frame = signals([-1, 1])
    with pytest.raises(Sealed):
        held_out(frame)
    with pytest.raises(Sealed):
        held_out(frame, reason="curious")                   # a reason is not enough
    with pytest.raises(Sealed):
        held_out(frame, confirm=True)                       # nor is a confirmation


def test_a_refused_opening_leaves_no_trace():
    with pytest.raises(Sealed):
        held_out(signals([1]), reason="nope")
    assert openings() == []


def test_an_opening_is_recorded_before_the_rows_are_handed_over():
    rows = held_out(signals([-1, 1, 2]), reason="the pre-registered test", confirm=True)
    assert len(rows) == 2
    written = openings()
    assert len(written) == 1
    assert "the pre-registered test" in written[0] and "| 2 |" in written[0]


def test_the_ledger_only_ever_grows():
    record("first", 10)
    record("second", 20)
    lines = openings()
    assert len(lines) == 2 and "first" in lines[0] and "second" in lines[1]


def test_the_ledger_says_which_code_looked():
    record("with a commit", 5)
    columns = [cell.strip() for cell in openings()[0].strip("|").split("|")]
    assert re.fullmatch(r"[0-9a-f]{12}(\+dirty)?|no-git", columns[2]), columns


def test_an_untouched_holdout_reports_itself_as_untouched():
    assert openings() == []


# ---------------------------------------------------------------- held-out symbols

def test_a_held_out_symbol_is_withheld_whatever_its_dates(monkeypatch):
    monkeypatch.setattr(out_of_sample, "HOLDOUT",
                        {**out_of_sample.HOLDOUT, "symbols": ["zzzz"]})
    frame = signals([-10, -5]).assign(symbol=["AAPL", "ZZZZ"])
    studied, withheld = split(frame)
    assert list(studied["symbol"]) == ["AAPL"]          # both are before the seal
    assert list(withheld["symbol"]) == ["ZZZZ"]         # and one is still held out


def test_with_no_held_out_symbols_only_the_dates_decide(monkeypatch):
    monkeypatch.setattr(out_of_sample, "HOLDOUT", {**out_of_sample.HOLDOUT, "symbols": []})
    assert out_of_sample.sealed_symbols() == set()
    frame = signals([-1, 1]).assign(symbol=["AAPL", "AAPL"])
    studied, withheld = split(frame)
    assert len(studied) == 1 and len(withheld) == 1


def test_every_held_out_symbol_is_downloadable_and_has_a_sector():
    """A name we never look at still has to be a real, mapped, downloaded name.

    Held out means unread, not absent: the sweep has to produce its trades for
    the test to have anything to read when the seal is finally broken. A
    held-out symbol missing from the download universe would leave the holdout
    quietly empty, and nothing would say so until the test came back with no
    rows.
    """
    from core.config import CONFIG
    from data.sector_map import unmapped

    held = list(CONFIG["backtest"]["out_of_sample"]["symbols"])
    universe = set(CONFIG["history"]["symbols"])
    assert held, "the claims in docs/hypotheses.md have no clean holdout without these"
    assert set(held) <= universe, f"held out but never downloaded: {sorted(set(held) - universe)}"
    assert not unmapped(held), "an unmapped symbol is refused by the risk engine and never trades"


def test_the_seen_universe_is_still_large_enough_to_cluster():
    from core.config import CONFIG

    held = set(CONFIG["backtest"]["out_of_sample"]["symbols"])
    seen = [s for s in CONFIG["history"]["symbols"] if s not in held]
    assert len(seen) >= 20        # the plan's own floor for the in-sample universe


# ---------------------------------------------------------------- no back doors

def test_no_analysis_reads_the_sweep_folder_around_the_seal():
    """Only the sealing machinery may read the parquet files directly."""
    allowed = {"analysis/sweep_report.py", "analysis/backtest_sweep.py",
               "analysis/out_of_sample.py"}
    offenders = []
    for path in sorted((ROOT / "analysis").rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if name in allowed:
            continue
        tree = ast.parse(path.read_text(), name)
        for node in ast.walk(tree):
            callee = getattr(getattr(node, "func", None), "attr", None)
            if isinstance(node, ast.Call) and callee == "read_parquet":
                offenders.append(f"{name}:{node.lineno}")
    assert not offenders, (
        "These read the sweep files directly and so bypass the holdout. Go through "
        f"analysis.sweep_report.load, which withholds it by default: {offenders}")


def test_the_pre_registration_exists_and_names_every_claim():
    text = (ROOT / "docs" / "hypotheses.md").read_text()
    assert all(claim in text for claim in ("H1", "H2", "H3", "H4"))
    assert "frozen" in text                      # adding a claim later voids the test
    # The contamination has to stay written down: the date window is not a valid
    # test of these four, and a reader who misses that would trust the wrong number.
    assert "contaminated for H1" in text
