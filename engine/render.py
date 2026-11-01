"""The sheet as HTML, written from the structure and never the other way round.

`engine/sheet.py` exists so that a verdict is addressable -- by the renderer, by
the signing server, by the verification page. This module is the renderer, and
it is the place where that discipline is easiest to break: one convenient
`if` here, deciding for itself what a record deserves, and the verdict would
live in two places and disagree with itself.

So this module decides nothing. Every outcome, sentence, count and number comes
off the Sheet. The only English of its own is the furniture -- column headings,
the three paragraphs of what the report does not establish, and the labels that
turn `clustered_t` into "Clustered t". A test flips every outcome on a sheet and
checks that the page changes with it, which is the assertion that this file is
a view and not a second opinion.

TWO THINGS IT REFUSES TO PRINT.

  * NO MEASUREMENT ON A VOIDED SHEET. A backtest's sheet carries one finding and
    no figures (`engine/gates.voided`), and the renderer does not go looking for
    any: no gauge, no bar, no counts. A number printed beside the word "void"
    gets screenshotted without the word.

  * NO ZERO WHERE A NUMBER IS MISSING. `share_of_bar` is None when either half
    is unknown, and the gauge is then absent rather than drawn empty. An empty
    bar reads as a result; an absent one reads as an absence, which is what it
    is.
"""
import datetime as dt
import html
from typing import Optional

from engine.pairing import LEFT_OPEN
from engine.sheet import (ADVISORIES, CHECKS, FAIL, GATES, NOT_PROVEN, NOT_RUN, NOTE,
                          PASS, PROVEN, Sheet, VOID, counts)

CHIP = {PASS: "Pass", FAIL: "Fail", NOTE: "Note", NOT_RUN: "Not run"}

# The most prominent word on the page, and therefore the one that has to claim
# the least. "PROVEN" is what the structure calls it internally; on the page it
# is PASSED, for two reasons. A person who is shown "PROVEN" reads "this makes
# money", which is not what any of the ten lines below it says. And the metaphor
# the whole product is built on is an inspection: a vehicle passes its
# inspection, which says nothing about where it is driven afterwards.
STAMP = {PROVEN: "PASSED", NOT_PROVEN: "NOT PASSED", VOID: "VOID"}

# Not passing has two causes and they are not the same thing, so the page says
# which it cannot tell apart.
# The stylesheet is not keyed on the engine's internal verdict names: a class
# called "proven" puts the word in the markup, where it is still read.
KIND = {PROVEN: "passed", NOT_PROVEN: "not-passed", VOID: "void"}

NOT_PASSED_MEANS = (
    "Not passed is not the same as disproved. It means this record does not "
    "establish the result -- which may be because there is nothing there, or "
    "because there is not enough of it yet to tell. The lines below say which "
    "of those it was, where they could.")

BLOCKS = (
    ("Gates", GATES,
     "Any gate that fails ends the inspection. These are not weighted against "
     "the checks below."),
    ("Checks", CHECKS,
     "Each one is a way a result like this has turned out to be something else."),
    ("Advisories", ADVISORIES,
     "Not failures. Properties of the record that change how its numbers should "
     "be read."),
)

# `clustered_t` is not a word. These are, and anything not listed is unsnaked
# rather than hidden, so a new measurement appears on the sheet the day it is
# measured instead of the day someone remembers to add it here.
LABELS = {
    "clustered_t": "Clustered t",
    "naive_t": "Counted as independent",
    "luck_floor": "Luck floor",
    "bar": "Required bar",
    "long": "Long side",
    "short": "Short side",
    "cost_total": "Cost charged",
    "gross_total": "Gross before cost",
    "cost_share_pct": "Cost as % of gross",
    "commission_from_file": "Commission from your file",
    "assumptions": "Assumptions declared",
    "net_mean": "Average trade after cost",
    "cost_share_of_gross_pct": "Cost as % of gross",
    "economic_bar": "To beat holding the market",
    "measured": "Measured",
    "under_our_caps": "Under our own position caps",
    "top_symbol_share_pct": "Biggest name's share of result",
    "top_symbol_trades_pct": "Biggest name's share of trades",
    "mean_without_it": "Average trade without it",
    "trades_needed": "Trades needed",
    "trades_have": "Trades supplied",
    "claimed": "Variants reported",
    "bar_at_five_times": "Bar at five times that",
}

