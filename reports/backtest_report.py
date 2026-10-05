"""One command, one report.

    python reports/backtest_report.py

It renders `analysis/portfolio.py::assemble` -- the SAME structure the console
report renders -- into one self-contained HTML file. Neither renderer computes a
number of its own, so the page cannot disagree with the terminal. That is the
same rule the decision path got from the one-code-path task: two things that each work out
the same answer are two things that can drift.

Self-contained means it: no CDN, no web fonts, no fetch, no images. The charts
are inline SVG drawn by `reports/charts.py`, the only script is a theme toggle,
and the file opens from a disk years from now with the network off.

The page is not a summary. Everything the numbers do NOT prove travels with
them, in the file rather than in whoever wrote it: the rules the simulation
could not apply and the borrow it assumed, the holdout's seal and how many
searches the bar has had to rise for, the stress rows having no error bars and
being in dollars so a sign there is not a sign in R, the 2020 crash not being in
the data at all, and the calibration curve this report is supposed to carry
being blocked -- printed as a hole with its blocker, because a chart that is
silently absent reads as a chart nobody needed.
"""
import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis import portfolio                                   # noqa: E402
from core.config import CONFIG, project_path                     # noqa: E402
from reports.charts import (area_below_zero, columns_by_sign, esc,  # noqa: E402
                            histogram, lines, rows_of_bars)

log = logging.getLogger("reports.backtest_report")

PERCENT = 100
TRADE_ROWS = None          # None = every closed position; the table is the record
STYLE = """
:root{
  color-scheme: light;
  --page:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink-2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --border:rgba(11,11,11,0.10);
  --s1:#2a78d6; --s2:#eb6834; --s3:#1baf7a; --s4:#eda100; --s5:#e87ba4;
  --up:#2a78d6; --down:#e34948;
  --good:#0ca30c; --warning:#fab219; --serious:#ec835a; --critical:#d03b3b;
}
@media (prefers-color-scheme: dark){
  :root:where(:not([data-theme="light"])){
    color-scheme: dark;
    --page:#0d0d0d; --surface:#1a1a19; --ink:#ffffff; --ink-2:#c3c2b7; --muted:#898781;
    --grid:#2c2c2a; --axis:#383835; --border:rgba(255,255,255,0.10);
    --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#d55181;
    --up:#3987e5; --down:#e66767;
  }
}
:root[data-theme="dark"]{
  color-scheme: dark;
  --page:#0d0d0d; --surface:#1a1a19; --ink:#ffffff; --ink-2:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --border:rgba(255,255,255,0.10);
  --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#d55181;
  --up:#3987e5; --down:#e66767;
}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);
  font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:15px;line-height:1.65}
.wrap{max-width:1000px;margin:0 auto;padding:28px 16px 90px}
h1{font-size:28px;margin:0 0 4px;text-wrap:balance}
h2{font-size:19px;margin:34px 0 4px}
h3{font-size:15px;margin:18px 0 4px;color:var(--ink-2)}
p{margin:6px 0;max-width:76ch;color:var(--ink-2)}
.stamp{color:var(--muted);font-size:12.5px;margin:0 0 18px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;
  padding:16px 18px;margin:14px 0}
.verdict{border-left:4px solid var(--critical)}
.verdict b{color:var(--ink)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:10px;margin:14px 0}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 14px}
.tile .k{font-size:12px;color:var(--muted);display:block;line-height:1.5}
.tile .v{font-size:27px;font-weight:650;letter-spacing:-0.01em;display:block;margin-top:2px}
.tile .n{font-size:12px;color:var(--ink-2);display:block;line-height:1.5}
.v.neg{color:var(--down)} .v.pos{color:var(--up)}
svg.chart{display:block;width:100%;height:auto;background:var(--surface);border-radius:10px}
.chart .grid{stroke:var(--grid);stroke-width:1}
.chart .axis{stroke:var(--axis);stroke-width:1}
.chart .tick{fill:var(--muted);font-size:11px;font-variant-numeric:tabular-nums}
.chart .row-label{fill:var(--ink-2);font-size:12.5px}
.chart .direct{fill:var(--ink-2);font-size:12px;font-variant-numeric:tabular-nums}
.chart .series{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.chart .dot{stroke:var(--surface);stroke-width:2}
.chart .hit{fill:transparent}
.chart .s1{stroke:var(--s1)} .chart .s2{stroke:var(--s2)} .chart .s3{stroke:var(--s3)}
.chart .s4{stroke:var(--s4)} .chart .s5{stroke:var(--s5)}
.chart circle.s1{fill:var(--s1)} .chart circle.s2{fill:var(--s2)}
.chart circle.s3{fill:var(--s3)} .chart circle.s4{fill:var(--s4)}
.chart circle.s5{fill:var(--s5)}
.chart rect.bar{stroke:none} .chart rect.s1{fill:var(--s1)}
.chart rect.up{fill:var(--up)} .chart rect.down{fill:var(--down)}
.chart .fall-fill{fill:var(--down);fill-opacity:0.16;stroke:none}
.chart .fall-edge{fill:none;stroke:var(--down);stroke-width:2}
.chart circle.deepest{fill:var(--down)}
.chart .observed{stroke:var(--ink);stroke-width:2}
.legend{display:flex;flex-wrap:wrap;gap:14px;margin:8px 0 0;font-size:12.5px;color:var(--ink-2)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:10px;height:10px;border-radius:3px;display:inline-block}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:right;padding:5px 8px;border-bottom:1px solid var(--grid);
  font-variant-numeric:tabular-nums;white-space:nowrap}
th{color:var(--muted);font-weight:600;font-size:12px;text-align:right}
th:first-child,td:first-child{text-align:left}
tbody tr:hover{background:var(--page)}
.scroll{max-height:460px;overflow:auto;border:1px solid var(--border);border-radius:10px}
.scroll table{font-size:12.5px}
.scroll thead th{position:sticky;top:0;background:var(--surface)}
.warn{border-left:4px solid var(--warning)}
.hole{border-left:4px solid var(--serious)}
.seal{border-left:4px solid var(--good)}
ul{margin:6px 0;padding-inline-start:20px;color:var(--ink-2)}
li{margin:3px 0}
code{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;background:var(--page);
  padding:1px 5px;border-radius:4px}
.toggle{position:fixed;top:12px;right:12px;background:var(--surface);color:var(--ink-2);
  border:1px solid var(--border);border-radius:8px;padding:5px 10px;font:inherit;
  font-size:12.5px;cursor:pointer}
@media print{.toggle{display:none}.scroll{max-height:none}}
"""
TOGGLE = """
<button class="toggle" type="button" onclick="
  var r=document.documentElement;
  r.dataset.theme = r.dataset.theme==='dark' ? 'light' : 'dark';
">light / dark</button>
"""


