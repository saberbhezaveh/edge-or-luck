"""The report renders the structure; it never works a number out for itself.

Two renderers that each compute the same figure are two renderers that can
disagree, and the one nobody is looking at is the one that goes wrong. So the
HTML page and the terminal report are fed the SAME structure from
`analysis/portfolio.py::assemble`, and these tests hold that: the figures in the
page are the figures in the structure, character for character.

The rest is about what the page must carry even when nobody wants to read it --
the rules the simulation could not apply, the borrow it assumed, the seal, the
rising bar, the stress rows having no error bars, and the calibration curve
being blocked. A report that quietly drops its caveats is a worse artefact than
no report, because it reads as though there were none.
"""
import ast
import re
from pathlib import Path

import pandas as pd
import pytest

from analysis import portfolio
from reports import backtest_report as report
from reports import charts

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = pd.bdate_range("2024-01-02", periods=40, tz="UTC")


def curve(equities):
    return pd.DataFrame({"date": list(SESSIONS[:len(equities)]), "equity": equities,
                         "realized": [0.0] * len(equities),
                         "exposure": [0.05] * len(equities),
                         "positions": [1] * len(equities), "orders": [1] * len(equities)})


@pytest.fixture
def result():
    """The smallest structure `render` accepts, with figures easy to spot."""
    equities = [100_000.0 - 20 * i for i in range(40)]
    closed = pd.DataFrame({
        "symbol": ["AAA", "BBB"], "direction": ["LONG", "SHORT"],
        "opened": [SESSIONS[0], SESSIONS[1]], "closed": [SESSIONS[1], SESSIONS[2]],
        "shares": [10, 20], "profit": [-400.0, -380.0], "cost": [11.0, 13.0]})
    return {
        "equity": 100_000.0, "symbols": ["AAA", "BBB"],
        "numbers": {"offered": 500, "approved": 120, "refused": 380, "filled": 2,
                    "start": 100_000.0, "end": 99_220.0, "return_pct": -0.78,
                    "cagr_pct": -4.44, "max_drawdown_pct": -0.78, "days": 40,
                    "years": 0.15, "busiest": 3, "mean_exposure_pct": 5.0,
                    "peak_exposure_pct": 9.0, "median_positions": 1.0, "idle_days": 7,
                    "deployed_pct": 1.0, "median_notional": 4_872.0,
                    "curve": curve(equities)},
        "closed": closed, "taken": pd.DataFrame({"notional": [4872.0]}),
        "refusals": pd.DataFrame({"rule": ["overtrading"] * 300 + ["liquidity"] * 80}),
        "offered": 500, "metrics": None, "missing_rate": "no risk-free on disk",
        "benchmarks": None, "stress": None, "monte_carlo": None,
        "withheld": {"correlation": "needs the rolling matrix"},
        "seal": {"starts": "2026-01-01", "symbols": ["ZZZ"], "openings": 0,
                 "intact": True, "why": "the claims need unseen symbols"},
        "searching": {"trials": 302, "bar": 3.76, "luck_floor": 2.90},
        "generated_at": pd.Timestamp("2026-10-05 12:00", tz="UTC"),
    }


# ------------------------------------------- the page says what the structure says

def test_the_headline_figures_are_the_structure_s_figures(result):
    page = report.render(result)
    assert "-0.78%" in page                      # the return, as given
    assert "$100,000" in page and "$99,220" in page
    assert "4,872" in page                       # the median position
    assert "302" in page and "3.76" in page      # the bar, as given


def test_the_refusal_counts_are_not_recounted(result):
    page = report.render(result)
    assert "300" in page and "80" in page
    assert "380" in page                          # and their total, from `numbers`


def test_the_loss_is_named_as_the_spread_with_the_real_totals(result):
    page = report.render(result)
    assert "$24" in page                          # total cost paid, 11 + 13
    assert "$780" in page                         # total loss, 400 + 380


def test_a_missing_rate_is_said_out_loud_and_never_defaulted_to_zero(result):
    page = report.render(result)
    assert "no risk-free on disk" in page
    assert "not defaulted to a risk-free of" in page.replace("\n", " ")


def test_every_closed_position_reaches_the_table(result):
    page = report.render(result)
    assert "AAA" in page and "BBB" in page
    assert page.count("<tr>") >= len(result["closed"])


# --------------------------------------------------- the caveats travel with it

@pytest.mark.parametrize("must_say", [
    "upper bound",                    # the approval rate is bounded, not measured
    "easy to borrow",                 # the one assumption
    "needs the rolling matrix",       # the withheld rule, by name
    "INTACT",                         # the seal
    "searches have been run",         # the rising bar
    "trials-ledger",                  # where they are all listed
])
def test_the_page_carries_what_the_numbers_do_not_prove(result, must_say):
    assert must_say in report.render(result)


def test_the_stress_warnings_appear_whenever_the_stress_table_does(result):
    result["stress"] = [{"name": "the worst fall in SPY", "days": [SESSIONS[0].date()],
                         "move_pct": -24.5,
                         "account": {"sessions": 1, "trades": 5, "profit": -349.0,
                                     "profit_pct": -0.349, "expectancy": -70.0,
                                     "worst_session": -0.2}}]
    page = report.render(result)
    assert "no error bars" in page
    assert "not a sign in R" in page
    assert "NO INFORMATION" in page               # 5 trades is below the floor
    assert "2020" in page                         # the window the data cannot reach


