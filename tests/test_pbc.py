"""The calibration study's machinery, on made-up rows: no venue record is read here.

What is pinned: that the code applies the rules the pre-registration wrote down
(and that those rules are still written there), that every drop is counted, that
the separator can vary on this venue, and that the study refuses to run before
the data's hashes are committed.
"""
import datetime as dt
import json
import random
import subprocess
from pathlib import Path

import numpy as np
import pytest

from analysis.pbc import design, fetch, study
from analysis.pbc.positions import records, resolution
from engine.checks import inspect
from engine.markets.prediction import PolymarketCost
from engine.record import LIVE, read
from engine.sheet import FAIL, PASS

DOC = Path(__file__).resolve().parents[1] / "docs" / "preregistration-calibration.md"
TEXT = DOC.read_text()


# --- the code says what the document says -------------------------------

@pytest.mark.parametrize("written", [
    "2025-10-01", "2026-03-29", "2025-09-01", "2025-09-30",
    "at least **200 settled bets before**", "at least **100 settled bets after**",
    "2,000 replicates", "seed 20251001", "95% percentile interval",
    "`crypto`, `sports` or `esports`", "`ours` is **0**", "floor(n/2)",
])
def test_every_rule_in_the_code_is_written_in_the_registration(written):
    assert written in " ".join(TEXT.split())


def test_the_constants_are_the_registered_ones():
    assert design.CUT == dt.datetime(2025, 10, 1)
    assert design.AFTER_END.date() == dt.date(2026, 3, 29)
    assert (design.BEFORE_AT_LEAST, design.AFTER_AT_LEAST) == (200, 100)
    assert (design.REPLICATES, design.SEED, design.LEVEL) == (2000, 20251001, 0.95)
    assert design.EXCLUDED_TAGS == {"crypto", "sports", "esports"}


def test_the_sentence_that_gets_published_is_the_one_written_before_the_result():
    flat = " ".join(TEXT.replace("> ", "").split())
    assert design.FALSIFIED in flat


# --- the separator can vary on this venue --------------------------------

def _record(edge, n=400, seed=1):
    rng = random.Random(seed)
    rows = []
    t0 = dt.datetime(2025, 3, 1)
    for i in range(n):
        price = rng.uniform(0.2, 0.8)
        won = rng.random() < price + edge
        rows.append(dict(symbol="m%d" % i, entry_at=t0 + dt.timedelta(hours=10 * i),
                         exit_at=t0 + dt.timedelta(hours=10 * i + 5), direction="long",
                         entry_price=price, exit_price=1.0 if won else 0.0, size=100,
                         stop_price="", commission="", category="other"))
    return read(rows, provenance=LIVE, variants_tried=1, extras_columns=("category",))


def test_a_strong_record_is_not_proven_by_the_sheet_and_that_is_why_amendment_2_exists():
    """Amendment 2's conclusion survives, on ONE leg instead of two.

    It said a venue with no stops and no short side can never say PROVEN,
    because C3 and G3 cannot run. C3's half was our own defect, corrected on
    1 November 2026, so it runs now. G3's half is a real property of a market
    where everybody only buys, and it alone still holds the verdict back."""
    sheet = inspect(_record(0.15), PolymarketCost())
    assert sheet.verdict == "not_proven"
    assert {f.code for f in sheet.not_run} == {"G3"}
    assert sheet.by_code("C3").outcome in (PASS, FAIL)


def test_the_separator_passes_a_strong_record_and_says_which_lines_it_set_aside():
    sheet = inspect(_record(0.15), PolymarketCost())
    assert study.passed(sheet)
    assert sorted(study.set_aside(sheet)) == ["G3"]


def test_the_c3_clause_of_the_preregistered_separator_is_dead_and_not_pretending():
    """The pre-registration's C3 clause is left in place -- a pre-registration is
    not edited after the fact -- but it can no longer fire, because the sentence
    it matches no longer exists. A clause that cannot fire has to be known to be
    dead rather than read as live; this is the same lesson as the guards that had
    never fired in the risk engine."""
    from engine import checks
    source = inspect_source(checks)
    assert design.SET_ASIDE["C3"] not in source
    assert design.SET_ASIDE["G3"] in source


