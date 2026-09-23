"""The one shape every brain speaks in.

A brain -- technical, regime, fundamental, macro, news, quant, the LLM -- looks
at the world and answers with a BrainSignal: one direction, one score, one
confidence, a horizon, why it thinks so, and where the numbers came from. The
Meta Brain can only combine brains that answer in the same shape, so this
module is that shape, and it is enforced rather than described.

The rules a signal must satisfy:

  * **direction is the sign of score.** Above zero is LONG, below is SHORT,
    exactly zero is NEUTRAL. The two can never disagree, because direction is
    not a second opinion. Conviction lives in `confidence`, not in a dead zone
    around zero: a weak bullish read is LONG with a low confidence, never
    NEUTRAL with a score of +5.
  * **abstain means "I don't know."** Then the score is exactly 0 and the
    direction is NEUTRAL, so a brain that abstains cannot still pull the Meta
    Brain's weighted sum. Its measured confidence is reported anyway -- a low
    confidence is usually why it abstained. NEUTRAL without abstain is a
    different answer: "I looked, and there is no edge here."
  * **every signal says why**, with at least one reason, each carrying a stable
    code so reports can count which reasons keep appearing. A signal with a
    view also says **where from**, with at least one source. An abstention may
    have no sources: missing data is a common reason to abstain.
  * **nothing is newer than the signal.** `data_as_of` and every source's
    `as_of` are at or before `created_at`, so a signal cannot be built on data
    that did not exist yet.

The fields are exactly the columns of the `brain_signals` table, so a signal
reaches the trading record without translation and comes back equal.
"""
import json
import math
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from core.timestamps import moment, now, utc  # noqa: E402

BRAINS = CONFIG["brains"]

LONG, SHORT, NEUTRAL = "LONG", "SHORT", "NEUTRAL"
DIRECTIONS = (LONG, SHORT, NEUTRAL)
SCORE_SCALE = 100.0                       # scores run -100..+100, like every engine score
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z")
# One 1Min bar is one minute, so bars per session IS minutes per session.
SESSION_MINUTES = float(CONFIG["volatility"]["bars_per_session"]["1Min"])
INTRADAY = "intraday"
SESSIONS = re.compile(r"([0-9]+)d\Z")

__all__ = ["BrainSignal", "Reason", "Source", "SignalError", "horizon_for",
           "LONG", "SHORT", "NEUTRAL", "INTRADAY"]


class SignalError(ValueError):
    """A brain tried to say something the contract does not allow."""


def horizon_for(minutes):
    """Name a horizon of `minutes` trading minutes in the shared vocabulary.

    A brain should never hard-code the name of its own horizon next to the
    setting that decides it: when [backtest].max_holding_bars changes, the
    name must follow it by itself. Anything that fits inside one session is
    "intraday"; otherwise the shortest configured "<n>d" that covers it.
    """
    minutes = _number(minutes, "a horizon in minutes")
    if minutes <= 0:
        raise SignalError(f"a horizon must be a positive number of minutes, got {minutes}")
    if minutes <= SESSION_MINUTES and INTRADAY in BRAINS["horizons"]:
        return INTRADAY
    sessions = math.ceil(minutes / SESSION_MINUTES)
    by_length = sorted(
        (int(match.group(1)), name)
        for name, match in ((name, SESSIONS.match(name)) for name in BRAINS["horizons"]) if match
    )
    if not by_length:
        raise SignalError(f"[brains].horizons has no '<n>d' horizon for {sessions} sessions")
    for length, name in by_length:
        if length >= sessions:
            return name
    return by_length[-1][1]


# ---------------------------------------------------------------- values

def _text(value, what):
    if not isinstance(value, str) or not value.strip():
        raise SignalError(f"{what} must be a non-empty string, got {value!r}")
    return value.strip()


def _identifier(value, what):
    text = _text(value, what).lower()
    if not IDENTIFIER.match(text):
        raise SignalError(f"{what} must be a lower-case identifier (a-z, 0-9, _), got {value!r}")
    return text