# THE PARAGRAPHS THAT ARE ALWAYS ON THE SHEET, WITHOUT EXCEPTION.
#
# `tests/test_sheet_disclosure.py` pins every claim each one has to make, on
# every shape of sheet including a void one and a sheet with no findings at all.
# Softening one of them, shortening one to a stub, or dropping one fails that
# test, which is the point: these are the sentences a cheerful afternoon removes
# and nobody notices until somebody has been hurt by their absence.
#
# They are the six things a reader could otherwise reasonably assume we had
# checked and we have not.
DOES_NOT_ESTABLISH = (
    ("This report inspects submitted records only.", (
        "It cannot determine whether the trades were chosen using information "
        "that was not available at the time of the decision. For broker-recorded "
        "fills the trade happened at a time, so the fill itself cannot look "
        "ahead -- but the decision that produced it can.")),
    ("A backtest cannot be inspected this way.", (
        "Look-ahead leaves no trace in prices: a backtest with full sight of the "
        "future produces fills that are all real and all inside that day's range. "
        "If the submitted record is backtest output rather than broker fills, "
        "this report is void.")),
    ("Passing is not a prediction.", (
        "Every number here is about trades that have already happened. No part of "
        "this report is a recommendation to trade, to buy a service, or to "
        "refrain from either.")),
    ("We did not see the account.", (
        "Everything here was computed from a file the submitter supplied. Nothing "
        "in it establishes that the trades were made with real money, at the size "
        "shown, in an account that could hold them. We asked where the record came "
        "from and we report the answer; we cannot check it.")),
    ("This describes the record on the day it was issued.", (
        "A record grows, and the same inspection run later can reach a different "
        "answer -- more trades can settle a result that was too small to settle, "
        "and they can also end one. A sheet issued months ago says what was true "
        "then and nothing about what is true now.")),
    # Added October 2026, out of the calibration study (docs/pbc-result.md,
    # docs/transferability-limit.md). The study was the only external check on
    # where these bars sit, it came back too wide to read, and what it did
    # measure ran against us. Saying that is this project's own rule four --
    # assuming is allowed, assuming silently is not -- applied to our own
    # thresholds instead of to a submitter's costs.
    ("The thresholds here have not been checked against what happened next.", (
        "Each line compares a measured number against a bar, and the bars are "
        "ours. One study has asked whether records this report passes go on to do "
        "better than records it fails -- run in October 2026 on public records "
        "from a venue where positions settle within weeks -- and it could not "
        "settle the question, while what it did measure pointed the other way. A "
        "bar here is therefore an argument about what the evidence can carry, not "
        "a line shown to sort winners from losers, and the measured number is "
        "printed beside it so the bar can be argued with rather than trusted.")),
)