def test_the_separator_does_not_pass_a_record_with_no_edge():
    assert not study.passed(inspect(_record(0.0, seed=3), PolymarketCost()))


def test_a_line_not_run_for_any_other_reason_is_not_set_aside():
    from dataclasses import replace
    from engine.sheet import Finding, NOT_RUN
    sheet = inspect(_record(0.15), PolymarketCost())
    findings = [Finding("C3", NOT_RUN, "Not every trade could be priced.")
                if f.code == "C3" else f for f in sheet.findings]
    assert not study.passed(replace(sheet, findings=findings))


# --- positions ---------------------------------------------------------------

def _market(condition, tokens=("t1", "t2"), prices=("1", "0"), closed=True,
            closed_at="2025-09-11 15:25:07+00", tags=("politics",), fee=None):
    return {"conditionId": condition, "closed": closed,
            "clobTokenIds": json.dumps(list(tokens)),
            "outcomePrices": json.dumps(list(prices)),
            "closedTime": closed_at, "tags": [{"slug": t} for t in tags],
            "feeType": fee}


def _trade(condition, token, side, size, price, at):
    return {"condition_id": condition, "token_id": token, "side": side, "size": size,
            "price": price, "timestamp": design.epoch(at)}


def test_a_closed_market_at_a_last_trade_price_has_not_resolved():
    assert resolution(_market("c", prices=("0.9995", "0.0005"))) is None
    assert resolution(_market("c", closed=False)) is None
    done = resolution(_market("c"))
    assert done.at == dt.datetime(2025, 9, 11, 15, 25, 7)
    assert done.price == {"t1": 1.0, "t2": 0.0}


def test_a_token_held_to_the_end_is_closed_at_what_it_paid():
    markets = {"c": _market("c")}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 9, 1))], [], markets)
    trade = got.before.trades[0]
    assert (trade.entry_price, trade.exit_price, trade.size) == (0.4, 1.0, 10)
    assert trade.symbol == "c"


def test_a_sale_with_nothing_to_close_is_dropped_and_counted():
    markets = {"c": _market("c")}
    got = records([_trade("c", "t1", "SELL", 5, 0.6, dt.datetime(2025, 9, 1))], [], markets)
    assert got.before is None
    assert got.dropped.sells_with_nothing_to_close == 5


def test_a_market_the_wallet_split_in_is_left_out_and_counted():
    markets = {"c": _market("c")}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 9, 1))],
                  [{"type": "SPLIT", "condition_id": "c"}], markets)
    assert got.before is None
    assert got.dropped.fills_in_markets_split_merged_or_converted == 1


@pytest.mark.parametrize("tags,fee", [(("crypto",), None), (("nfl", "sports"), None),
                                      (("politics",), "sports_fees_v2")])
def test_crypto_and_sports_are_out_by_tag_or_by_fee_type(tags, fee):
    markets = {"c": _market("c", tags=tags, fee=fee)}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 9, 1))], [], markets)
    assert got.before is None and got.dropped.fills_in_excluded_markets == 1


def test_a_position_across_the_cut_is_in_neither_window_and_is_counted():
    markets = {"c": _market("c", closed_at="2025-10-05 00:00:00+00")}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 9, 20))], [], markets)
    assert got.before is None and got.after is None
    assert got.dropped.positions_across_the_cut == 1


def test_after_the_cut_a_position_must_open_after_it_and_close_inside_the_window():
    markets = {"c": _market("c", closed_at="2026-01-10 00:00:00+00"),
               "d": _market("d", tokens=("u1", "u2"), closed=False)}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 11, 1)),
                   _trade("d", "u1", "BUY", 10, 0.4, dt.datetime(2025, 11, 1))], [], markets)
    assert got.after_count == 1                      # d never resolved: still open
    assert got.after.trades[0].exit_at == dt.datetime(2026, 1, 10)


def test_a_fill_after_resolution_is_dropped_and_counted():
    markets = {"c": _market("c")}
    got = records([_trade("c", "t1", "BUY", 10, 0.4, dt.datetime(2025, 9, 1)),
                   _trade("c", "t1", "SELL", 10, 0.9, dt.datetime(2025, 9, 12))], [], markets)
    assert got.dropped.fills_after_resolution == 1
    assert got.before.trades[0].exit_price == 1.0


