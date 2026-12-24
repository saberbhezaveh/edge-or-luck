"""Calibration by topic: the plan agrees with its document, a market is given to
one group by the fixed order, and nothing but counts is kept."""
import datetime as dt
import json
import re
from pathlib import Path

from analysis.directory import calib, calibtopics as T, calibtopics_plan as P
from analysis.directory import calib_plan as W

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / P.DOC).read_text(encoding="utf-8")
UTC = dt.timezone.utc


def _flat(text):
    return re.sub(r"\s+", " ", text)


def test_the_document_agrees_with_the_constants():
    d = _flat(DOC)
    for number, (name, words) in enumerate(P.GROUPS, 1):
        assert "{}. **{}**".format(number, name) in d, name
        for word in words:
            assert "`{}`".format(word) in d, word
    assert "**Other topics**" in d and "**Unlabelled**" in d
    assert "fewer than **100** counted markets" in d and P.FEWEST_IN_GROUP == 100
    assert "at least **100** markets" in d and P.FEWEST_IN_BIN == 100
    assert "25 October 2026 18:15:52 UTC" in d and P.FIRST_FROM.startswith("2026-10-25T18:15:52")
    assert "20 December 2026 18:15:52 UTC" in d and P.FIRST_TO.startswith("2026-12-20T18:15:52")
    assert "4,044" in d and P.WEEKLY_FIRST_COUNTED == 4044
    assert P.NONE_STOOD_OUT in d
    assert "at least three groups" in d and P.FEWEST_GROUPS == 3


def test_a_market_goes_to_the_first_group_in_the_order():
    assert T.group_of({"crypto", "recurring"}) == "Crypto"
    assert T.group_of({"politics", "sports"}) == "Sports"   # sports comes first
    assert T.group_of({"geopolitics", "finance"}) == "World affairs"
    assert T.group_of({"hide from new", "5m"}) == P.OTHER   # format words only
    assert T.group_of(set()) == P.UNLABELLED
    assert T.group_of({"midterms"}) == "Politics and elections"


def test_the_words_of_an_event_are_its_tags_in_lower_case():
    ev = {"title": "never printed", "tags": [{"label": "Politics"},
                                              {"label": " US Election "}, {}]}
    assert T.words_of(ev) == frozenset({"politics", "us election"})
    assert T.words_of(None) == frozenset()


def _market(i, closed, group_id, yes=True):
    return {"id": str(i), "closedTime": closed.strftime("%Y-%m-%d %H:%M:%S+00"),
            "endDate": closed.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "umaResolutionStatus": "resolved", "negRisk": False,
            "volumeNum": 20000, "outcomes": '["Yes","No"]',
            "outcomePrices": '["1","0"]' if yes else '["0","1"]',
            "clobTokenIds": json.dumps(["t{}".format(i), "n{}".format(i)]),
            "events": [{"id": group_id}] if group_id is not None else [],
            "question": "NEVER KEPT"}


class Venue:
    def __init__(self, markets):
        self.markets = markets

    def __call__(self, url, params):
        if url.endswith("/markets/keyset"):
            return {"markets": []}                    # nothing closed early
        if url.endswith("/markets"):
            off = int(params["offset"])
            rows = sorted((m for m in self.markets
                           if params["end_date_min"] <= m["endDate"]
                           <= params["end_date_max"]), key=lambda m: int(m["id"]))
            return rows[off:off + int(params["limit"])]
        as_of = int(params["as_of"])
        return {"data": [{"timestamp": as_of - 60, "price": 0.3}]}


def test_an_edition_is_counted_by_group_and_keeps_counts_only():
    until = dt.datetime(2026, 12, 20, tzinfo=UTC)
    since = until - dt.timedelta(days=3)
    closed = until - dt.timedelta(days=1)
    markets = ([_market(i, closed - dt.timedelta(minutes=i), 1) for i in range(10)]
               + [_market(100 + i, closed - dt.timedelta(minutes=i), 2)
                  for i in range(5)]
               + [_market(200, closed, 3), _market(300, closed, None)])
    tags = {1: [{"label": "Crypto"}], 2: [{"label": "Politics"}],
            3: [{"label": "5m"}]}
    entry = T.run(Venue(markets), since, until,
                  read_event=lambda i: {"title": "NEVER", "tags": tags[i]},
                  pause=lambda s: None)
    assert entry["counted"] == 17
    one = lambda g: entry["groups"][g]["1"]["counted"]
    assert one("Crypto") == 10 and one("Politics and elections") == 5
    assert one(P.OTHER) == 1 and one(P.UNLABELLED) == 1
    assert entry["total"]["1"]["counted"] == 17
    assert entry["events_read"] == 3
    flat = json.dumps(entry)
    assert "NEVER" not in flat and "t1" not in flat


def test_small_groups_are_folded_and_the_report_counts_its_comparisons():
    until = dt.datetime(2026, 12, 20, tzinfo=UTC)
    entry = {"groups": {n: T._blank() for n in T._names()}, "total": T._blank()}

    def fill(group, n):
        for h in ("7", "1"):
            for _ in range(n):
                calib.add(entry["groups"][group][h], 0.3, None, False)
                calib.add(entry["total"][h], 0.3, None, False)
    fill("Crypto", 150)
    fill("Sports", 120)
    fill("Culture", 30)               # fewer than 100: folded
    fill(P.OTHER, 90)                 # together with the folded ones: 120
    fill(P.UNLABELLED, 7)
    out = T.report(entry)
    names = [g["group"] for g in out["groups"]]
    assert names == ["Crypto", "Sports", P.OTHER]
    assert "Culture" in out["folded_into_other"]
    assert out["unlabelled"] == 7
    assert out["enough_to_post"] is True
    assert out["counted_at_one_day_by_groups"] == out["counted_at_one_day_total"]
    # all in one bin at a price of 0.3, none yes: below its price with 150 markets
    assert out["stood_out"] is True
    assert out["cells_compared"] >= 6


def test_a_bin_is_called_only_with_a_hundred_markets():
    r = T.reading(99, 99 * 0.3, 0)
    assert r["reading"] == "too_few"
    assert T.reading(100, 30.0, 0)["reading"] == "below"
    assert T.reading(0, 0.0, 0)["reading"] == "empty"


def test_the_workflow_counts_a_later_edition_by_itself_and_keeps_counts_only():
    flow = (ROOT / ".github" / "workflows" / "calibration-topics.yml").read_text(
        encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" in flow
    assert "calibtopics_run --auto" in flow
    assert "test_calibtopics" in flow
    assert "git add data/directory/calibration/topics.json" in flow
    assert "publish" not in flow.lower().replace("publishes", "")


def test_a_later_edition_is_due_ninety_days_after_the_last_ended():
    import datetime as dt
    from analysis.directory import calibtopics_run as R
    last = [{"window_to": "2026-12-20T18:15:52+00:00"}]
    at = lambda *d: dt.datetime(*d, tzinfo=dt.timezone.utc)
    assert R.AFTER_DAYS == 90
    assert not R.due([], at(2030, 1, 1))              # the first is by hand
    assert not R.due(last, at(2027, 3, 19))
    assert R.due(last, at(2027, 3, 20, 18, 15, 52))
    assert R.due(last, at(2027, 4, 2))
