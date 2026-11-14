"""The result, as data. Nothing here knows what a sheet looks like.

The research produced prose: a report that printed numbers and sentences
together, where the only way to ask "did this pass" was to read the English.
The product cannot work that way. A verdict has to be addressable -- by the
renderer, by the signing server, by the verification page, by a test -- so the
whole of it is a structure and the HTML is written from the structure, never
the other way round.

Three things are deliberate.

THERE IS NO SCORE. A weighted number would let a record fail the mirror -- the
one result that says the direction carries no information -- and still come out
at 72. The verdict is a gate list and a check list, and the only number is the
ratio of what was measured to the bar that applied, which is two measured
quantities divided, not a weighting anyone chose.

A CHECK THAT COULD NOT RUN SAYS SO. `NOT_RUN` exists because a record without
stops cannot be measured in R, and the honest answer there is a named gap, not
a pass and not a failure.

A GATE IS NOT A CHECK. Any gate failing ends it; the checks below are then not
a consolation score. This is the hygiene-rating shape: rats do not cost you two
stars, they close you.
"""
from dataclasses import dataclass, field
from typing import List, Mapping, Optional, Tuple

# The only thing this module imports from the rest of the engine, and it
# imports it rather than spelling the words out: a provenance written twice is
# a provenance that will disagree with itself, and it did -- "backtest" was
# spelt here as a literal, so the day an invented example record was added it
# produced a sheet carrying the void banner and the NOT PASSED stamp.
# `engine.record` holds no engine imports of its own, so this is a leaf.
from engine.record import NOT_A_RECORD

# --- outcomes -----------------------------------------------------------

PASS, FAIL, NOTE, NOT_RUN = "pass", "fail", "note", "not_run"

# --- verdicts -----------------------------------------------------------

PROVEN = "proven"
NOT_PROVEN = "not_proven"
VOID = "void"                 # a backtest, or our example: nothing here can be checked

# --- stages, which are not a score --------------------------------------
#
# Each is defined by WHICH gate or check stopped the record, so the ladder is
# read off the findings rather than weighted into existence.

STAGE_VOID = "void"
STAGE_TOO_LITTLE = "too_little_data"
STAGE_BELOW_LUCK = "below_luck_floor"
STAGE_BELOW_BAR = "cleared_luck_below_bar"
STAGE_UNREADABLE = "a line could not be read"
STAGE_CLEARED = "cleared"

# --- the ten lines ------------------------------------------------------

GATES = ("G1", "G2", "G3")
CHECKS = ("C1", "C2", "C3", "C4", "C5")
ADVISORIES = ("A1", "A2")

NAMES = {
    "G1": "provenance of the record",
    "G2": "luck floor for the number of variants tried",
    "G3": "direction mirror",
    "C1": "costs modelled and charged",
    "C2": "the result survives its own costs",
    "C3": "better than doing nothing",
    "C4": "two-way clustering, symbol by day",
    "C5": "not carried by one name",
    "A1": "is the sample big enough to settle it",
    "A2": "variant count is self-reported",
}


@dataclass(frozen=True)
class Finding:
    """One line of the sheet."""
    code: str
    outcome: str
    says: str
    measured: Mapping[str, float] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return NAMES[self.code]

    @property
    def is_gate(self) -> bool:
        return self.code in GATES


@dataclass(frozen=True)
class Sheet:
    """Everything the renderer, the signer and the verifier read."""
    market: str
    symbol_count: int
    trade_count: int
    first_trade: object
    last_trade: object
    variants_tried: int
    provenance: str
    findings: List[Finding]
    measured_t: Optional[float] = None
    bar: Optional[float] = None
    trades_needed: Optional[int] = None
    # EVERY REASON A GRADE IS WITHHELD. Most are choices of ours that the verdict
    # turned out to depend on -- the session boundary for a 24-hour market, the
    # rule that paired fills into trades -- and a number that moves when we
    # change a convention is our artefact, not a property of the record. One is
    # not a sensitivity at all: too much of the record never closed inside the
    # file, so the measured part does not stand for the record. The sheet says
    # which kind each name is; a record listed here still has a verdict.
    sensitive: Tuple[str, ...] = ()
    # What reading the file forced us to tell the submitter: the stops it did
    # not have, the commission on only some rows, the share left open. They are
    # on the sheet rather than in a log because the person holding the sheet is
    # the one who needs them.
    notes: Tuple[str, ...] = ()

    # --- lookup ---------------------------------------------------------

    def by_code(self, code: str) -> Finding:
        for finding in self.findings:
            if finding.code == code:
                return finding
        raise KeyError("this sheet has no {}".format(code))

    @property
    def gates(self) -> List[Finding]:
        return [f for f in self.findings if f.code in GATES]

    @property
    def checks(self) -> List[Finding]:
        return [f for f in self.findings if f.code in CHECKS]

    @property
    def advisories(self) -> List[Finding]:
        return [f for f in self.findings if f.code in ADVISORIES]

    @property
    def failed(self) -> List[Finding]:
        return [f for f in self.findings if f.outcome == FAIL]

    @property
    def not_run(self) -> List[Finding]:
        return [f for f in self.findings if f.outcome == NOT_RUN]

    # --- the verdict, derived and never stored separately ----------------

    @property
    def verdict(self) -> str:
        if self.provenance in NOT_A_RECORD:
            return VOID
        if any(f.outcome == FAIL for f in self.gates):
            return NOT_PROVEN
        if any(f.outcome == FAIL for f in self.checks):
            return NOT_PROVEN
        if any(f.outcome == NOT_RUN for f in self.gates + self.checks):
            return NOT_PROVEN
        return PROVEN

    @property
    def stage(self) -> str:
        """Where the record stopped. Read off the findings, not weighted."""
        if self.verdict == VOID:
            return STAGE_VOID
        if self.by_code("A1").outcome == FAIL:
            return STAGE_TOO_LITTLE
        if self.by_code("G2").outcome == FAIL:
            return STAGE_BELOW_LUCK
        if any(f.outcome == FAIL for f in self.gates + self.checks):
            return STAGE_BELOW_BAR
        if self.verdict == NOT_PROVEN:
            # Nothing fell short; something could not be measured at all. Saying
            # "below the bar" there would be a claim about the record that the
            # sheet is not entitled to make.
            return STAGE_UNREADABLE
        return STAGE_CLEARED

    @property
    def share_of_bar(self) -> Optional[float]:
        """Measured over the bar that applied. Two measured numbers divided.

        None when either is unknown -- it is not reported as zero, because zero
        would read as a result and this is an absence.
        """
        if self.measured_t is None or self.bar is None or self.bar <= 0:
            return None
        return self.measured_t / self.bar

    @property
    def gradeable(self) -> bool:
        """A grade is only ever issued on a record that cleared everything.

        The bands themselves are not set here and are not set anywhere yet:
        they have to be measured before they are declared, and inventing them
        would be the weighting this module exists to refuse.
        """
        return (self.verdict == PROVEN and self.share_of_bar is not None
                and not self.sensitive)


def counts(sheet: Sheet) -> Mapping[str, int]:
    """'1 of 3 gates, 2 of 5 checks' -- the one summary that is just counting."""
    return {
        "gates_passed": sum(1 for f in sheet.gates if f.outcome == PASS),
        "gates_total": len(sheet.gates),
        "checks_passed": sum(1 for f in sheet.checks if f.outcome == PASS),
        "checks_total": len(sheet.checks),
        "advisories": len(sheet.advisories),
        "not_run": len(sheet.not_run),
    }
