"""The third source's one new piece: which markets to listen to.

Written in `docs/preregistration-directory-hip3.md`. Everything else about the
run is the first source's."""
from typing import Callable, List, Mapping, Optional

from analysis.directory import hip3_plan as plan
from analysis.real_record import fetch


def busiest(ask: Callable = fetch.ask, how: Optional[Mapping] = None,
            count: int = plan.MARKETS) -> List[str]:
    """The `count` builder-deployed markets with the largest trailing 24-hour
    traded value as the venue reports it, largest first. A market with no
    value is not eligible. Names only, as `dex:SYMBOL`."""
    how = dict(how or {})
    rows = []
    dexes, _ = ask({"type": "perpDexs"}, **how)
    for one in dexes or ():
        if not isinstance(one, Mapping) or not one.get("name"):
            continue
        answer, _ = ask({"type": "metaAndAssetCtxs", "dex": one["name"]}, **how)
        if not answer:
            continue
        meta, contexts = answer
        for market, context in zip(meta.get("universe", ()), contexts):
            try:
                value = float(context.get("dayNtlVlm") or 0)
            except (TypeError, ValueError):
                continue
            if value > 0 and market.get("name"):
                rows.append((value, str(market["name"])))
    rows.sort(key=lambda row: (-row[0], row[1]))
    return [name for _, name in rows[:count]]