STYLE = """
:root{--bg:#eef0f4;--paper:#fff;--ink:#14171c;--muted:#5b6372;--rule:#d5dae2;
--rule-strong:#aab3c0;--accent:#1d3f6e;--pass:#0f6b47;--fail:#a1241f;
--advisory:#87560a;--pass-wash:#e8f3ed;--fail-wash:#fbeceb;--advisory-wash:#fbf2e2;
--font-ui:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--font-data:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0d0f13;
--paper:#16191f;--ink:#e7eaef;--muted:#949cab;--rule:#272c35;--rule-strong:#3d444f;
--accent:#85afe4;--pass:#54c091;--fail:#ec7a73;--advisory:#dba749;
--pass-wash:#10261e;--fail-wash:#2a1514;--advisory-wash:#271d0d;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0d0f13;--paper:#16191f;--ink:#e7eaef;--muted:#949cab;
--rule:#272c35;--rule-strong:#3d444f;--accent:#85afe4;--pass:#54c091;--fail:#ec7a73;
--advisory:#dba749;--pass-wash:#10261e;--fail-wash:#2a1514;--advisory-wash:#271d0d;
color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--ink);font-family:var(--font-ui);font-size:15px;
line-height:1.55;padding:0 16px;margin:0;-webkit-font-smoothing:antialiased}
.wrap{max-width:880px;margin:0 auto;padding-block:28px 56px}
h1,h2,p,dl,dt,dd{margin:0}
.sheet{background:var(--paper);border:1px solid var(--rule-strong);
box-shadow:0 1px 0 var(--rule),0 14px 32px -24px rgba(10,16,28,.5)}
.mast{padding:26px 26px 20px;border-bottom:2px solid var(--ink)}
.mast .org{font-family:var(--font-data);font-size:11px;letter-spacing:.16em;
text-transform:uppercase;color:var(--muted)}
.mast h1{font-size:clamp(26px,6vw,40px);line-height:1.04;font-weight:700;
letter-spacing:-.02em;margin-top:6px;text-wrap:balance}
.mast .sub{font-family:var(--font-data);font-size:12.5px;color:var(--muted);margin-top:8px}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
border-bottom:1px solid var(--rule)}
.field{padding:12px 14px;border-right:1px solid var(--rule);border-top:1px solid var(--rule)}
.field dt{font-family:var(--font-data);font-size:10px;letter-spacing:.1em;
text-transform:uppercase;color:var(--muted)}
.field dd{margin-top:3px;font-weight:600;font-size:14px;overflow-wrap:anywhere}
.verdict{display:flex;flex-wrap:wrap;gap:18px;padding:22px 26px;border-bottom:1px solid var(--rule)}
.stamp{border:2px solid currentColor;padding:10px 16px;align-self:flex-start;
text-align:center;font-family:var(--font-data)}
.stamp b{display:block;font-size:clamp(20px,5vw,28px);letter-spacing:.06em}
.stamp span{display:block;font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;
margin-top:4px}
.stamp.passed{color:var(--pass);background:var(--pass-wash)}
.stamp.not-passed{color:var(--fail);background:var(--fail-wash)}
.stamp.void{color:var(--advisory);background:var(--advisory-wash)}
.tally{flex:1 1 260px;min-width:0}
.tally p{max-width:52ch}
.counts{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:12px;
font-family:var(--font-data);font-size:12px;color:var(--muted)}
.counts b{color:var(--ink)}
.gauge{padding:20px 26px;border-bottom:1px solid var(--rule)}
.gauge-head{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between}
.gauge h2{font-size:13px;font-weight:600}
.gauge-pct{font-family:var(--font-data);font-size:22px;font-weight:600}
.bar{position:relative;height:12px;background:var(--rule);margin:14px 0 10px}
.bar .fill{position:absolute;inset:0 auto 0 0;background:var(--accent)}
.bar .floor,.bar .target{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-family:var(--font-data);
font-size:11.5px;color:var(--muted)}
.legend i{font-style:normal;color:var(--ink);font-weight:600}
.block{border-bottom:1px solid var(--rule)}
.block-head{padding:18px 26px 10px}
.block-head h2{font-size:15px}
.block-head p{font-size:13px;color:var(--muted);margin-top:3px;max-width:62ch}
.row{display:grid;grid-template-columns:78px minmax(0,1fr) minmax(0,210px);gap:6px 16px;
padding:14px 26px;border-top:1px solid var(--rule)}
.row .chip{font-family:var(--font-data);font-size:10.5px;font-weight:600;letter-spacing:.08em;
text-transform:uppercase;border:1px solid currentColor;padding:3px 0;text-align:center;
align-self:start}
.chip.pass{color:var(--pass);background:var(--pass-wash)}
.chip.fail{color:var(--fail);background:var(--fail-wash)}
.chip.note{color:var(--advisory);background:var(--advisory-wash)}
.chip.not_run{color:var(--muted);background:var(--rule)}
.row .code{font-family:var(--font-data);font-size:11px;letter-spacing:.1em;color:var(--muted)}
.row .name{font-weight:600}
.row .why{font-size:13.5px;color:var(--muted);margin-top:3px}
.measure{font-family:var(--font-data);font-size:11.5px}
.measure div{display:flex;justify-content:space-between;gap:10px;
border-top:1px dotted var(--rule);padding:3px 0}
.measure div:first-child{border-top:none}
.measure .k{color:var(--muted)}
.notes{padding:18px 26px;border-bottom:1px solid var(--rule)}
.notes h2{font-size:13px}
.notes ul{margin:8px 0 0;padding-inline-start:18px;font-size:13.5px;color:var(--muted)}
.notes li+li{margin-top:6px}
.banner{padding:20px 26px;border-bottom:1px solid var(--rule);background:var(--advisory-wash);
color:var(--advisory);font-weight:600}
.foot{padding:20px 26px 24px}
.foot h2{font-size:13px}
.foot p{font-size:13px;color:var(--muted);margin-top:8px;max-width:68ch}
.foot strong{color:var(--ink)}
.sig{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:16px;padding-top:12px;
border-top:1px solid var(--rule);font-family:var(--font-data);font-size:11px;color:var(--muted)}
"""


