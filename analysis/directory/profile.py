"""What a Trader's page may say about how it trades, and nothing that finds it.

Written in `docs/preregistration-directory.md`, "Amendment, 21 December 2026:
what a Trader's page shows". A profile is a handful of COARSE aggregates of a
stretch of trades: counts, shares, percentages of the price move, a median hold
time, a band for the size and a band for how many markets. Never a dollar
figure, an exact time, a market's name or one trade: anyone could search the
venue's public data for a pattern made of those, and find the wallet. The moves
are of the prices the wallet traded at, before any cost, which is the kindest
reading and not an account's return.

It is additive on purpose: `trades`, `wins` and `sum_move_pct` of several
stretches add up, so a page can say "in all, N trades" without any one trade.
"""
import statistics
from typing import Iterable, Mapping, Sequence

#: Every key a profile may have. Nothing else is saved in public.
KEYS = ("trades", "wins", "sum_move_pct", "median_move_pct", "median_hold_h",
        "size_band", "markets_band", "category")

SIZE_BANDS = ((100, "under $100"), (1_000, "$100 to $1,000"),
              (10_000, "$1,000 to $10,000"), (100_000, "$10,000 to $100,000"))
SIZE_TOP = "over $100,000"
MARKETS_BANDS = ((2, "1 to 2"), (10, "3 to 10"), (30, "11 to 30"))
MARKETS_TOP = "more than 30"
CATEGORIES = ("BTC and ETH only", "mostly BTC and ETH", "mostly other coins",
              "builder-deployed markets", "prediction markets", "mixed")
ALLOWED_TEXT = (frozenset(label for _, label in SIZE_BANDS) | {SIZE_TOP}
                | frozenset(label for _, label in MARKETS_BANDS)
                | {MARKETS_TOP} | frozenset(CATEGORIES))
MAJORS = ("BTC", "ETH")


def _band(value: float, bands, top: str) -> str:
    for limit, label in bands:
        if value < limit:
            return label
    return top


def _category(symbols: Iterable[str], prediction: bool) -> str:
    names = [str(one) for one in symbols]
    if prediction:
        return "prediction markets"
    if names and all(":" in one for one in names):
        return "builder-deployed markets"
    majors = sum(1 for one in names if one.split("-")[0].split("/")[0].upper()
                 in MAJORS)
    if names and majors == len(names):
        return "BTC and ETH only"
    if names and majors * 2 > len(names):
        return "mostly BTC and ETH"
    if names and majors == 0:
        return "mostly other coins"
    return "mixed"


def of(trades: Sequence, prediction: bool = False) -> Mapping:
    """The profile of a list of `engine.record.Trade`. Empty in, nothing out."""
    moves, notionals, holds, symbols, wins = [], [], [], [], 0
    for one in trades:
        if not one.entry_price:
            continue
        sign = 1.0 if one.direction == "long" else -1.0
        move = 100.0 * sign * (one.exit_price - one.entry_price) / one.entry_price
        moves.append(move)
        wins += 1 if move > 0 else 0
        notionals.append(abs(one.size) * one.entry_price)
        holds.append((one.exit_at - one.entry_at).total_seconds() / 3600.0)
        symbols.append(one.symbol)
    if not moves:
        return {}
    return {
        "trades": len(moves), "wins": wins,
        "sum_move_pct": round(sum(moves), 1),
        "median_move_pct": round(statistics.median(moves), 2),
        "median_hold_h": round(statistics.median(holds), 1),
        "size_band": _band(statistics.median(notionals), SIZE_BANDS, SIZE_TOP),
        "markets_band": _band(len(set(symbols)), MARKETS_BANDS, MARKETS_TOP),
        "category": _category(set(symbols), prediction),
    }


def check(one: Mapping, where: str = "a profile") -> None:
    """Refuse a profile with a key it may not have or a value that is not a
    number or one of the fixed phrases."""
    from analysis.directory import entries
    extra = set(one) - set(KEYS)
    if extra:
        raise ValueError("keys a profile may not have: {}".format(sorted(extra)))
    for name, value in one.items():
        if isinstance(value, bool):
            raise ValueError("{}: {} is not a number".format(where, name))
        if isinstance(value, (int, float)):
            continue
        if value not in ALLOWED_TEXT or entries.ADDRESS.search(str(value)):
            raise ValueError("{}: {} says something that is not a band".format(
                where, name))


def combined(profiles: Iterable[Mapping]) -> Mapping:
    """What several stretches add up to: trades, wins and the sum of moves."""
    held = [one for one in profiles if one]
    if not held:
        return {}
    trades = sum(one["trades"] for one in held)
    return {"trades": trades, "wins": sum(one["wins"] for one in held),
            "sum_move_pct": round(sum(one["sum_move_pct"] for one in held), 1)}


def hold_words(hours: float) -> str:
    if hours < 1:
        return "under an hour"
    if hours < 48:
        return "{:g} hours".format(round(hours))
    return "{:g} days".format(round(hours / 24))
