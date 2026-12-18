"""A wallet's fills into the two records the study reads: before the cut, after it.

Every rule is Amendment 2's ("What a position is"). Every drop is counted in
`Dropped`, because a study that loses rows quietly is a study whose sample was
chosen by its code.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

from analysis.pbc import design
from engine.pairing import BUY, FIFO, SELL, Fill, pair
from engine.record import LIVE, Record, read


@dataclass
class Dropped:
    sells_with_nothing_to_close: float = 0.0      # shares
    fills_after_resolution: int = 0
    fills_in_markets_split_merged_or_converted: int = 0
    fills_in_excluded_markets: int = 0
    fills_in_markets_the_venue_did_not_list: int = 0
    positions_across_the_cut: int = 0
    positions_closed_after_the_window: int = 0
    activity_without_a_market: int = 0

    def as_dict(self):
        return dict(self.__dict__)


@dataclass
class Resolution:
    at: object                 # naive UTC datetime
    price: Dict[str, float]    # token -> what it paid


def resolution(market: Mapping) -> Optional[Resolution]:
    """How a market resolved, or None if it had not by the venue's own account.

    Closed, with every outcome price exactly 0, a half or 1, and a time. A closed
    market showing 0.9995 is a last trade, not a resolution.
    """
    if not market.get("closed"):
        return None
    try:
        tokens = _listed(market.get("clobTokenIds"))
        prices = [float(p) for p in _listed(market.get("outcomePrices"))]
    except (TypeError, ValueError):
        return None
    if not tokens or len(tokens) != len(prices):
        return None
    if any(p not in design.RESOLVED_PRICES for p in prices):
        return None
    at = design.iso(market.get("closedTime")) or design.iso(market.get("umaEndDate"))
    if at is None:
        return None
    return Resolution(at, {str(t): p for t, p in zip(tokens, prices)})


def _listed(value):
    if isinstance(value, str):
        value = json.loads(value)
    return list(value or [])


def fills_for(rows: List[Mapping], markets: Mapping[str, Mapping],
              unpriced: set, dropped: Dropped,
              excluded=design.excluded, until=design.AFTER_END) -> List[Fill]:
    """Trades as fills, with resolution fills added, sales without a lot cut."""
    by_token = defaultdict(list)
    condition_of = {}
    for row in rows:
        condition = row.get("condition_id")
        market = markets.get(condition)
        if market is None:
            dropped.fills_in_markets_the_venue_did_not_list += 1
            continue
        if excluded(market):
            dropped.fills_in_excluded_markets += 1
            continue
        if condition in unpriced:
            dropped.fills_in_markets_split_merged_or_converted += 1
            continue
        token = str(row.get("token_id"))
        condition_of[token] = condition
        by_token[token].append(row)

    fills: List[Fill] = []
    for token in sorted(by_token):
        market = markets[condition_of[token]]
        resolved = resolution(market)
        held = 0.0
        # Stable on time, and then on the venue's own order within one second.
        ordered = sorted(by_token[token], key=lambda r: int(r["timestamp"]))
        for row in ordered:
            at = design.stamp(row["timestamp"])
            if resolved is not None and at > resolved.at:
                dropped.fills_after_resolution += 1
                continue
            side = BUY if str(row["side"]).upper() == "BUY" else SELL
            size = float(row["size"])
            price = float(row["price"])
            if side == SELL and size > held:
                # Tokens from a split, merge, conversion or transfer: nothing
                # was bought, so there is nothing to close.
                dropped.sells_with_nothing_to_close += size - held
                size = held
            if size <= 0:
                continue
            held += size if side == BUY else -size
            fills.append(Fill(token, at, side, size, price))
        if (resolved is not None and held > 0 and resolved.at <= until
                and token in resolved.price):
            fills.append(Fill(token, resolved.at, SELL, held, resolved.price[token]))
    return fills, condition_of


@dataclass
class Records:
    before: Optional[Record]
    after: Optional[Record]
    before_count: int
    after_count: int
    dropped: Dropped = field(default_factory=Dropped)


def records(trades: List[Mapping], activity: List[Mapping],
            markets: Mapping[str, Mapping], rule: str = FIFO) -> Records:
    """The wallet's before-cut and after-cut records under one pairing rule."""
    dropped = Dropped()
    unpriced = set()
    for row in activity:
        if str(row.get("type", "")).upper() in design.UNPRICED_ACTIVITY:
            if row.get("condition_id"):
                unpriced.add(row["condition_id"])
            else:
                dropped.activity_without_a_market += 1

    fills, condition_of = fills_for(trades, markets, unpriced, dropped)
    paired, _, _ = pair(fills, rule)

    before, after = [], []
    for row in paired:
        row = dict(row, symbol=condition_of.get(row["symbol"], row["symbol"]),
                   category=design.PRICED_AS)
        if row["exit_at"] < design.CUT:
            before.append(row)
        elif row["entry_at"] >= design.CUT:
            if row["exit_at"] <= design.AFTER_END:
                after.append(row)
            else:
                dropped.positions_closed_after_the_window += 1
        else:
            dropped.positions_across_the_cut += 1

    def as_record(rows):
        if not rows:
            return None
        return read(rows, provenance=LIVE, variants_tried=design.VARIANTS,
                    extras_columns=("category",))

    return Records(as_record(before), as_record(after), len(before), len(after), dropped)


__all__ = ["Dropped", "Resolution", "resolution", "fills_for", "records", "Records"]