def _safe(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _label(key: str) -> str:
    if key in LABELS:
        return LABELS[key]
    return key.replace("_", " ").strip().capitalize()


def _figure(value) -> str:
    """A number as the sheet shows it: no spurious precision, no bare floats."""
    if value is None:
        return "--"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int,)) and not isinstance(value, bool):
        return "{:,}".format(value)
    if isinstance(value, float):
        if value != value:                      # NaN
            return "not measured"
        if abs(value) >= 1000:
            return "{:,.0f}".format(value)
        if abs(value) >= 10:
            return "{:.2f}".format(value)
        return "{:.4f}".format(value)
    return _safe(value)


#: Where a measurement sits on its line. `LABELS` is already in the order the
#: sheet reads best in, so this is that order -- and anything not listed goes
#: after it, alphabetically.
_ORDER = {name: place for place, name in enumerate(LABELS)}


def _in_order(measured):
    """The measurements of one line, in an order that is not an accident.

    They used to come out in whatever order the check happened to build its
    dict in, which meant the same sheet rendered two ways after a trip through
    JSON -- where an object has no order and a writer may sort the keys. A
    signed report that renders differently for the person checking it than for
    the person holding it is not a report anybody can check (`p6a`).
    """
    return sorted(measured.items(),
                  key=lambda pair: (_ORDER.get(pair[0], len(_ORDER)), pair[0]))


def _row(finding) -> str:
    measures = "".join(
        '<div><span class="k">{}</span><span class="v">{}</span></div>'
        .format(_safe(_label(key)), _safe(_figure(value)))
        for key, value in _in_order(finding.measured))
    return (
        '<div class="row">'
        '<span class="chip {outcome}">{chip}</span>'
        '<div class="what"><div class="code">{code}</div>'
        '<div class="name">{name}</div><div class="why">{why}</div></div>'
        '<div class="measure">{measures}</div>'
        '</div>'
    ).format(outcome=_safe(finding.outcome), chip=_safe(CHIP.get(finding.outcome, "?")),
             code=_safe(finding.code), name=_safe(finding.name.capitalize()),
             why=_safe(finding.says), measures=measures)


