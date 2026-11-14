"""Gate 1: where the record came from, and what happens when it is a backtest.

A backtest cannot be inspected. Look-ahead leaves no trace in prices -- a
backtest with full sight of the future produces fills that are all real, all
inside that day's range, and all internally consistent. Every check further
down this engine would pass on it and mean nothing.

So the gate does not merely fail. IT STOPS THE SHEET.

That is a deliberate choice against a tempting alternative. It would be easy to
run the other nine lines anyway, print them, and mark the sheet void at the
top. But a number printed beside the word "void" gets quoted without the word
-- the clustered t, the cost figure and the mirror result would all be screen-
shotted out of a page that said they did not count. A voided record therefore
carries ONE finding and no measurements at all. There is nothing to quote.

The gate asks the submitter, because nothing in the file can answer it. A
MetaTrader demo statement is indistinguishable from a live one; a strategy
tester report is close. We say on the sheet that we asked and could not verify
the answer, which is the truth and is also the only defence we have.
"""
from engine.record import BACKTEST, EXAMPLE, LIVE, NOT_A_RECORD, Record
from engine.sheet import FAIL, PASS, Finding, Sheet

VOID_BANNER = (
    "This record is the output of a backtest, not fills recorded by a broker. "
    "Look-ahead leaves no trace in prices, so nothing in a backtest can be "
    "checked by anyone, including us. THIS SHEET IS NOT VALID and no part of "
    "it may be quoted as a result."
)

EXAMPLE_BANNER = (
    "The trades in this file were invented, by us, so that somebody with no "
    "record of their own can see how this page works. Nothing here happened "
    "and nothing here is about anybody. THIS SHEET IS NOT A RESULT and it "
    "carries no measurements, for the same reason a backtest carries none: a "
    "number printed beside a warning gets quoted without the warning."
)

LIVE_SAYS = (
    "Fills recorded by a broker, as stated by the submitter. Each trade "
    "happened at a time, so the fill itself could not have used later "
    "information. We asked for this and cannot verify it from the file."
)


def g1_provenance(record: Record) -> Finding:
    if record.provenance == BACKTEST:
        return Finding("G1", FAIL, VOID_BANNER)
    if record.provenance == EXAMPLE:
        return Finding("G1", FAIL, EXAMPLE_BANNER)
    return Finding("G1", PASS, LIVE_SAYS)


def voided(record: Record, market: str) -> Sheet:
    """The whole sheet for a backtest: one finding, no measurements.

    `measured_t`, `bar` and `trades_needed` are left None on purpose. They are
    not withheld to be unhelpful; they are withheld because they would be
    screenshotted.
    """
    if record.provenance not in NOT_A_RECORD:
        raise ValueError(
            "voided() is for a backtest or an example; this record says "
            "{!r}".format(record.provenance))
    return Sheet(
        market=market,
        symbol_count=len({t.symbol for t in record.trades}),
        trade_count=len(record.trades),
        first_trade=min(t.entry_at for t in record.trades).date() if record.trades else None,
        last_trade=max(t.exit_at for t in record.trades).date() if record.trades else None,
        variants_tried=record.variants_tried,
        provenance=record.provenance,
        findings=[g1_provenance(record)],
        measured_t=None,
        bar=None,
        trades_needed=None,
        notes=tuple(str(note) for note in record.notes),
    )


__all__ = ["g1_provenance", "voided", "VOID_BANNER", "EXAMPLE_BANNER",
           "LIVE_SAYS", "LIVE", "BACKTEST", "EXAMPLE"]