def test_fifo_and_lifo_pair_the_same_fills_differently_and_keep_the_total():
    markets = {"c": _market("c", closed=False)}
    rows = [_trade("c", "t1", "BUY", 10, 0.3, dt.datetime(2025, 9, 1)),
            _trade("c", "t1", "BUY", 10, 0.5, dt.datetime(2025, 9, 2)),
            _trade("c", "t1", "SELL", 10, 0.6, dt.datetime(2025, 9, 3))]
    fifo = records(rows, [], markets, "fifo").before.trades
    lifo = records(rows, [], markets, "lifo").before.trades
    assert fifo[0].entry_price == 0.3 and lifo[0].entry_price == 0.5


# --- the arithmetic ----------------------------------------------------------

def _wallet(name, passed, in_sample, after, days=None):
    days = days if days is not None else list(range(len(after)))
    return study.Wallet(name, passed=passed, in_sample=in_sample,
                        after_days=np.array(days), after_bps=np.array(after, dtype=float))


def test_halves_give_the_odd_middle_to_the_bottom_and_break_ties_by_address():
    top, bottom = study.halves({"b": 1.0, "a": 1.0, "c": 0.0})
    assert top == {"a"} and bottom == {"b", "c"}


def test_a_verdict_that_never_varies_separates_nothing():
    wallets = [_wallet("a", False, 5, [10]), _wallet("b", False, -5, [-10])]
    value, ours, naive = study.lift(wallets)
    assert ours == 0.0 and naive == 20.0 and value == -20.0


def test_a_verdict_that_beats_ranking_on_the_past_has_a_positive_lift():
    # The past ranks a and b wrongly; the verdict ranks them rightly.
    wallets = [_wallet("a", True, -5, [10]), _wallet("b", False, 5, [-10])]
    value, ours, naive = study.lift(wallets)
    assert ours == 20.0 and naive == -20.0 and value == 40.0


def test_the_bootstrap_is_seeded_and_brackets_a_clear_effect():
    rng = np.random.default_rng(0)
    wallets = []
    for i in range(40):
        good = i % 2 == 0
        after = rng.normal(50 if good else -50, 20, 30)
        wallets.append(_wallet("w%02d" % i, good, rng.normal(), after, list(range(30))))
    first = study.bootstrap(wallets, replicates=300)
    assert first == study.bootstrap(wallets, replicates=300)
    value = study.lift(wallets)[0]
    assert first[0] <= value <= first[1]
    assert study.reading(value, *first) == "separates"


def test_an_interval_across_zero_is_underpowered_whatever_the_point_says():
    assert study.reading(-3.0, -5.0, 1.0) == "underpowered"
    assert study.reading(3.0, -1.0, 5.0) == "underpowered"
    assert study.reading(-3.0, -5.0, -1.0) == "does not separate"


# --- the freeze --------------------------------------------------------------

def _repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    data = tmp_path / "data"
    fetch.write_lines(data / "a.jsonl.gz", [{"x": 1}])
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": {"a.jsonl.gz": fetch.sha256(data / "a.jsonl.gz")},
                                    "combined_sha256": "x"}))
    return data, manifest


def test_the_study_refuses_to_run_before_the_manifest_is_committed(tmp_path):
    data, manifest = _repo(tmp_path)
    with pytest.raises(study.NotFrozen, match="never been committed"):
        study.check_frozen(tmp_path, manifest, data)


def test_the_study_refuses_to_run_if_a_frozen_file_has_changed(tmp_path):
    data, manifest = _repo(tmp_path)
    subprocess.run(["git", "add", "manifest.json"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "freeze"], cwd=tmp_path, check=True)
    study.check_frozen(tmp_path, manifest, data)          # passes as committed
    fetch.write_lines(data / "a.jsonl.gz", [{"x": 2}])
    with pytest.raises(study.NotFrozen, match="no longer matches"):
        study.check_frozen(tmp_path, manifest, data)


def test_a_file_is_never_half_written_under_its_final_name(tmp_path, monkeypatch):
    def broken():
        yield {"x": 1}
        raise RuntimeError("cut off")
    with pytest.raises(RuntimeError):
        fetch.write_lines(tmp_path / "f.jsonl.gz", broken())
    assert not (tmp_path / "f.jsonl.gz").exists()