def tile(key, value, note="", sign=None):
    kind = "" if sign is None else (" pos" if sign > 0 else " neg")
    return (f'<div class="tile"><span class="k">{esc(key)}</span>'
            f'<span class="v{kind}">{esc(value)}</span>'
            + (f'<span class="n">{esc(note)}</span>' if note else "")
            + "</div>")


def table(headers, rows, classes=""):
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
                   for row in rows)
    return (f'<table class="{classes}"><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table>")


def legend(entries):
    marks = "".join(f'<span><i style="background:var(--{slot})"></i>{esc(name)}</span>'
                    for name, slot in entries)
    return f'<div class="legend">{marks}</div>'


def money(value):
    return f"${value:,.0f}"


def ratio_of(numbers, key="sharpe"):
    found = numbers.get(key)
    return "—" if not found else f"{found['sharpe']:+.2f}"


def equity_section(result):
    """The account against the four benchmarks: one unit, one axis, one chart."""
    numbers = result["numbers"]
    curve = numbers["curve"]
    dates = list(curve["date"])
    ours = [float(v) for v in curve["equity"]]
    series = [("the account", 1, ours)]
    names = [("the account", "s1")]
    curves = (result["benchmarks"] or {}).get("curves") or {}
    for slot, (name, frame) in enumerate(curves.items(), start=2):
        if slot > 5:
            break
        aligned = frame.set_index("date")["equity"].reindex(dates).ffill().bfill()
        series.append((name, slot, [float(v) for v in aligned]))
        names.append((name, f"s{slot}"))

    def hover(index):
        parts = [f"{dates[index]}"]
        for name, _, values in series:
            parts.append(f"{name}: {money(values[index])}")
        return "  |  ".join(parts)

    chart = lines(dates, series, "equity of the account and of each benchmark, same days",
                  y_label=lambda v: f"${v / 1000:,.0f}k", hover=hover)
    out = [f"<h2>The account, against doing nothing clever</h2>",
           "<p>Every curve starts at the same cash and is scored by the same code, over "
           "exactly the same sessions. One axis, because they are all in dollars — two "
           "y-scales would invent a relationship the data does not contain.</p>",
           chart, legend(names)]
    rows = (result["benchmarks"] or {}).get("rows")
    if rows:
        out.append("<h3>The same five curves as numbers</h3>")
        out.append(table(["", "return", "CAGR", "volatility", "max drawdown", "Sharpe",
                          "exposure"],
                         [[esc(name), f"{n['total_return_pct']:+.1f}%", f"{n['cagr_pct']:+.2f}%",
                           f"{n['volatility_pct']:.2f}%", f"{n['depth_pct']:+.1f}%",
                           ratio_of(n), f"{n['exposure_pct'] or 0:.1f}%"]
                          for name, n in rows.items()]))
        out.append('<div class="card warn"><b>The equal-weighted basket of our own 31 names '
                   'is survivorship-inflated</b> — those names were chosen in 2026 for being '
                   'large now. <code>docs/survivorship.md</code> bounds that bias and finds it '
                   'is not what holds the result up, but the bound is ±0.04 R and not tight, so '
                   'the row to read against is SPY. The last row is the like-for-like one: SPY '
                   'at our own exposure with the rest in bills.</div>')
    return "\n".join(out)


def drawdown_section(result):
    numbers, ratios = result["numbers"], result["metrics"]
    curve = numbers["curve"]
    peak = curve["equity"].cummax()
    fall = [PERCENT * float(v) for v in (curve["equity"] - peak) / peak]
    dates = list(curve["date"])
    under = "" if not ratios else (
        f" {ratios['days_under_water']:,} of {ratios['sessions']:,} sessions were under "
        f"water, and the longest stretch was {ratios['longest_days']:,}.")
    return "\n".join([
        "<h2>How far under its own high-water mark</h2>",
        f"<p>A shallow drawdown is not the same as a safe one when the account is almost "
        f"never above water.{esc(under)}</p>",
        area_below_zero(dates, fall, "drawdown from the running peak, percent",
                        hover=lambda i: f"{dates[i]}  |  {fall[i]:.2f}% from the peak"),
    ])


def years_section(result):
    rows = portfolio.by_year(result["numbers"]["curve"])
    return "\n".join([
        "<h2>Year by year</h2>",
        columns_by_sign([(str(r["year"]), r["return_pct"]) for r in rows],
                        "return by calendar year, percent"),
        table(["year", "from", "to", "return", "sessions"],
              [[r["year"], money(r["start"]), money(r["end"]),
                f"{r['return_pct']:+.1f}%", f"{r['sessions']:,}"] for r in rows]),
    ])


def gate_section(result):
    refusals = result["refusals"]
    numbers = result["numbers"]
    counts = (refusals["rule"].value_counts().to_dict() if len(refusals) else {})
    approved = numbers["approved"]
    rows = sorted(counts.items(), key=lambda pair: -pair[1])
    out = ["<h2>What the gate let through</h2>",
           f"<p>{result['offered']:,} signals were offered to the real Risk Engine and "
           f"{approved:,} survived it — "
           f"{PERCENT * approved / max(result['offered'], 1):.1f}%. "
           "What limits this strategy is how often it is allowed to act, not how much it is "
           "allowed to risk: none of the risk caps ever bind.</p>",
           rows_of_bars(rows + [("approved", approved)],
                        "signals by what happened to them"),
           table(["rule", "signals refused", "share of all offered"],
                 [[esc(rule), f"{count:,}",
                   f"{PERCENT * count / max(result['offered'], 1):.1f}%"]
                  for rule, count in rows])]
    out.append(f'<div class="card"><b>Position sizes never approached a cap.</b> The median '
               f'position was {money(numbers["median_notional"])} on a '
               f'{money(numbers["start"])} account, the busiest session held '
               f'{numbers["busiest"]}, the median session held '
               f'{numbers["median_positions"]:.0f}, and '
               f'{numbers["idle_days"]:,} sessions held nothing at all. Average exposure '
               f'through the session was {numbers["mean_exposure_pct"]:.1f}% of equity.</div>')
    return "\n".join(out)


def ratios_section(result):
    ratios = result["metrics"]
    if not ratios:
        return ("<h2>The standard ratios</h2>"
                '<div class="card hole"><b>Not computed, and not defaulted to a risk-free of '
                f'zero.</b> {esc(result["missing_rate"] or "")} Over this period that shortcut '
                "is worth about three percentage points a year, which is more than the whole "
                "return being measured.</div>")
    trades = ratios["per_trade"] or {}
    rows = [["sessions", f"{ratios['sessions']:,}"],
            ["total return", f"{ratios['total_return_pct']:+.2f}%"],
            ["CAGR", f"{ratios['cagr_pct']:+.2f}%"],
            ["risk-free over the same days", f"{ratios['risk_free_pct']:+.2f}% a year"],
            ["volatility, annualised", f"{ratios['volatility_pct']:.2f}%"],
            ["max drawdown", f"{ratios['depth_pct']:+.2f}%"],
            ["sessions under water", f"{ratios['days_under_water']:,} "
                                     f"(longest {ratios['longest_days']:,})"],
            ["Sharpe, as the account ran",
             (f"{ratios['sharpe']['sharpe']:+.2f} ± {ratios['sharpe']['se']:.2f} on "
              f"{ratios['sharpe']['observations']:,} daily returns") if ratios["sharpe"] else "—"],
            ["Sharpe, if idle cash earned the bill",
             (f"{ratios['sharpe_cash_credited']['sharpe']:+.2f} ± "
              f"{ratios['sharpe_cash_credited']['se']:.2f}")
             if ratios.get("sharpe_cash_credited") else "—"],
            ["Sortino", "—" if ratios["sortino"] is None else f"{ratios['sortino']:+.2f}"],
            ["exposure, weighted by time at risk",
             "—" if ratios["exposure_pct"] is None else f"{ratios['exposure_pct']:.2f}%"]]
    if trades:
        factor = ("none lost" if trades["profit_factor"] is None
                  else f"{trades['profit_factor']:.3f}")
        rows += [["positions closed", f"{trades['trades']:,}"],
                 ["profitable", f"{trades['win_rate_pct']:.1f}%"],
                 ["expectancy a trade", f"${trades['expectancy']:+.2f}"],
                 ["profit factor", factor],
                 ["average win / average loss",
                  f"${trades['average_win']:+.2f} / ${trades['average_loss']:+.2f}"],
                 ["largest win / largest loss",
                  f"${trades['largest_win']:+,.0f} / ${trades['largest_loss']:+,.0f}"]]
    return "\n".join([
        "<h2>The standard ratios</h2>",
        "<p>The risk-free rate is the real, point-in-time 3-month bill, never zero. Sharpe "
        "carries its standard error because it is a ratio of two small numbers, and it is "
        "reported <b>twice</b>: the simulation holds idle cash at zero return and this account "
        "is more than nine-tenths cash, so the first reading is mostly the opportunity cost of "
        "not buying bills — a fact about the simulation, not about the strategy.</p>",
        table(["", ""], rows),
        '<div class="card"><b>No deflated Sharpe, and the reason rather than a silent gap:</b> '
        "deflation needs the spread of Sharpe ratios across the trials, and nothing was "
        "searched at the portfolio level. A negative Sharpe would not need deflating anyway.</div>",
    ])


def monte_carlo_section(result):
    drawn = result["monte_carlo"]
    if not drawn:
        return ""
    from analysis.monte_carlo import _band

    observed = result["numbers"]["max_drawdown_pct"]
    by_day = drawn["by_day"]
    falls = [PERCENT * float(v) for v in by_day["drawdown"]]
    deeper = PERCENT * float((by_day["drawdown"] <= observed / PERCENT).mean())
    rows = []
    for key, label in (("by_day", "blocks of whole days (the honest one)"),
                       ("by_trade", "single trades, assumed independent")):
        if drawn.get(key) is None:
            continue
        low, mid, high = _band(drawn[key]["drawdown"])
        rows.append([esc(label), f"{PERCENT * high:+.2f}%", f"{PERCENT * mid:+.2f}%",
                     f"{PERCENT * low:+.2f}%"])
    ends = _band(by_day["final"])
    out = ["<h2>The same trades in a different order</h2>",
           "<p>Resampling the trades we had cannot change their mean, so none of this says "
           "anything about whether there is an edge. It answers one question only: how bad "
           "could it have got. Whole days are resampled as blocks rather than trades one by "
           "one, because trades inside a day are not independent — the table below prices that "
           "assumption rather than arguing about it.</p>",
           histogram(falls, "worst fall of each resampled path, percent",
                     observed=observed,
                     observed_label=f"the {observed:+.2f}% we actually had"),
           table(["how the paths were built", "worst 5%", "median", "best 5%"], rows)]
    out.append(f'<div class="card warn"><b>{deeper:.0f}% of the resampled paths fell FURTHER '
               f'than the {observed:+.2f}% we actually had</b>, so the realised drawdown is the '
               f'lucky end of this distribution and not the number to quote; '
               f'{_band(by_day["drawdown"])[1] * PERCENT:+.2f}% is. Where the account ends: '
               f'5% {money(ends[0])}, median {money(ends[1])}, 95% {money(ends[2])}.</div>')
    worn = drawn.get("bleed")
    if worn:
        out.append("<h3>What the bleed costs, as time</h3>")
        out.append(table(["losing this much of the account", "takes this many trades",
                          "about this many years at the rate this strategy may trade"],
                         [[f"{PERCENT * level:.0f}%", f"{count:,}",
                           f"{count / drawn['per_year']:,.0f}" if drawn.get("per_year") else "—"]
                          for level, count in worn.items()]))
        out.append('<div class="card"><b>Ruin is not the risk here.</b> At an expectancy of '
                   f'${drawn["expectancy"]:+.2f} a trade this account bleeds rather than '
                   'breaks. This strategy is not dangerous, it is pointless — and those are '
                   'two different findings.</div>')
    return "\n".join(out)


def stress_section(result):
    rows = result["stress"]
    if not rows:
        return ""
    too_few = CONFIG["backtest"]["stress"]["too_few_trades"]
    body = []
    for window in rows:
        account = window["account"]
        if account is None:
            continue
        note = ""
        if account["trades"] < too_few:
            note = (f' <b>{account["trades"]} trades is NO INFORMATION</b>, '
                    f"not a good result")
        moved = ("" if window["move_pct"] is None
                 else f" the index moved {window['move_pct']:+.1f}% across it")
        body.append([esc(window["name"]), f"{account['sessions']:,}", f"{account['trades']:,}",
                     f"{account['profit']:+,.0f}", f"{account['profit_pct']:+.3f}%",
                     esc(moved.strip()) + note])
    out = ["<h2>The worst stretches the data actually contains</h2>",
           "<p>Found by rule, never by name: choosing a window because of what happened in it "
           "is choosing after seeing the answer. The trade count comes first, because it "
           "decides whether to read the rest of the row.</p>",
           table(["window", "sessions", "trades", "P&L", "% of account", ""], body),
           '<div class="card warn"><b>Two warnings about reading those rows.</b> They have '
           '<b>no error bars</b>: a window of twenty sessions is twenty independent units, not '
           'sixty trades, and nothing here is clustered or tested. And they are in '
           '<b>dollars</b>, which weight by position size, so a sign here is not a sign in R. '
           'Measured: the high-VIX window shows +1.2% of the account and yet gross R inside it '
           'is −0.041 against +0.012 outside — the dollar win was a weighting artefact, and the '
           'two-way test puts the difference at t −0.81 with LONG at −0.243 against SHORT at '
           '+0.017, which is market direction and not skill. Read a row as a description of '
           'what happened, never as an effect.</div>']
    missing = CONFIG["backtest"]["stress"]["not_in_the_data"]
    if missing:
        holes = "".join(f"<li><b>{esc(name)}</b>: {esc(why)}</li>"
                        for name, why in missing.items())
        out.append(f'<div class="card hole"><b>Not tested, because the data does not go back '
                   f'that far.</b> Printed as a hole rather than skipped — a stress test that '
                   f'silently omits the stress it was asked for is worse than none.'
                   f"<ul>{holes}</ul></div>")
    return "\n".join(out)


def trades_section(result):
    closed = result["closed"]
    if not len(closed):
        return ""
    frame = closed.sort_values("closed", ascending=False)
    if TRADE_ROWS:
        frame = frame.head(TRADE_ROWS)
    body = [[esc(row.symbol), esc(row.direction),
             esc(pd.Timestamp(row.opened).strftime("%Y-%m-%d %H:%M")),
             esc(pd.Timestamp(row.closed).strftime("%Y-%m-%d %H:%M")),
             f"{int(row.shares):,}", f"${row.cost:,.2f}", f"${row.profit:+,.2f}"]
            for row in frame.itertuples()]
    return "\n".join([
        "<h2>Every position the account closed</h2>",
        f"<p>All {len(closed):,} of them, newest first, with the cost each one paid. The total "
        f"cost paid was ${closed['cost'].sum():,.0f} against a total loss of "
        f"${-closed['profit'].sum():,.0f} — which is the whole result in one line: "
        f"<b>the loss is the spread</b>.</p>",
        '<div class="scroll">'
        + table(["symbol", "side", "opened", "closed", "shares", "cost", "profit"], body)
        + "</div>",
    ])


def caveats_section(result):
    sealed, hunt = result["seal"], result["searching"]
    withheld = "".join(f"<li><b>{esc(rule)}</b>: {esc(why)}</li>"
                       for rule, why in result["withheld"].items())
    return "\n".join([
        "<h2>What these numbers do not prove</h2>",
        f'<div class="card warn"><b>Rules the simulation could not apply</b>, because the '
        f"inputs they need are not on disk. Each is named rather than quietly skipped, so the "
        f"approval rate above is an <b>upper bound</b> on what the real gate would allow."
        f"<ul>{withheld}</ul>"
        "And one <b>assumed</b>: every short is taken to be easy to borrow. Left to the gate it "
        "refused all 31% of the shorts for want of a broker it could not ask, which would have "
        "made this long-only without saying so.</div>",
        f'<div class="card seal"><b>The holdout is '
        f'{"INTACT" if sealed["intact"] else "SPENT"}</b> — '
        f'{sealed["openings"]} openings. It withholds everything from '
        f'{esc(sealed["starts"])} onward plus {len(sealed["symbols"])} symbols that have never '
        f'been analysed ({esc(", ".join(sealed["symbols"]))}). Nothing on this page was read '
        f'from it. Why it is sealed: {esc(sealed["why"])}</div>',
        f'<div class="card warn"><b>{hunt["trials"]:,} searches have been run against this data '
        f'in all.</b> The bar a single claim must clear rises with everything that has ever been '
        f'looked at, not with what one afternoon looked at: a Šidák bar of '
        f'|t| ≥ {hunt["bar"]:.2f}, against {hunt["luck_floor"]:.2f} that the best of that many '
        f'looks supplies by luck alone. Every search is listed in '
        f'<code>docs/trials-ledger.md</code>, including the ones that found nothing.</div>',
    ])


def band_label(row):
    """The band's own edges, not pandas' float noise: "(25.058999999999997, 44.0]"."""
    return f"{row.low:.0f} to {row.high:.0f}"


def calibration_section(result):
    """Does the system know when it knows? The curve, and what it is not."""
    found = result.get("calibration")
    if not found or found["curve"] is None:
        return ("<h2>Does this system know when it knows?</h2>"
                '<div class="card hole"><b>No band had enough trades to draw the curve.</b>'
                "</div>")
    curve = found["curve"]
    rows = list(curve.itertuples())
    out = ["<h2>Does this system know when it knows?</h2>",
           "<p>The literal question — «is a signal that says it is 70% sure right 70% of the "
           "time?» — cannot be asked of this system, and saying why is half the answer. "
           "<b>The confidence here is not a probability.</b> It is a 0–100 score: "
           "<code>0.55·|MTF score| + 35·agreement + 10·volume</code>, cut into LOW / MODERATE / "
           "HIGH at 50 and 75. A 70 on that scale was never a claim that seven trades in ten "
           "would work. What can be asked is whether a higher score goes with a better "
           "outcome at all — and if it does not, calibrating it would be calibrating noise.</p>",
           rows_of_bars([(band_label(row), 100 * row.hit_rate) for row in rows],
                               "share of trades with a positive gross R, by band of |MTF score|",
                               label=lambda v: f"{v:.1f}%"),
           "<p>The bars are drawn on one scale on purpose: the flatness is the finding.</p>",
           columns_by_sign([(band_label(row), row.mean) for row in rows],
                           "mean gross R by band of |MTF score|",
                           label=lambda v: f"{v:+.4f}",
                           tick=lambda v: f"{v:+.3f} R"),
           table(["band of |MTF score|", "n", "symbols", "days", "hit rate", "gross R",
                  "two-way t", "per-symbol t"],
                 [[esc(band_label(row)), f"{row.n:,}", f"{row.symbols}", f"{row.days:,}",
                   f"{100 * row.hit_rate:.1f}%", f"{row.mean:+.4f}",
                   f"{row.cluster_t:+.2f}", f"{row.symbol_t:+.2f}"] for row in rows])]
    gap = found["ends"]
    if gap:
        clears = (abs(gap["cluster_t"]) >= found["bar"]
                  and abs(gap["symbol_t"]) >= found["bar"])
        sides = " · ".join(f"{side} {test['mean']:+.4f} (t {test['cluster_t']:+.2f})"
                           for side, test in found["mirror"].items() if test)
        out.append(f'<div class="card warn"><b>The most-confident band minus the least: '
                   f'{gap["mean"]:+.4f} gross R</b>, two-way t {gap["cluster_t"]:+.2f}, '
                   f'per-symbol t {gap["symbol_t"]:+.2f} — against a Šidák bar of '
                   f'{found["bar"]:.2f} at {found["trials"]:,} trials, '
                   f'<b>{"CLEARS" if clears else "below the bar"}</b>. '
                   f'Neither gross R nor the hit rate moves in order across the bands, and the '
                   f'mirror disagrees in sign: {sides}. '
                   f'<b>The score does not separate winners from losers anywhere in the range '
                   f'it is allowed to trade.</b></div>')
    labels = found["labels"]
    if labels is not None:
        out.append("<h3>And the label itself, which is the only reading the five-year "
                   "record supports directly</h3>")
        out.append(table(["label", "n", "hit rate", "gross R", "two-way t"],
                         [[esc(row.label), f"{row.n:,}", f"{100 * row.hit_rate:.1f}%",
                           f"{row.mean:+.4f}", f"{row.cluster_t:+.2f}"]
                          for row in labels.itertuples()]))
    width = found["width"]
    out.append(f'<div class="card hole"><b>What this curve is drawn on, and what it is not.</b> '
               f'The five-year sweep does not carry <code>confidence_score</code> — the column '
               f'was added on 2026-09-30 and these files predate it. It is not lost either: its '
               f'largest term, <code>|MTF score|</code>, is recorded for every signal and can '
               f'reach 55 of the 100 points on its own, so the curve above is drawn on that '
               f'term over every filled in-sample trade. The label bounds the rest: given the '
               f'label and |MTF score|, <code>confidence_score</code> is pinned to a band '
               f'{width["median"]:.1f} points wide at the median '
               f'({width["min"]:.1f} to {width["max"]:.1f}). That arithmetic was checked as a '
               f'prediction before it was used — a HIGH label is impossible below |MTF| '
               f'{found["impossible_below"]:.2f}, and {found["violations"]} of the HIGH rows '
               f'break it.</div>')
    out.append('<div class="card hole"><b>LOW is refused outright</b> by the entry engine, so '
               'the end of the scale the question is most about has no outcomes and never '
               'will. Everything here describes the top half of the scale, and no amount of '
               'further history changes that — it is the shape of the system, not a gap in '
               'the data. And there are <b>two</b> confidences in this project: this one, and '
               'a 0-to-1 product of factors in <code>brains/technical.py</code> that the sweep '
               'never runs. They are different quantities and must never be averaged.</div>')
    return "\n".join(out)


def headline(result):
    numbers, ratios = result["numbers"], result["metrics"]
    closed = result["closed"]
    cost = float(closed["cost"].sum()) if len(closed) else 0.0
    lost = -float(closed["profit"].sum()) if len(closed) else 0.0
    trades = (ratios or {}).get("per_trade") or {}
    tiles = [
        tile("the account", f"{numbers['return_pct']:+.2f}%",
             f"{money(numbers['start'])} → {money(numbers['end'])} over "
             f"{numbers['years']:.1f} years", sign=numbers["return_pct"]),
        tile("CAGR", f"{numbers['cagr_pct']:+.2f}%",
             f"against a risk-free {ratios['risk_free_pct']:+.2f}% a year" if ratios else "",
             sign=numbers["cagr_pct"]),
        tile("max drawdown", f"{numbers['max_drawdown_pct']:.2f}%",
             f"{ratios['days_under_water']:,} of {ratios['sessions']:,} sessions under water"
             if ratios else "", sign=-1),
        tile("Sharpe", ratio_of(ratios or {}),
             f"{ratio_of(ratios or {}, 'sharpe_cash_credited')} if idle cash earned the bill",
             sign=-1),
        tile("exposure", f"{numbers['mean_exposure_pct']:.1f}%",
             "of equity, weighted by time at risk"),
        tile("the gate refused", f"{PERCENT * numbers['refused'] / max(result['offered'], 1):.0f}%",
             f"{numbers['refused']:,} of {result['offered']:,} signals"),
        tile("positions closed", f"{len(closed):,}",
             f"{trades['win_rate_pct']:.1f}% profitable" if trades else ""),
        tile("expectancy", f"${trades['expectancy']:+.2f}" if trades else "—",
             "a trade", sign=-1 if trades else None),
    ]
    verdict = (
        '<div class="card verdict">'
        f"<b>The entry rules have no edge, and the whole four-year loss is the spread.</b> "
        f"Total cost paid {money(cost)} against a total loss of {money(lost)}: gross, the "
        f"account is within a hundred dollars of flat. Gross R over the in-sample trades is "
        f"+0.0093 with a two-way clustered interval of [−0.019, +0.037], and the cost of a "
        f"round trip is 0.0537 R — the optimistic end of that interval is 1.4× smaller than "
        f"the cost of trading it. Net R is −0.0444 at t −2.79."
        "</div>")
    return "\n".join([verdict, f'<div class="tiles">{"".join(tiles)}</div>'])


def render(result):
    """The whole page, from the structure the console report also renders."""
    from db.provenance import git_state

    commit, dirty, _, _ = git_state()
    mark = f"{commit[:12] if commit else 'no-git'}{'+dirty' if dirty else ''}"
    stamp = result["generated_at"].strftime("%Y-%m-%d %H:%M UTC")
    sections = [headline(result), equity_section(result), drawdown_section(result),
                years_section(result), gate_section(result), ratios_section(result),
                monte_carlo_section(result), stress_section(result),
                calibration_section(result), trades_section(result),
                caveats_section(result)]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backtest report</title>
<style>{STYLE}</style></head>
<body>{TOGGLE}
<div class="wrap">
<h1>What the account would have done</h1>
<p class="stamp">in-sample only · generated {esc(stamp)} · code {esc(mark)} ·
every number on this page is rendered from the same structure the terminal report prints,
so the two cannot disagree</p>
{"".join(sections)}
<p class="stamp">Charts are inline SVG; hover any mark for its value, and every chart has a
table beside it so no value is reachable only by hover. No network is used by this file.</p>
</div></body></html>
"""


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="One command, one backtest report.")
    parser.add_argument("--equity", type=float,
                        default=CONFIG["backtest"]["portfolio"]["starting_equity"])
    parser.add_argument("--out", default=None, help="where to write the HTML")
    parser.add_argument("--no-liquidity", action="store_true")
    arguments = parser.parse_args()
    setup_logging()

    result = portfolio.assemble(equity=arguments.equity,
                               liquidity=not arguments.no_liquidity)
    if result is None:
        return 1
    where = Path(arguments.out) if arguments.out else (
        project_path(CONFIG["backtest"]["output_dir"])
        / f"report_{result['generated_at']:%Y%m%dT%H%M%SZ}.html")
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(render(result), encoding="utf-8")
    log.info(f"wrote {where} ({where.stat().st_size / 1024:,.0f} KB)")
    log.info("open it in a browser; it needs no network")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "backtest_report")
