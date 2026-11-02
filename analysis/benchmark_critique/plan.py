"""The pre-registration of `mza`, transcribed so nothing can be retyped later.

`docs/preregistration-benchmark-critique.md`, committed 2 November 2026 before
any cost arithmetic on any paper. Everything here is from that document;
`tests/test_benchmark_critique.py` reads the document and compares, so a
constant that drifts from the text fails rather than quietly becoming the rule.

Nothing in this module measures anything. `mzb` chooses the claims with the
rule below, `mzc` does the arithmetic, `mzd` publishes it whichever way it
came out.
"""

#: Posted between these dates, inclusive. Fixed so the window cannot be moved
#: to take in a paper somebody notices later.
FROM_DATE = "2024-01-01"
TO_DATE = "2026-10-31"

#: The full-text search that decides whether a paper charges a trading cost.
#: Committed so it cannot be tuned once the answers are known: a word list
#: chosen after looking is a word list that found what it was pointed at.
COST_WORDS = ("commission", "fee", "fees", "slippage", "spread",
              "transaction cost", "trading cost", "market impact", "turnover")

#: How many claims `mzb` takes, and the order it takes them in. DESCENDING BY
#: THE SIZE OF THE REPORTED ADVANTAGE, which is deliberately against us: a
#: large edge is the one most likely to survive a cost charge, and a rule that
#: let us take the weakest papers would be the search-until-it-works we are
#: measuring.
CLAIMS_TAKEN = 3
RANKED_BY = "the size of the reported advantage, descending"

#: Where turnover may come from, in this order and no other.
TURNOVER_FROM = ("the paper's own released trade logs, if the repository is public",
                 "figures stated in the paper",
                 "nowhere -- the claim is UNCOMPUTABLE")

#: Every uncertainty is resolved in the paper's favour, and this is the list.
IN_THEIR_FAVOUR = ("the lowest turnover consistent with what they describe",
                   "the lowest spread in the measured distribution",
                   "zero commission",
                   "no market impact")

#: The outcomes, named before any number exists. UNDETERMINED is reported in
#: that word and never as "probably erased".
ERASED = "ERASED"
SURVIVES = "SURVIVES"
UNDETERMINED = "UNDETERMINED"
UNCOMPUTABLE = "UNCOMPUTABLE"
OUTCOMES = (ERASED, SURVIVES, UNDETERMINED, UNCOMPUTABLE)


def outcome(advantage: float, cost_low: float, cost_high: float) -> str:
    """The rule of section 4, as arithmetic rather than as a sentence.

    Written now, with the document, so that `mzc` cannot choose where the
    boundaries fall once it can see which side of them a paper lands on.
    """
    if cost_low > advantage:
        return ERASED
    if cost_high < advantage:
        return SURVIVES
    return UNDETERMINED


#: What would mean we are wrong, from section 5. Kept as text because the
#: report has to be able to print it unchanged.
WRONG_IF = (
    "SURVIVES on any selected claim means our standing position -- that "
    "published AI-trading results do not survive their own trading costs -- "
    "is false for that claim, and the report says so in the same sentence as "
    "the number.",
    "If all three survive, the position is false as a generalisation and path "
    "T has refuted us rather than anybody else.",
    "If the costs turn out to be small against the advantages, we publish "
    "that the omission did not matter to those headlines.",
    "If every selected claim is UNCOMPUTABLE, the finding is about "
    "reproducibility and is not a licence to look for easier papers.",
)

#: Section 6. The duty that came from how this one started.
READ_IT_YOURSELF = (
    "Not one fact about any paper may come from a summary, including an AI "
    "reading of it. Every number, every quotation and every absence is read "
    "from the paper itself and quoted verbatim with its section, and a fact "
    "that cannot be found that way is recorded as not found.")

__all__ = ["FROM_DATE", "TO_DATE", "COST_WORDS", "CLAIMS_TAKEN", "RANKED_BY",
           "TURNOVER_FROM", "IN_THEIR_FAVOUR", "OUTCOMES", "ERASED",
           "SURVIVES", "UNDETERMINED", "UNCOMPUTABLE", "outcome", "WRONG_IF",
           "READ_IT_YOURSELF"]