def test_a_report_with_no_stress_rows_does_not_invent_the_section(result):
    assert "no error bars" not in report.render(result)


# ------------------------------------------------------- self-contained, really

@pytest.mark.parametrize("forbidden", ["http://", "https://", "<script src", "@import",
                                       "fonts.googleapis", "url("])
def test_the_file_reaches_for_nothing(result, forbidden):
    assert forbidden not in report.render(result)


def test_the_page_is_one_file_with_its_own_styles(result):
    page = report.render(result)
    assert page.startswith("<!doctype html>")
    assert "<style>" in page and "</html>" in page


# --------------------------------------------------------------- the chart forms

def test_a_line_chart_draws_every_point_it_is_given():
    values = [float(i) for i in range(50)]
    svg = charts.lines(list(SESSIONS[:40]) + list(SESSIONS[:10]),
                       [("a", 1, values)], "t")
    assert svg.count("L") >= len(values) - 1


def test_the_deepest_label_stays_inside_the_plot_when_the_fall_is_at_the_end():
    # The bug this guards: the deepest drawdown is usually near the end of the
    # series, and the label ran off the right edge and was clipped to "-2".
    falling = [-float(i) for i in range(40)]
    svg = charts.area_below_zero(list(SESSIONS), falling, "t")
    label = re.search(r'<text class="direct"[^>]*text-anchor="(\w+)"', svg)
    assert label and label.group(1) == "end"
    for x in re.findall(r'<text class="direct" x="([\d.]+)"', svg):
        assert float(x) <= charts.PLOT["width"] - charts.PLOT["right"]


def test_the_axis_decimals_follow_the_step_and_never_print_two_zeroes():
    # A step of 0.5 printed two different gridlines as "+0%" and "-0%".
    svg = charts.columns_by_sign([("2024", -0.6), ("2025", -1.1)], "t")
    ticks = re.findall(r'<text class="tick"[^>]*>([^<]+)</text>', svg)
    assert len([tick for tick in ticks if tick in ("+0%", "-0%")]) == 0
    assert len(set(ticks)) == len(ticks)          # no gridline label repeats


def test_a_histogram_marks_the_observed_value_inside_its_own_range():
    svg = charts.histogram([float(i) for i in range(100)], "t", observed=50.0,
                           observed_label="ours")
    assert 'class="observed"' in svg and "ours" in svg


def test_every_mark_carries_its_value_so_hover_is_not_the_only_way_to_read_it():
    svg = charts.rows_of_bars([("overtrading", 15393)], "t")
    assert "<title>" in svg                        # the hover text
    assert 'class="direct"' in svg                 # and the printed label


# -------------------------------------------------- the report computes nothing

FORBIDDEN_IN_REPORTS = ("simulate", "evaluate_trade", "report")


def test_the_report_package_never_works_a_number_out_for_itself():
    """`reports/` may format and draw. The moment it computes, it can disagree."""
    offenders = []
    for path in sorted((ROOT / "reports").rglob("*.py")):
        tree = ast.parse(path.read_text(), str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if name in ("simulate", "evaluate_trade", "assemble") \
                    and path.name != "backtest_report.py":
                offenders.append(f"{path.name}:{node.lineno} calls {name}()")
            if name == "report" and getattr(getattr(node.func, "value", None), "id", "") in (
                    "metrics", "monte_carlo", "stress", "under"):
                offenders.append(f"{path.name}:{node.lineno} recomputes {name}()")
    assert not offenders, offenders


def test_assemble_is_called_once_and_only_from_the_command():
    source = (ROOT / "reports" / "backtest_report.py").read_text()
    assert source.count("portfolio.assemble(") == 1


def test_by_year_is_shared_rather_than_recomputed(result):
    rows = portfolio.by_year(result["numbers"]["curve"])
    page = report.render(result)
    for row in rows:
        assert str(row["year"]) in page


# ------------------------------------------------- the calibration curve, and its language

def test_a_report_with_no_calibration_says_so_rather_than_drawing_nothing(result):
    page = report.render(result)
    assert "know when it knows" in page
    assert "No band had enough trades" in page


def test_the_calibration_curve_carries_the_counts_and_refuses_to_be_misread(result):
    from analysis import calibration
    from tests.test_calibration import ladder

    result["calibration"] = calibration.measure(ladder())
    page = report.render(result)
    assert "not a probability" in page                 # what kind of curve it is
    assert "LOW is refused outright" in page           # the end never traded
    assert "brains/technical.py" in page               # the other confidence
    assert "must never be averaged" in page
    assert "symbols" in page and "days" in page        # the per-band counts
    assert "60" in page                                # ... and a real bucket count


def test_the_band_labels_are_readable_rather_than_pandas_float_noise(result):
    from analysis import calibration
    from tests.test_calibration import ladder

    result["calibration"] = calibration.measure(ladder())
    page = report.render(result)
    assert "0000000" not in page                       # "(25.058999999999997, 44.0]"
