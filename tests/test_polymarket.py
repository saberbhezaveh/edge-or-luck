"""The Polymarket source, with the network replaced by a fake venue."""
import datetime as dt
import json

import pytest

from analysis.directory import entries, polymarket, polymarket_plan as plan, run

OPENED = dt.datetime(2026, 12, 16, 0, 0, 0)
T0 = polymarket.epoch(OPENED)
PROFILE = {"name": "Alice Example", "pseudonym": "Brave-Fox", "bio": "my bio",
           "profile_image": "http://x/y.png", "icon": "http://x/i.png"}


def wallet(n):
    return "0x{:040x}".format(n + 1)


def feed_row(n, at):
    return dict(PROFILE, proxy_wallet=wallet(n).upper().replace("0X", "0x"),
                timestamp=at, condition_id="c0", token_id="t0", side="BUY",
                size=1, price=0.5, outcome="Yes", outcome_index=0)


def history(n_trades, start):
    rows = []
    for i in range(n_trades):
        c = "c{}".format(i % 12)
        side = "BUY" if (i // 12) % 2 == 0 else "SELL"
        rows.append(dict(PROFILE, proxy_wallet="x", condition_id=c,
                         token_id="t" + c, side=side, size=10,
                         price=0.4 + 0.01 * (i % 5), timestamp=start + i * 3600))
    return rows


class Venue:
    """A venue that answers like the real one, and counts what it was asked."""

    def __init__(self, counts):
        self.counts = counts            # wallet number -> number of trades
        self.asked = []

    def __call__(self, url, params):
        self.asked.append((url, dict(params)))
        if url.endswith("/v2/trades") and "user" not in params:
            rows = [feed_row(n, T0 + 30 + n) for n in self.counts]
            rows += [feed_row(99, T0 - 900)]            # before the window
            rows += [feed_row(98, T0 + 5000)]           # after it
            return {"data": sorted(rows, key=lambda r: -r["timestamp"]),
                    "pagination": {}}
        if url.endswith("/v2/trades"):
            n = int(params["user"], 16) - 1
            return {"data": history(self.counts[n], params["start"]),
                    "pagination": {}}
        if url.endswith("/v2/activity"):
            return {"data": [], "pagination": {}}
        if "/markets" in url:
            if params["closed"] == "true":
                return []
            return [{"conditionId": c, "closed": False,
                     "clobTokenIds": json.dumps(["t" + c, "u" + c]),
                     "outcomePrices": json.dumps(["0.5", "0.5"])}
                    for c in params["condition_ids"]]
        raise AssertionError(url)


def test_scrub_keeps_no_profile():
    kept = polymarket.scrub(feed_row(1, 5))
    for field in PROFILE:
        assert field not in kept
    assert set(kept) <= set(polymarket.KEEP)


def test_the_window_gives_distinct_lowercase_wallets_in_order():
    venue = Venue({3: 1, 1: 1, 2: 1})
    got = polymarket.wallets_in_window(venue, OPENED, 10)
    assert got == [wallet(1), wallet(2), wallet(3)]
    assert wallet(99) not in got and wallet(98) not in got


def test_history_never_starts_before_the_floor():
    assert polymarket.history_since(dt.datetime(2026, 10, 20)) == \
        dt.datetime(2026, 10, 1)
    assert polymarket.history_since(dt.datetime(2028, 1, 1)) == \
        dt.datetime(2028, 1, 1) - dt.timedelta(days=plan.HISTORY_DAYS)


def test_thin_and_large_wallets_are_set_aside_by_size_alone(monkeypatch):
    monkeypatch.setattr(plan, "MOST_FILLS", 200)
    venue = Venue({0: 10, 1: 60, 2: 500})
    thin = polymarket.read_wallet(venue, wallet(0), 1, 2)
    big = polymarket.read_wallet(venue, wallet(2), 1, 2)
    ok = polymarket.read_wallet(venue, wallet(1), 1, 2)
    assert thin["count"] == 10 and not thin["too_big"] and not thin["trades"]
    assert big["too_big"] and not big["trades"]
    assert len(ok["trades"]) == 60


def run_it(counts, live=False, passed=None):
    venue = Venue(counts)
    entry = run.run_polymarket(OPENED, get=venue, live=live, passed=passed,
                               now=lambda: OPENED + dt.timedelta(minutes=30),
                               sleep=lambda s: None)
    return entry, venue


def test_a_run_is_held_until_the_owner_says_live():
    entry, _ = run_it({n: 60 for n in range(12)})
    assert entry["status"] == entries.HELD
    assert entry["source"] == "polymarket" and entry["coin"] == "all"
    live, _ = run_it({n: 60 for n in range(12)}, live=True)
    assert live["status"] in (entries.PUBLISHED, entries.PIPELINE_FAILED)


def test_the_entry_holds_counts_and_nothing_finer():
    counts = {n: 60 for n in range(12)}
    counts.update({20: 5, 21: 5})
    entry, _ = run_it(counts)
    entry["said"] = entry["said"]
    text = json.dumps(entry)
    for n in list(counts) + [98, 99]:
        assert wallet(n) not in text.lower()
    for value in PROFILE.values():
        assert value not in text
    assert entry["taken"] == len(counts) and entry["dropped_thin"] == 2
    entries.check(entry)                      # saveable: allow-list + counts


def test_too_large_is_counted_apart_from_too_small(monkeypatch):
    monkeypatch.setattr(plan, "MOST_FILLS", 100)
    entry, _ = run_it({0: 5, 1: 500, 2: 60})
    assert entry["dropped_thin"] == 1 and entry["dropped_large"] == 1
    assert entry["usable"] == 1


def test_no_wallet_means_not_run():
    venue = Venue({})
    entry = run.run_polymarket(OPENED, get=lambda u, p: {"data": []},
                               now=lambda: OPENED + dt.timedelta(minutes=30),
                               sleep=lambda s: None)
    assert entry["status"] == entries.NOT_RUN
    assert venue.asked == []


def test_it_waits_for_the_window_to_close():
    clock = [OPENED + dt.timedelta(minutes=2)]
    slept = []

    def sleeping(seconds):
        slept.append(seconds)
        clock[0] += dt.timedelta(seconds=300)
    run.run_polymarket(OPENED, get=Venue({}), now=lambda: clock[0], sleep=sleeping)
    assert slept and clock[0] > OPENED + dt.timedelta(minutes=10)


def test_a_held_run_is_not_said_anywhere(tmp_path):
    from analysis.directory import article, publish
    entry, _ = run_it({n: 60 for n in range(12)})
    assert article.sayable([entry]) == []
    lines = []
    publish.catch_up([entry], live=False, out=lines.append)
    assert lines == ["nothing recorded yet, nothing to say"]


def test_the_wednesday_workflow_is_the_documents():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "directory-polymarket.yml").read_text(encoding="utf-8")
    assert 'cron: "31 14-18 * * 3"' in text
    assert "--source polymarket --no-post" in text
    assert "group: directory" in text
    assert "POLYMARKET_POST" in text
    # its own watch list since the 21 December amendment (sealed, private)
    assert "DIRECTORY_KEY" in text and "PRIVATE_REPO_TOKEN" in text


