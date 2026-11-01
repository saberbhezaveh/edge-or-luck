"""What the pre-registration fixed, as constants, so the code cannot drift from it.

Every figure here is quoted from `docs/preregistration-calibration.md`. A test
reads the document and checks that each one is still written there, so a change
to one of them has to be a change to the registered text as well.
"""
import datetime as dt

UTC = dt.timezone.utc

# --- the cut (Amendment 1) -----------------------------------------------
CUT = dt.datetime(2025, 10, 1, 0, 0, 0)                  # naive UTC, as the engine reads
AFTER_END = dt.datetime(2026, 3, 29, 23, 59, 59)

# --- the frame (Amendments 1 and 2) --------------------------------------
FRAME_START = dt.datetime(2025, 9, 1, 0, 0, 0)
FRAME_END = dt.datetime(2025, 9, 30, 23, 59, 59)

# --- inclusion (the original document) -----------------------------------
BEFORE_AT_LEAST = 200            # Pikkit's own rule of thumb
AFTER_AT_LEAST = 100             # PROVISIONAL, and the document says so

# --- categories out of the study, in both windows (Amendment 2) ----------
EXCLUDED_TAGS = frozenset({"crypto", "sports", "esports"})
EXCLUDED_FEE_WORDS = ("crypto", "sports")
PRICED_AS = "other"              # first fee 2026-03-30, after AFTER_END

# --- the arithmetic (Amendment 2) ----------------------------------------
REPLICATES = 2000
SEED = 20251001
LEVEL = 0.95
VARIANTS = 1                     # the most generous bar there is

# Prices a resolved market pays. Anything else on a closed market is a last
# trade, not a resolution.
RESOLVED_PRICES = (0.0, 0.5, 1.0)

# Activity that makes a token's price unknowable from trades.
UNPRICED_ACTIVITY = ("SPLIT", "MERGE", "CONVERSION")

# The two lines this venue cannot run, and the only words that set them aside.
# A pre-registration is not edited after the fact, so the C3 clause stays where
# it is -- but as of 1 November 2026 it is DEAD and cannot fire: C3 no longer
# refuses a stopless record, because its bar was never in R
# (docs/economic-bar-without-r.md). The sentence it matches no longer exists in
# engine/checks.py. Consequence, written down in
# docs/transferability-limit.md rather than left to be discovered: pbc's
# 339/1,348 split is not reproducible from the frozen bytes with today's engine.
# The published result stands as computed and is not re-run -- its one look is
# spent. A test pins that this clause is dead, so nobody reads it as live.
SET_ASIDE = {
    "G3": "One half of the book has fewer than",
    "C3": "Without stops there is no R",
}

# The sentence that is published if LIFT is not above zero. Written before the
# result, and pinned by a test so it cannot be softened later.
FALSIFIED = (
    "Measured against public betting records, our verdict did not separate future "
    "results better than ranking those records by their past results. The "
    "statistical content of the sheet did not earn its place on this evidence."
)


def stamp(epoch: int) -> dt.datetime:
    """A venue timestamp as the naive UTC datetime the engine reads."""
    return dt.datetime.fromtimestamp(int(epoch), UTC).replace(tzinfo=None)


def epoch(at: dt.datetime) -> int:
    return int(at.replace(tzinfo=UTC).timestamp())


def excluded(market: dict) -> bool:
    """Out of the study by category, on the tag slugs or the fee type."""
    tags = market.get("tags") or []
    slugs = {str(t.get("slug", "")).strip().lower() for t in tags if isinstance(t, dict)}
    if slugs & EXCLUDED_TAGS:
        return True
    fee_type = str(market.get("feeType") or "").lower()
    return any(word in fee_type for word in EXCLUDED_FEE_WORDS)


def in_frame_window(market: dict) -> bool:
    """Scheduled across September 2025: started by its end, ending after its start."""
    start, end = _iso(market.get("startDate")), _iso(market.get("endDate"))
    if start is None or end is None:
        return False
    return start <= FRAME_END and end >= FRAME_START


def _iso(text):
    if not text:
        return None
    text = str(text).strip().replace("Z", "+00:00").replace(" ", "T")
    if text.endswith("+00"):
        text += ":00"
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(UTC).replace(tzinfo=None)
    return moment


iso = _iso