# --- the frame stage stops early only on a feed that runs newest first --

def _feed(pages):
    def fake(url, params, tries=8):
        index = int(params.get("cursor", 0))
        return {"data": pages[index],
                "pagination": {"next_cursor": str(index + 1) if index + 1 < len(pages) else None}}
    return fake


def test_the_frame_keeps_september_and_stops_once_a_newest_first_feed_is_past_it(
        tmp_path, monkeypatch):
    inside, before, after = (design.epoch(dt.datetime(2025, 9, d)) for d in (15, 1, 1))
    after = design.epoch(dt.datetime(2025, 11, 1))
    before = design.epoch(dt.datetime(2025, 8, 1))
    pages = [[{"timestamp": after, "proxy_wallet": "z"}, {"timestamp": inside, "proxy_wallet": "a"}],
             [{"timestamp": before, "proxy_wallet": "b"}],
             [{"timestamp": before - 10, "proxy_wallet": "never-read"}]]
    calls = []
    fake = _feed(pages)
    monkeypatch.setattr(fetch, "get", lambda u, p, tries=8: calls.append(p) or fake(u, p))
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    fetch._frame_batch(0, ["c"])
    kept = list(fetch.read_lines(tmp_path / "frame" / "000000.jsonl.gz"))
    assert [r["proxy_wallet"] for r in kept] == ["a"]
    assert len(calls) == 2


# --- one wallet, end to end, through the engine ---------------------------

def test_one_wallet_that_meets_the_rule_comes_out_with_a_verdict_and_both_samples():
    rng = random.Random(7)
    markets, lines = {}, []
    def position(i, opened):
        condition = "c%04d" % i
        closes = opened + dt.timedelta(days=2)
        won = rng.random() < 0.5
        markets[condition] = _market(condition, tokens=("y%d" % i, "n%d" % i),
                                     prices=("1", "0") if won else ("0", "1"),
                                     closed_at=closes.strftime("%Y-%m-%d %H:%M:%S+00"))
        kind = "pre" if opened < design.CUT else "post"
        lines.append({"kind": kind, "row": _trade(condition, "y%d" % i, "BUY", 10,
                                                  round(rng.uniform(0.3, 0.7), 2), opened)})
    for i in range(220):
        position(i, dt.datetime(2025, 3, 1) + dt.timedelta(hours=12 * i))
    for i in range(220, 340):
        position(i, dt.datetime(2025, 10, 2) + dt.timedelta(hours=12 * (i - 220)))
    lines.append({"kind": "done", "prescreened_out": False})
    got = study.one_wallet("0xabc", lines, markets, PolymarketCost())
    assert got.excluded_because is None
    assert (got.before_count, got.after_count) == (220, 120)
    assert got.passed in (True, False) and got.passed_lifo == got.passed
    assert len(got.after_bps) == 120 and np.isfinite(got.after_bps).all()


def test_a_wallet_short_of_the_after_count_is_excluded_and_says_why():
    lines = [{"kind": "done", "prescreened_out": True}]
    got = study.one_wallet("0xabc", lines, {}, PolymarketCost())
    assert got.excluded_because.startswith("fewer than 200 before")


# --- the probe separates "this wallet has none" from "the filter is wrong" ---

def test_the_probe_asks_for_activity_a_second_time_with_no_filter(monkeypatch):
    """An empty filtered answer could mean the wallet never split, or that the
    filter's spelling is wrong and every wallet will come back empty. The probe
    has to be able to tell those apart before hours are spent on stage 3."""
    asked, said = [], []

    def fake(url, params, tries=8):
        asked.append(params)
        if url.endswith("/markets/keyset"):
            return {"markets": [{"conditionId": "c", "startDate": "2025-09-02T00:00:00Z",
                                 "endDate": "2025-09-20T00:00:00Z",
                                 "closedTime": "2025-09-21 00:00:00+00",
                                 "clobTokenIds": '["1","2"]',
                                 "outcomePrices": '["1","0"]', "tags": []}]}
        if url.endswith("/v2/trades"):
            return {"data": [{"timestamp": 1756800000, "proxy_wallet": "0xw"}],
                    "pagination": {"next_cursor": ""}}
        if "type" in params:                       # the filtered ask: nothing
            return {"data": []}
        return {"data": [{"type": "SPLIT"}, {"type": "REDEEM"}]}   # unfiltered

    monkeypatch.setattr(fetch, "get", fake)
    monkeypatch.setattr(fetch, "_say", lambda *parts: said.append(" ".join(map(str, parts))))
    fetch.probe()

    assert any("type" in p for p in asked), "the filtered ask is still made"
    assert any("type" not in p and "user" in p and "limit" in p and "start" in p
               for p in asked[2:]), "and one ask carries no type filter at all"
    assert any("unfiltered" in line and "SPLIT" in line for line in said)
    # and then asks for a type the wallet certainly has, alone, in a comma list,
    # and next to one of the three the study wants
    types = [p["type"] for p in asked if "type" in p]
    assert "SPLIT,MERGE,CONVERSION" in types
    assert "REDEEM" in types, "one ask carries a single type the wallet has"
    assert "REDEEM,SPLIT" in types, "one ask carries a comma list"
    assert "REDEEM,CONVERSION" in types, "one ask mixes it with a wanted type"


