"""The weekly calibration: the plan agrees with its document, a market is
counted the way the document says, and nothing but counts is kept."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from analysis.directory import calib, calib_plan as P, entries

DOC = (Path(__file__).resolve().parents[1] / P.DOC).read_text(encoding="utf-8")
UTC = dt.timezone.utc


def _flat(text):
    return re.sub(r"\s+", " ", text)


def test_the_document_agrees_with_the_constants():
    d = _flat(DOC)
    assert "at least **$10,000**" in d and P.VOLUME_FLOOR == 10_000
    assert "7 days and 1 day before" in d and P.HORIZONS_DAYS == (7, 1)
    assert "Ten equal bins" in d and P.BINS == 10
    assert "more than 12 hours older" in d and P.STALE_HOURS == 12
    assert "below 0.01 or above 0.99" in d
    assert (P.DECIDED_BELOW, P.DECIDED_ABOVE) == (0.01, 0.99)
    assert "at least 30 markets" in d and P.FEWEST_IN_BIN == 30
    assert "fewer than **30** markets" in d and P.FEWEST_IN_WEEK == 30
    assert "**eight weeks**" in d and P.FIRST_WINDOW_WEEKS == 8
    assert "Tuesdays at 14:00 UTC" in d and "Tuesdays at 14:00 UTC" in P.CADENCE
    assert "Wilson 95%" in d and P.WILSON_Z == 1.96
    assert "(`negRisk` false)" in d


def test_the_time_the_venue_writes_is_read():
    t = calib.parse_time("2026-12-19 20:07:38.291008+00")
    assert t == dt.datetime(2026, 12, 19, 20, 7, 38, 291008, tzinfo=UTC)
    assert calib.parse_time("2026-12-12T18:12:31Z").hour == 18


def _market(i, *, closed, yes=True, volume=20000, neg=False, uma="resolved",
            outcomes=("Yes", "No"), prices=None):
    prices = prices or (["1", "0"] if yes else ["0", "1"])
    return {"id": str(i), "closedTime": closed.strftime("%Y-%m-%d %H:%M:%S+00"),
            "umaResolutionStatus": uma, "negRisk": neg, "volumeNum": volume,
            "outcomes": json.dumps(list(outcomes)),
            "outcomePrices": json.dumps(prices),
            "clobTokenIds": json.dumps(["tok{}".format(i), "no{}".format(i)])}


def test_a_market_is_classified_by_the_first_condition_it_fails():
    t = dt.datetime(2026, 12, 15, tzinfo=UTC)
    assert calib.classify(_market(1, closed=t)) is None
    assert calib.classify(_market(1, closed=t, uma="proposed")) == "not_resolved"
    assert calib.classify(_market(1, closed=t, outcomes=("Up", "Down"))) \
        == "not_yes_no"
    assert calib.classify(_market(1, closed=t, prices=["0.5", "0.5"])) \
        == "not_decisive"
    assert calib.classify(_market(1, closed=t, neg=True)) == "negrisk"


class Venue:
    """A stand-in for the two APIs."""

    def __init__(self, markets, prices):
        self.markets, self.prices, self.calls = markets, prices, []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if url.endswith("/markets/keyset"):
            assert "offset" not in params       # the venue refuses it
            rows = sorted(self.markets, key=lambda m: m["closedTime"],
                          reverse=True)
            off, lim = int(params.get("after_cursor") or 0), int(params["limit"])
            got = {"markets": rows[off:off + lim]}
            if len(got["markets"]) == lim:      # the venue omits it on the last page
                got["next_cursor"] = str(off + lim)
            return got
        token, as_of = params["token_id"], int(params["as_of"])
        point = self.prices(token, as_of)
        return {"data": [] if point is None else [
            {"timestamp": point[0], "price": point[1],
             "resolution_seconds": 0}]}


def _week(n=40, price=0.30, yes_every=3):
    opened = dt.datetime(2026, 12, 22, 14, tzinfo=UTC)
    markets = [_market(i, closed=opened - dt.timedelta(days=2, minutes=i),
                       yes=(i % yes_every == 0)) for i in range(n)]
    return opened, markets, (lambda token, as_of: (as_of - 60, price))


def test_a_week_is_counted_the_way_the_document_says():
    opened, markets, prices = _week()
    markets += [
        _market(900, closed=opened - dt.timedelta(days=1), neg=True),
        _market(901, closed=opened - dt.timedelta(days=1), uma="proposed"),
        _market(902, closed=opened - dt.timedelta(days=70)),   # before window
        _market(903, closed=opened + dt.timedelta(days=1))]    # after it
    venue = Venue(markets, prices)
    entry = calib.run(venue, opened, {})
    assert entry["listed"] == 42                    # the two outside are not
    assert entry["rejected"]["negrisk"] == 1
    assert entry["rejected"]["not_resolved"] == 1
    assert entry["counted"] == 40
    one = entry["horizons"]["1"]
    assert one["counted"] == 40 and one["decided"] == 0
    assert one["bins"][3]["n"] == 40                 # price 0.30 -> [0.3, 0.4)
    assert one["bins"][3]["yes"] == 14               # i % 3 == 0 for 0..39
    assert entry["status"] == entries.PUBLISHED
    assert entry["window_from"].startswith("2026-10-27")   # eight weeks back
    # the volume floor is asked of the venue, not guessed
    first = [c for c in venue.calls if c[0].endswith("/markets/keyset")][0][1]
    assert first["volume_num_min"] == 10_000


def test_prices_that_are_missing_stale_or_decided_are_counted_not_binned():
    t = dt.datetime(2026, 12, 20, tzinfo=UTC)
    opened = dt.datetime(2026, 12, 22, tzinfo=UTC)
    markets = [_market(1, closed=t), _market(2, closed=t),
               _market(3, closed=t), _market(4, closed=t)]

    def prices(token, as_of):
        return {"tok1": None,                      # the market was not there
                "tok2": (as_of - 13 * 3600, 0.4),  # older than 12 hours
                "tok3": (as_of - 10, 0.995),       # already decided
                "tok4": (as_of - 10, 0.5)}[token]

    entry = calib.run(Venue(markets, prices), opened, {})
    h = entry["horizons"]["1"]
    assert (h["no_price"], h["stale"], h["decided"], h["counted"]) == (1, 1, 1, 1)
    assert h["bins"][5]["n"] == 1
    assert entry["status"] == entries.TOO_FEW        # one market is not 30


def test_the_next_window_starts_where_the_last_ended():
    opened, markets, prices = _week()
    first = calib.run(Venue(markets, prices), opened, {})
    state = calib.record({}, first)
    later = opened + dt.timedelta(days=7)
    more = [_market(500 + i, closed=opened + dt.timedelta(days=2, minutes=i))
            for i in range(35)]
    second = calib.run(Venue(markets + more, prices), later, state)
    assert second["window_from"] == opened.isoformat(timespec="seconds")
    assert second["listed"] == 35 and second["counted"] == 35
    total = calib.cumulative(state["weeks"] + [second])
    assert total["1"]["counted"] == 40 + 35


def test_bins_are_called_by_the_rule_and_only_with_enough_markets():
    assert calib.reading(0, 0, 0)["reading"] == "empty"
    assert calib.reading(20, 6.0, 12)["reading"] == "too_few"      # 30 needed
    assert calib.reading(200, 60.0, 130)["reading"] == "above"     # 65% vs 30%
    assert calib.reading(200, 60.0, 20)["reading"] == "below"      # 10% vs 30%
    assert calib.reading(200, 60.0, 60)["reading"] == "no_difference"


def test_the_brier_score_is_the_average_squared_miss():
    h = calib._blank_horizon()
    calib.add(h, 0.8, None, True)
    calib.add(h, 0.8, None, False)
    t = calib.table(h)
    assert t["markets"] == 2
    assert t["brier"] == round((0.04 + 0.64) / 2, 4) and t["brier_ignorance"] == 0.25


def test_the_state_keeps_counts_and_refuses_an_address(tmp_path):
    opened, markets, prices = _week()
    entry = calib.run(Venue(markets, prices), opened, {})
    calib.save(calib.record({}, entry), tmp_path / "s.json")
    got = json.loads((tmp_path / "s.json").read_text())
    assert got["window_end"] == opened.isoformat(timespec="seconds")
    assert "tok" not in json.dumps(got)              # no market id is kept
    entry["listed"] = "0x" + "a" * 64
    with pytest.raises(entries.Refused):
        calib.save({"window_end": None, "weeks": [entry]}, tmp_path / "t.json")


def test_the_workflow_agrees_with_the_document_and_posts_nothing():
    flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "calibration.yml").read_text(encoding="utf-8")
    assert 'cron: "0 14 * * 2"' in flow              # Tuesdays at 14:00 UTC
    for word in ("TELEGRAM", "MASTODON", "BLUESKY", "DEVTO", "DIRECTORY_POST"):
        assert word not in flow
    assert "calib_run" in flow


def test_a_long_list_is_read_with_the_cursor_to_the_end_of_the_window():
    opened = dt.datetime(2026, 12, 22, 14, tzinfo=UTC)
    markets = [_market(i, closed=opened - dt.timedelta(days=1, minutes=i))
               for i in range(35)]
    markets.append(_market(99, closed=opened - dt.timedelta(days=70)))
    venue = Venue(markets, lambda token, as_of: None)
    got = calib.list_closed(venue, opened - dt.timedelta(days=56), opened,
                            sizes=(10,))
    assert len(got) == 35                            # four pages, then it stops
    pages = [c for c in venue.calls if c[0].endswith("/markets/keyset")]
    assert len(pages) == 4 and "after_cursor" not in pages[0][1]
    assert pages[1][1]["after_cursor"] == "10"


def _fussy(venue, refuse):
    real = venue.__call__

    def call(url, params):
        if url.endswith("/markets/keyset") and refuse(int(params["limit"])):
            venue.calls.append((url, dict(params)))
            raise RuntimeError("x\n  500 internal server error")
        return real(url, params)
    return call


def test_a_page_the_venue_refuses_is_asked_again_at_the_next_size():
    opened = dt.datetime(2026, 12, 22, 14, tzinfo=UTC)
    markets = [_market(i, closed=opened - dt.timedelta(days=1, minutes=i))
               for i in range(60)]
    venue = Venue(markets, lambda token, as_of: None)
    notes, pauses = [], []
    got = calib.list_closed(
        _fussy(venue, lambda n: n in (50, 30, 20)),
        opened - dt.timedelta(days=56), opened,
        pause=pauses.append, note=notes.append)
    assert len(got) == 60                       # nothing lost, nothing doubled
    sizes = [int(c[1]["limit"]) for c in venue.calls]
    assert sizes[:3] == [50, 30, 25]            # the list order, not halving
    assert notes and "refused" in notes[0] and not pauses


def test_when_every_size_fails_it_waits_and_goes_round_again_then_stops():
    import pytest
    opened = dt.datetime(2026, 12, 22, 14, tzinfo=UTC)
    venue = Venue([], lambda token, as_of: None)
    pauses = []
    with pytest.raises(RuntimeError):
        calib.list_closed(_fussy(venue, lambda n: True),
                          opened - dt.timedelta(days=56), opened,
                          pause=pauses.append)
    rounds = len(venue.calls) // len(calib.PAGE_SIZES)
    assert rounds == calib.GIVE_UP_AFTER
    assert pauses and set(pauses) == {30}