def _gauge(sheet: Sheet) -> str:
    """Measured against the bar that applied -- or nothing at all.

    Absent, not empty, when either number is unknown: an empty bar reads as a
    result and this is an absence.
    """
    share = sheet.share_of_bar
    if share is None:
        return ""
    floor = None
    try:
        floor = sheet.by_code("G2").measured.get("luck_floor")
    except KeyError:
        pass
    widest = max([v for v in (sheet.measured_t, sheet.bar, floor) if v] or [1.0])
    legend = ['<span>Measured <i>t = {}</i></span>'.format(_safe(_figure(sheet.measured_t)))]
    if floor:
        legend.append('<span>Luck floor <i>{}</i></span>'.format(_safe(_figure(floor))))
    legend.append('<span>Required bar <i>{}</i></span>'.format(_safe(_figure(sheet.bar))))
    legend.append('<span>Passes at <i>1.00x</i></span>')
    return (
        '<div class="gauge"><div class="gauge-head">'
        '<h2>Measured against the bar that applies to this record. '
        'One times the bar is the least that passes.</h2>'
        '<div class="gauge-pct">{pct}</div></div>'
        '<div class="bar" role="img" aria-label="measured {t} against a required bar of {bar}">'
        '<div class="fill" style="width:{fill:.1f}%"></div>'
        '<div class="target" style="left:{target:.1f}%"></div></div>'
        '<div class="legend">{legend}</div></div>'
    ).format(pct=_safe("{:.2f}x".format(share)),
             t=_safe(_figure(sheet.measured_t)), bar=_safe(_figure(sheet.bar)),
             fill=min(100.0, sheet.measured_t / widest * 100),
             target=min(100.0, sheet.bar / widest * 100),
             legend="".join(legend))