# --- stage 1 walks a cursor, because the venue refuses a deep offset ---------

def test_the_market_frame_is_walked_by_cursor_not_by_offset(tmp_path, monkeypatch):
    """The venue answers 422 -- "offset too large, use /markets/keyset for deeper
    pagination" -- past about two thousand rows, and September 2025 has far more
    markets than that. So stage 1 asks the keyset endpoint and hands back the
    cursor it was given, never an offset."""
    asked = []

    def fake(url, params, tries=8):
        asked.append((url, dict(params)))
        if params["closed"] == "true" and params["start_date_min"].startswith("2020-01"):
            if "after_cursor" not in params:
                return {"markets": [{"conditionId": "c1"}, {"conditionId": "c2"}],
                        "next_cursor": "MTAw"}
            return {"markets": [{"conditionId": "c2"}, {"conditionId": "c3"}]}
        if params["closed"] == "false" and params["start_date_min"].startswith("2020-01"):
            return {"markets": [{"conditionId": "c4"}]}
        return {"markets": []}

    monkeypatch.setattr(fetch, "get", fake)
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "_say", lambda *parts: None)
    fetch.stage_markets()

    assert all(url.endswith("/markets/keyset") for url, _ in asked)
    assert not any("offset" in params for _, params in asked)
    handed = [p["after_cursor"] for _, p in asked if "after_cursor" in p]
    assert handed == ["MTAw"], "the cursor is handed back verbatim"
    assert all(params["limit"] <= 100 for _, params in asked), "the endpoint caps limit at 100"
    kept = [m["conditionId"] for m in fetch.read_lines(tmp_path / "markets_frame.jsonl.gz")]
    assert sorted(kept) == ["c1", "c2", "c3", "c4"], "each market once, both closed states"
    assert len(kept) == 4, "the duplicate across pages is dropped, not kept twice"


def test_the_start_date_axis_is_covered_without_a_gap():
    """Every market in the frame has to fall in exactly one slice or the walk
    loses it silently. Consecutive slices meet; the first starts before the
    venue existed and the last ends on the frame's last start."""
    slices = fetch.market_slices()
    assert slices[0][0] == fetch.AXIS_FLOOR
    assert slices[-1][1] == fetch.AXIS_CEILING
    assert all(a[1] == b[0] for a, b in zip(slices, slices[1:])), "no gap, no overlap"


def test_a_slice_the_venue_cannot_serve_is_halved_and_then_written_down(tmp_path,
                                                                        monkeypatch):
    """The real walk died twice at the same market: /markets/keyset answered 500
    to one cursor, eight times running. It is the venue's fault and not ours to
    fix, so a failing slice is halved until it works -- and a slice still broken
    an hour wide becomes a hole the manifest carries, not a silence."""
    broken = dt.datetime(2020, 1, 5, 7, 30)
    tried = []

    def fake(url, params, tries=8):
        lo = dt.datetime.strptime(params["start_date_min"], "%Y-%m-%dT%H:%M:%SZ")
        hi = dt.datetime.strptime(params["start_date_max"], "%Y-%m-%dT%H:%M:%SZ")
        tried.append((lo, hi))
        if lo <= broken < hi:
            raise RuntimeError("500 internal server error")
        return {"markets": [{"conditionId": "{}".format(lo.date())}]}

    monkeypatch.setattr(fetch, "get", fake)
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "_say", lambda *parts: None)
    state = {"done": [], "pages": 0, "rows": 0, "holes": []}
    fetch._collect_slice("true", dt.datetime(2020, 1, 1), dt.datetime(2020, 2, 1),
                         state, tmp_path)

    assert state["rows"] > 0, "the parts of the month that work are still kept"
    assert len(state["holes"]) == 1
    hole = state["holes"][0]
    span = (dt.datetime.strptime(hole["to"], "%Y-%m-%dT%H:%M:%SZ")
            - dt.datetime.strptime(hole["from"], "%Y-%m-%dT%H:%M:%SZ"))
    assert span <= dt.timedelta(hours=1), "it narrowed the hole to an hour before giving up"
    assert "500" in hole["why"], "and wrote down what the venue said"