def test_the_second_venue_is_told_in_its_own_words():
    import tempfile
    from pathlib import Path
    from analysis.directory import article, charts, voices
    entry, _ = run_it({n: 60 for n in range(12)}, live=True)
    entry.update(verdicts={"not_proven": 10, "proven": 2},
                 stages={"below_bar": 8, "cleared": 2, "too_little_data": 2})
    texts = voices.all_texts(entry, [entry], [])
    blob = json.dumps(texts)
    assert "Polymarket" in blob and "Hyperliquid" not in blob
    assert "crypto" not in blob.lower()
    assert "preregistration-directory-polymarket.md" in blob
    page = article.page(entry, [entry], {}, [])
    assert "Hyperliquid" not in page and "Polymarket" in page
    assert "no address is ever readable" not in page
    # A series never mixes two venues.
    other = dict(entry, source="hyperliquid", id="hyperliquid-x",
                 opened_at="2026-12-13T00:00:00")
    assert len(charts.trend_points([entry, other], entry)) == 1
    assert charts.running_total(entry, [entry, other])[0] == 1


def test_a_held_run_is_off_the_directory_page(monkeypatch):
    from analysis.directory import render, traders
    # The page names another venue's list once somebody is on it, and the real
    # list now has people; this test is about the held run, so start from none.
    monkeypatch.setattr(traders, "load", lambda *a, **k: [])
    entry, _ = run_it({n: 60 for n in range(12)})
    assert entry["status"] == entries.HELD
    page = render.page([entry])
    assert "polymarket-" not in page and "Polymarket" not in page