def sheet_html(sheet: Sheet, report_number: str, issued: Optional[dt.date] = None,
               submitted_by: Optional[str] = None) -> str:
    """One inspection sheet. Everything in it comes off `sheet`."""
    issued = issued or dt.date.today()
    tally = counts(sheet)
    void = sheet.verdict == VOID

    fields = [
        ("Source of record", sheet.provenance),
        ("Market", sheet.market),
        ("Period covered", "{} to {}".format(sheet.first_trade, sheet.last_trade)),
        ("Closed trades", "{:,}".format(sheet.trade_count)),
        ("Distinct symbols", "{:,}".format(sheet.symbol_count)),
        ("Variants tried", "{:,} (self-reported)".format(sheet.variants_tried)),
    ]
    if submitted_by:
        fields.insert(0, ("Record submitted by", submitted_by))

    parts = ['<div class="wrap"><article class="sheet">']
    parts.append(
        '<header class="mast"><div class="org">Independent record inspection</div>'
        '<h1>Trade Record Inspection</h1>'
        '<div class="sub">Report {number} &nbsp;·&nbsp; issued {issued} &nbsp;·&nbsp; '
        '{gates} gates, {checks} checks, {advisories} advisories</div></header>'
        .format(number=_safe(report_number), issued=_safe(issued),
                gates=len(GATES), checks=len(CHECKS), advisories=len(ADVISORIES)))
    parts.append('<dl class="fields">{}</dl>'.format("".join(
        '<div class="field"><dt>{}</dt><dd>{}</dd></div>'.format(_safe(name), _safe(value))
        for name, value in fields)))

    stamped = STAMP.get(sheet.verdict, sheet.verdict).upper()
    under = ("nothing here counts" if void
             else "{} of {} gates, {} of {} checks".format(
                 tally["gates_passed"], tally["gates_total"],
                 tally["checks_passed"], tally["checks_total"]))
    summary = []
    if void:
        summary.append(sheet.findings[0].says)
    else:
        summary.append("The verdict is a list, not a score: every gate and every "
                       "check below is a separate question, and one failure is not "
                       "offset by another line passing.")
        if sheet.verdict == NOT_PROVEN:
            summary.append(NOT_PASSED_MEANS)
        if sheet.sensitive:
            # Two kinds of withholding, and one sentence for each, because the
            # old single sentence said "its verdict changed when we changed our
            # own assumption" about a record whose verdict had not changed at
            # all -- it was simply mostly unfinished. A sheet that names the
            # wrong cause is as bad as a broken rule.
            moved = [name for name in sheet.sensitive if name != LEFT_OPEN]
            if moved:
                summary.append("THIS RECORD IS ISSUED NO GRADE. Its verdict changed when "
                               "we changed our own assumption about {}, so the number "
                               "would be ours and not yours.".format(", ".join(moved)))
            if LEFT_OPEN in sheet.sensitive:
                summary.append("THIS RECORD IS ISSUED NO GRADE. Too much of what you "
                               "opened was still open at the end of the file, so the "
                               "part we could measure does not stand for the record. "
                               "The share is in the notes below.")
    parts.append(
        '<div class="verdict"><div class="stamp {kind}"><b>{stamp}</b><span>{under}</span></div>'
        '<div class="tally">{summary}{counts}</div></div>'
        .format(kind=_safe(KIND.get(sheet.verdict, "void")), stamp=_safe(stamped),
                under=_safe(under),
                summary="".join("<p>{}</p>".format(_safe(line)) for line in summary),
                counts="" if void else
                '<div class="counts"><span>Gates <b>{} of {}</b> passed</span>'
                '<span>Checks <b>{} of {}</b> passed</span>'
                '<span>Advisories <b>{}</b></span>'
                '<span>Not run <b>{}</b></span></div>'.format(
                    tally["gates_passed"], tally["gates_total"],
                    tally["checks_passed"], tally["checks_total"],
                    tally["advisories"], tally["not_run"])))

    if void:
        # One finding, no figures, and the renderer does not go looking for any.
        parts.append('<div class="banner">{}</div>'.format(_safe(sheet.findings[0].says)))
    else:
        parts.append(_gauge(sheet))
        for title, codes, about in BLOCKS:
            present = [f for f in sheet.findings if f.code in codes]
            if not present:
                continue
            parts.append(
                '<section class="block"><div class="block-head"><h2>{}</h2><p>{}</p></div>'
                '{}</section>'.format(_safe(title), _safe(about),
                                      "".join(_row(f) for f in present)))

    if sheet.notes:
        parts.append(
            '<div class="notes"><h2>What reading this file told us</h2>'
            '<ul>{}</ul></div>'.format("".join(
                "<li>{}</li>".format(_safe(note)) for note in sheet.notes)))

    parts.append('<div class="foot"><h2>What this report does not establish</h2>{}'
                 '<div class="sig"><span>Report {number}</span>'
                 '<span>Issued {issued}</span><span>{market}</span></div></div>'
                 .format("".join("<p><strong>{}</strong> {}</p>".format(_safe(lead), _safe(body))
                                 for lead, body in DOES_NOT_ESTABLISH),
                         number=_safe(report_number), issued=_safe(issued),
                         market=_safe(sheet.market)))
    parts.append('</article></div>')

    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Trade Record Inspection {number}</title>'
        # No stylesheet, no font, no image, no script: NOTHING with a URL in
        # it. A sheet is rendered in the submitter's own tab and the free tier
        # is sold on the promise that their record never leaves it. Two
        # webfonts would have told Google the moment a sheet was looked at --
        # not the record, but that there was one, which is not ours to tell.
        # tests/test_sheet_offline.py fails on any external reference.
        '<style>{style}</style></head><body>{body}</body></html>'
    ).format(number=_safe(report_number), style=STYLE, body="".join(parts))


__all__ = ["sheet_html", "CHIP", "STAMP", "LABELS", "DOES_NOT_ESTABLISH", "BLOCKS",
           "NOT_PASSED_MEANS", "KIND"]