def test_the_market_walk_keeps_each_page_and_picks_up_where_it_stopped(tmp_path,
                                                                       monkeypatch):
    """Stage 1 walks tens of thousands of rows. Holding them in memory to the end
    meant one dropped request cost the whole walk, so every page is on disk and
    every finished slice is written down before the next is asked for -- and a
    run that is killed partway resumes at the slice it was on."""
    calls = []

    def fake(url, params, tries=8):
        calls.append(params["start_date_min"])
        if len(calls) == 3:
            raise KeyboardInterrupt           # the user hit Ctrl+C
        return {"markets": [{"conditionId": params["start_date_min"]}]}

    monkeypatch.setattr(fetch, "get", fake)
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "_say", lambda *parts: None)
    with pytest.raises(KeyboardInterrupt):
        fetch._walk_market_list("true")

    saved = json.loads((tmp_path / "markets" / "true.state.json").read_text())
    assert len(saved["done"]) == 2, "the two slices that finished were written down"
    assert saved["rows"] == 2
    assert (tmp_path / "markets" / "true_000000.jsonl.gz").exists()

    calls.clear()
    monkeypatch.setattr(fetch, "get",
                        lambda url, params, tries=8: calls.append(
                            params["start_date_min"]) or {"markets": [{"conditionId": "x"}]})
    fetch._walk_market_list("true")
    assert len(calls) == len(fetch.market_slices()) - 2, "it resumed, it did not restart"
    again = json.loads((tmp_path / "markets" / "true.state.json").read_text())
    assert len(again["done"]) == len(fetch.market_slices())


def test_the_manifest_carries_the_windows_the_venue_never_served(tmp_path, monkeypatch):
    """A hole in the market list changes what the study could have seen. It is
    the venue's, not ours, but it belongs in the frozen record either way --
    counted, not left as a silence."""
    (tmp_path / "markets").mkdir(parents=True)
    (tmp_path / "markets" / "true.state.json").write_text(json.dumps(
        {"done": [], "pages": 0, "rows": 0,
         "holes": [{"closed": "true", "from": "2020-01-05T07:00:00Z",
                    "to": "2020-01-05T08:00:00Z", "why": "500 internal server error"}]}))
    fetch.write_lines(tmp_path / "markets_frame.jsonl.gz", [])
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "frame_wallets", lambda: [])
    manifest = fetch.build_manifest()
    assert manifest["counts"]["market_list_windows_the_venue_never_served"] == 1
    assert manifest["holes"][0]["why"].startswith("500")


def test_two_writers_aiming_at_one_path_do_not_rename_the_same_temporary(tmp_path):
    """A second copy of the downloader, left running in another window, walks the
    same wallet list. Both reach a wallet nobody has written yet, and with one
    shared temporary name the loser's rename fails on a file the winner already
    moved. The temporary is this writer's own, so neither sees the other's."""
    import threading

    target = tmp_path / "w.jsonl.gz"
    errors = []

    def writer(value):
        try:
            fetch.write_lines(target, [{"x": value} for _ in range(400)])
        except Exception as error:                      # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    assert not list(tmp_path.glob("*.part")), "no temporary is left behind"
    rows = list(fetch.read_lines(target))
    assert len(rows) == 400, "the file that survives is one writer's, whole"
    assert len({r["x"] for r in rows}) == 1


def inspect_source(module):
    from inspect import getsource
    return getsource(module)