def _number(value, what):
    # A string that looks like a number is still not one: a brain that hands
    # over "42" has a type confusion somewhere, and silence would hide it.
    if isinstance(value, (bool, str)) or value is None:
        raise SignalError(f"{what} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise SignalError(f"{what} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise SignalError(f"{what} must be a finite number, got {value!r}")
    return number


def _within(value, low, high, what):
    number = _number(value, what)
    if not low <= number <= high:
        raise SignalError(f"{what} must be between {low} and {high}, got {number}")
    return number


def _moment(value, what):
    try:
        return moment(value)
    except ValueError as error:
        raise SignalError(f"{what}: {error}") from error


# ---------------------------------------------------------------- reasons and sources

@dataclass(frozen=True, kw_only=True)
class Reason:
    """Why a brain said what it said. The code is stable so reports can count it."""

    code: str
    text: str

    def __post_init__(self):
        object.__setattr__(self, "code", _identifier(self.code, "a reason's code"))
        object.__setattr__(self, "text", _text(self.text, f"the text of reason {self.code!r}"))

    @classmethod
    def of(cls, value):
        """Accept a Reason, a {"code", "text"} mapping, or a (code, text) pair."""
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            unknown = set(value) - {"code", "text"}
            if unknown:
                raise SignalError(f"a reason has fields the contract does not define: {sorted(unknown)}")
            if "code" not in value or "text" not in value:
                raise SignalError(f"a reason needs both a code and a text, got {value!r}")
            return cls(code=value["code"], text=value["text"])
        if isinstance(value, (tuple, list)) and len(value) == 2:
            return cls(code=value[0], text=value[1])
        raise SignalError(f"not a reason: {value!r}")

    def as_dict(self):
        return {"code": self.code, "text": self.text}


@dataclass(frozen=True, kw_only=True)
class Source:
    """Where a claim came from: which data, and as of when."""

    kind: str                    # bars, sec, news, fred, model, config, ...
    ref: str                     # "AAPL 5Min bars", a URL, an accession number
    as_of: object = None         # when that source was current, if it has a moment

    def __post_init__(self):
        object.__setattr__(self, "kind", _identifier(self.kind, "a source's kind"))
        object.__setattr__(self, "ref", _text(self.ref, f"the ref of source {self.kind!r}"))
        if self.as_of is not None:
            object.__setattr__(self, "as_of", _moment(self.as_of, f"the as_of of source {self.kind!r}"))

    @classmethod
    def of(cls, value):
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            unknown = set(value) - {"kind", "ref", "as_of"}
            if unknown:
                raise SignalError(f"a source has fields the contract does not define: {sorted(unknown)}")
            if "kind" not in value or "ref" not in value:
                raise SignalError(f"a source needs both a kind and a ref, got {value!r}")
            return cls(kind=value["kind"], ref=value["ref"], as_of=value.get("as_of"))
        if isinstance(value, (tuple, list)) and len(value) == 2:
            return cls(kind=value[0], ref=value[1])
        raise SignalError(f"not a source: {value!r}")

    def as_dict(self):
        return {"kind": self.kind, "ref": self.ref,
                "as_of": None if self.as_of is None else utc(self.as_of)}


# ---------------------------------------------------------------- the signal

@dataclass(frozen=True, kw_only=True)
class BrainSignal:
    """One brain's answer about one symbol, in the only shape the system accepts."""

    brain: str                   # technical, regime, fundamental, ...
    symbol: str
    score: float                 # -100..+100; its sign IS the direction
    confidence: float            # 0..1, how much the brain trusts its own score
    horizon: str                 # one of [brains].horizons
    version: str                 # this brain's contract version, e.g. "technical/1.0"
    data_as_of: object           # when the newest input behind this signal was complete
    reasons: tuple = ()
    sources: tuple = ()
    direction: str = None        # derived from score when not given
    created_at: object = None    # defaults to now
    abstain: bool = False

    def __post_init__(self):
        set_ = lambda name, value: object.__setattr__(self, name, value)  # noqa: E731

        set_("brain", _identifier(self.brain, "brain"))
        set_("symbol", _text(self.symbol, "symbol").upper())
        set_("version", _text(self.version, "version"))
        set_("score", _within(self.score, -SCORE_SCALE, SCORE_SCALE, "score"))
        set_("confidence", _within(self.confidence, 0.0, 1.0, "confidence"))

        horizon = _text(self.horizon, "horizon")
        if horizon not in BRAINS["horizons"]:
            raise SignalError(
                f"horizon {horizon!r} is not one of [brains].horizons {list(BRAINS['horizons'])}; "
                "brains must name the same horizons or their signals cannot be compared"
            )
        set_("horizon", horizon)

        if not isinstance(self.abstain, (bool, int)) or isinstance(self.abstain, float):
            raise SignalError(f"abstain must be true or false, got {self.abstain!r}")
        set_("abstain", bool(self.abstain))

        set_("reasons", tuple(Reason.of(reason) for reason in self.reasons))
        set_("sources", tuple(Source.of(source) for source in self.sources))
        if not self.reasons:
            raise SignalError(f"{self.brain} gave no reason for its {self.symbol} signal; "
                              "every signal must say why, including an abstention")

        set_("created_at", _moment(now() if self.created_at is None else self.created_at, "created_at"))
        set_("data_as_of", _moment(self.data_as_of, "data_as_of"))

        # --- the rules that make a signal coherent -------------------------
        derived = LONG if self.score > 0 else SHORT if self.score < 0 else NEUTRAL
        if self.direction is None:
            set_("direction", derived)
        else:
            given = _text(self.direction, "direction").upper()
            if given not in DIRECTIONS:
                raise SignalError(f"direction must be one of {DIRECTIONS}, got {self.direction!r}")
            if given != derived:
                raise SignalError(
                    f"{self.brain} says {given} with a score of {self.score:+g}: direction is the sign "
                    f"of the score, so that score means {derived}. Conviction belongs in confidence."
                )
            set_("direction", given)

        if self.abstain and self.score != 0:
            raise SignalError(
                f"{self.brain} abstains on {self.symbol} but still scores {self.score:+g}; "
                '"I don\'t know" carries no weight, so an abstaining score must be 0'
            )
        if not self.abstain and not self.sources:
            raise SignalError(f"{self.brain} gave a {self.direction} view on {self.symbol} with no source; "
                              "only an abstention may have none")
        if self.data_as_of > self.created_at:
            raise SignalError(f"{self.brain} used {self.symbol} data from {utc(self.data_as_of)}, after the "
                              f"signal was made at {utc(self.created_at)}: that data did not exist yet")
        for source in self.sources:
            if source.as_of is not None and source.as_of > self.created_at:
                raise SignalError(f"source {source.kind}:{source.ref} is dated {utc(source.as_of)}, "
                                  f"after the signal was made at {utc(self.created_at)}")

    # ------------------------------------------------------------ reading

    @property
    def is_actionable(self):
        """True only when this brain names a side it is willing to stand behind."""
        return not self.abstain and self.direction != NEUTRAL

    @property
    def reason_codes(self):
        return tuple(reason.code for reason in self.reasons)

    @property
    def weighted_score(self):
        """The score the Meta Brain may use: zero unless the brain has a view."""
        return 0.0 if self.abstain else self.score * self.confidence

    def summary(self):
        state = "ABSTAIN" if self.abstain else self.direction
        return (f"{self.brain} {self.symbol} {state} {self.score:+.1f} "
                f"(confidence {self.confidence:.2f}, {self.horizon})")

    def replace(self, **changes):
        """A changed copy -- re-validated, because every signal is validated."""
        return replace(self, **changes)

    # ------------------------------------------------------------ the record

    def as_dict(self):
        """Plain JSON types, the same field names the database uses."""
        return {
            "brain": self.brain,
            "version": self.version,
            "symbol": self.symbol,
            "created_at": utc(self.created_at),
            "data_as_of": utc(self.data_as_of),
            "direction": self.direction,
            "score": self.score,
            "confidence": self.confidence,
            "horizon": self.horizon,
            "abstain": self.abstain,
            "reasons": [reason.as_dict() for reason in self.reasons],
            "sources": [source.as_dict() for source in self.sources],
        }

    def to_row(self, run_id, decision_id=None):
        """Exactly the columns of `brain_signals`."""
        row = self.as_dict()
        row["abstain"] = int(self.abstain)
        row["reasons"] = json.dumps(row["reasons"], sort_keys=True)
        row["sources"] = json.dumps(row["sources"], sort_keys=True)
        row["run_id"] = int(run_id)
        row["decision_id"] = None if decision_id is None else int(decision_id)
        return row

    @classmethod
    def from_row(cls, row):
        """Rebuild a signal from a `brain_signals` row (or from as_dict)."""
        row = dict(row)
        reasons = row.get("reasons") or []
        sources = row.get("sources") or []
        return cls(
            brain=row["brain"],
            version=row["version"],
            symbol=row["symbol"],
            created_at=row["created_at"],
            data_as_of=row["data_as_of"],
            direction=row["direction"],
            score=row["score"],
            confidence=row["confidence"],
            horizon=row["horizon"],
            abstain=bool(row.get("abstain", False)),
            reasons=json.loads(reasons) if isinstance(reasons, str) else reasons,
            sources=json.loads(sources) if isinstance(sources, str) else sources,
        )

    # ------------------------------------------------------------ building

    @classmethod
    def abstained(cls, *, brain, symbol, horizon, version, reasons, data_as_of,
                  confidence=0.0, sources=(), created_at=None):
        """"I don't know" -- the answer a brain must be able to give."""
        return cls(brain=brain, symbol=symbol, score=0.0, confidence=confidence, horizon=horizon,
                   version=version, data_as_of=data_as_of, reasons=reasons, sources=sources,
                   created_at=created_at, abstain=True)
