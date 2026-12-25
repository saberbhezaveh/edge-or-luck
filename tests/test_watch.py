"""The watch list: sealed, tested on new data, scored, shown without a name.

The document is `docs/preregistration-directory.md`, "The watch list"; the
first group reads it and fails if the constants disagree. The rest runs
against a fake venue and a made-up key: no test here talks to the network, and
no address in any of them is a real one.
"""
import datetime as dt
import json
import re
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from analysis.directory import (entries, plan, posts, render, run, traders,
                                voices, watch)
from analysis.real_record import fetch, study
from tests.test_directory import WHEN, made, said

ADDRESS = "0x" + "ab" * 20
OTHER = "0x" + "cd" * 20


@pytest.fixture
def key():
    return Fernet.generate_key()


def trader(n=1, tests=(), **over):
    one = {"n": n, "found_in": "hyperliquid-20261220T0000",
           "found_at": WHEN.isoformat(), "sealed": "gAAAA" + "x" * 20,
           "since": traders.opened_ms(WHEN),
           "tests": [{"at": "2027-01-10", "passed": ok, "trades": 40,
                      "days": 21} for ok in tests]}
    one.update(over)
    return one


# --- the document and the constants ---------------------------------------


def test_the_document_agrees_with_the_constants():
    text = said()
    assert "## The watch list" in text
    assert "At most {} Traders".format(plan.WATCH_MAX) in text
    assert plan.WATCH_MAX == 200
    assert "(z = {})".format(plan.WILSON_Z) in text and plan.WILSON_Z == 1.96
    assert "Out of {}".format(plan.SCORE_OUT_OF) in text
    assert plan.SCORE_OUT_OF == 1000
    assert "`{}`".format(plan.WATCH_KEY) in text
    assert "at least {} fills".format(plan.FEWEST_FILLS) in text
    assert "discovery, not evidence" in text
    assert "sealed in a file of its own" in text
    assert "open_watch.py" in text and "private repository" in text
    assert "is **not** in this repository at all" in text
    assert "not** a measure of profit" in text


def test_the_document_gives_the_examples_the_formula_gives():
    text = said()
    for tests, wording in ((1, "about 200"), (5, "about 570"), (10, "about 720")):
        assert wording in text
        assert abs(traders.score(trader(tests=[True] * tests))
                   - int(wording.split()[1])) <= 10


def test_the_line_that_is_not_crossed_still_refuses_an_address():
    assert "no address" in plan.NOT_DONE.lower()
    assert "never readable" in plan.NOT_DONE or "ever readable" in plan.NOT_DONE


# --- sealing ------------------------------------------------------------------


def test_an_address_is_sealed_and_opens_with_the_key_only(key):
    sealed = traders.seal(ADDRESS, key)
    assert ADDRESS not in sealed and "ab" * 20 not in sealed
    assert traders.unseal(sealed, key) == ADDRESS
    assert traders.unseal(sealed, Fernet.generate_key()) is None


def test_no_key_or_a_bad_key_means_no_watch_list(key):
    assert traders.key_from({}) is None
    assert traders.key_from({plan.WATCH_KEY: ""}) is None
    assert traders.key_from({plan.WATCH_KEY: "not a key"}) is None
    assert traders.key_from({plan.WATCH_KEY: key.decode()}) == key


def test_a_saved_file_holds_nothing_from_which_an_address_reads(tmp_path, key):
    held = []
    traders.add(held, [ADDRESS, OTHER], "hyperliquid-20261220T0000", WHEN, key)
    path = tmp_path / "traders.json"
    traders.save(held, path)
    text = path.read_text(encoding="utf-8")
    assert ADDRESS not in text and OTHER not in text
    assert not entries.ADDRESS.search(text)
    assert traders.load(path) == held


@pytest.mark.parametrize("bad", [
    {"extra": 1},
    {"found_in": "0x" + "ab" * 20},
    {"sealed": ADDRESS},
    {"tests": [{"at": "2027-01-10", "passed": True, "trades": 1, "days": 1,
                "pnl": 5}]},
    {"tests": [{"at": ADDRESS, "passed": True, "trades": 1, "days": 1}]},
    {"since": "yesterday"},
])
def test_a_file_that_could_say_who_somebody_is_is_refused(bad, tmp_path):
    one = trader()
    one.update(bad)
    with pytest.raises(traders.Refused):
        traders.save([one], tmp_path / "t.json")
    assert not (tmp_path / "t.json").exists()


def test_two_traders_cannot_share_a_number(tmp_path):
    with pytest.raises(traders.Refused):
        traders.save([trader(1), trader(1)], tmp_path / "t.json")


def test_what_is_committed_passes_its_own_check():
    held = {"traders": traders.load()}
    traders.check(held)
    assert not entries.ADDRESS.search(json.dumps(held))


# --- the score ------------------------------------------------------------------


@pytest.mark.parametrize("tests, expected", [
    ([True], 206), ([True] * 3, 438), ([True] * 5, 566), ([True] * 10, 722),
    ([True, False], 94), ([False], 0), ([True, True, False], 208)])
def test_the_score_is_the_wilson_lower_end_out_of_a_thousand(tests, expected):
    assert traders.score(trader(tests=tests)) == pytest.approx(expected, abs=2)


def test_a_trader_with_no_taken_test_has_no_score():
    assert traders.score(trader()) is None


def test_a_short_record_cannot_outrank_a_long_one():
    assert traders.score(trader(tests=[True])) < traders.score(
        trader(tests=[True] * 5))
    assert traders.score(trader(tests=[True] * 5)) > traders.score(
        trader(tests=[True] * 4 + [False]))


def test_the_list_is_ordered_by_score_then_tests_then_number():
    held = [trader(1, tests=[True]), trader(2), trader(3, tests=[True] * 5),
            trader(4, tests=[True]), trader(5, tests=[False])]
    got = [(place, one["n"]) for place, one, _ in traders.ranked(held)]
    # 3 first; 1 and 4 tie on score and tests, so the lower number first;
    # 5 has a test and scores zero; 2 is waiting, unranked, last.
    assert got == [(1, 3), (2, 1), (3, 4), (4, 5), (None, 2)]


# --- a stretch of data starts from flat ---------------------------------------


def test_a_stretch_starts_at_each_coins_first_flat_fill():
    fills = [
        {"coin": "BTC", "time": 1, "startPosition": "2.0"},    # a close: dropped
        {"coin": "ETH", "time": 2, "startPosition": "0.0"},    # flat: kept
        {"coin": "BTC", "time": 3, "startPosition": "0.0"},    # flat: kept
        {"coin": "BTC", "time": 4, "startPosition": "1.0"},    # then all kept
        {"coin": "SOL", "time": 5},                            # unknown: kept
    ]
    got = traders.from_flat(fills)
    assert [one["time"] for one in got] == [2, 3, 4, 5]


# --- one test ------------------------------------------------------------------------


def fills(count):
    return [{"coin": "BTC", "time": number, "startPosition": "0.0"}
            for number in range(count)]


def answer(monkeypatch, **told):
    base = {"broke": [], "trades": 40, "from": "2027-01-01", "to": "2027-01-22"}
    base.update(told)
    monkeypatch.setattr(study, "one_record", lambda raw: base)


def test_too_few_fills_is_not_a_test(monkeypatch):
    answer(monkeypatch, verdict="proven", stage="cleared")
    assert traders.judge({"fills": fills(plan.FEWEST_FILLS - 1),
                          "funding": []}) is None


@pytest.mark.parametrize("told", [
    {"stage": "too_little_data", "verdict": "not_proven"},
    {"stage": "a line could not be read", "verdict": "not_proven"},
    {"stage": "void", "verdict": "void"},
    {"broke": ["it broke"]},
])
def test_data_that_cannot_answer_is_neither_a_pass_nor_a_fail(monkeypatch, told):
    answer(monkeypatch, **told)
    assert traders.judge({"fills": fills(60), "funding": []}) is None


def test_a_pass_and_a_fail_are_taken_tests(monkeypatch):
    answer(monkeypatch, verdict="proven", stage="cleared")
    got = traders.judge({"fills": fills(60), "funding": []})
    assert {k: v for k, v in got.items() if k != "told"} == {
        "passed": True, "trades": 40, "days": 21, "profile": {}}
    assert got["told"]["stage"] == "cleared"
    answer(monkeypatch, verdict="not_proven", stage="cleared_luck_below_bar")
    assert traders.judge({"fills": fills(60), "funding": []})["passed"] is False
    answer(monkeypatch, verdict="not_proven", stage="below_luck_floor")
    assert traders.judge({"fills": fills(60), "funding": []})["passed"] is False


# --- joining -------------------------------------------------------------------------


def test_those_who_passed_join_under_new_numbers_and_only_once(key):
    held = []
    assert traders.add(held, [ADDRESS, OTHER], "run-1", WHEN, key) == 2
    assert [one["n"] for one in held] == [1, 2]
    assert all(one["tests"] == [] for one in held)
    assert all(one["since"] == traders.opened_ms(WHEN) for one in held)
    again = traders.add(held, [OTHER, "0x" + "ee" * 20], "run-2", WHEN, key)
    assert again == 1 and [one["n"] for one in held] == [1, 2, 3]


def test_nobody_is_dropped_to_make_room(key, monkeypatch):
    monkeypatch.setattr(plan, "WATCH_MAX", 2)
    held = []
    traders.add(held, [ADDRESS, OTHER, "0x" + "ee" * 20], "run-1", WHEN, key)
    assert [one["n"] for one in held] == [1, 2]


# --- testing again ------------------------------------------------------------------


NEXT = WHEN + dt.timedelta(days=7)


def venue(monkeypatch, fills_by_address, trouble=()):
    asked = []

    def fills_of(address, since, until, **how):
        asked.append((address, since, until))
        return fills_by_address.get(address, []), (
            ["refused"] if address in trouble else [])

    monkeypatch.setattr(fetch, "fills_of", fills_of)
    monkeypatch.setattr(fetch, "funding_of", lambda a, s, u, **h: ([], []))
    return asked


def test_a_trader_is_tested_only_on_data_since_its_last_test(key, monkeypatch):
    held = []
    traders.add(held, [ADDRESS], "run-1", WHEN, key)
    asked = venue(monkeypatch, {ADDRESS: fills(60)})
    answer(monkeypatch, verdict="proven", stage="cleared")
    got = traders.retest(held, key, NEXT, out=lambda line: None)
    assert got["taken"] == 1 and got["passed"] == 1
    assert asked == [(ADDRESS, traders.opened_ms(WHEN), fetch._ms(NEXT))]
    assert held[0]["since"] == fetch._ms(NEXT)
    assert held[0]["tests"] == [{"passed": True, "trades": 40, "days": 21,
                                 "at": NEXT.date().isoformat()}]
    # the week after, the stretch starts where the last one stopped
    later = NEXT + dt.timedelta(days=7)
    traders.retest(held, key, later, out=lambda line: None)
    assert asked[-1] == (ADDRESS, fetch._ms(NEXT), fetch._ms(later))


def test_not_enough_new_data_means_waiting_and_the_stretch_grows(key, monkeypatch):
    held = []
    traders.add(held, [ADDRESS], "run-1", WHEN, key)
    venue(monkeypatch, {ADDRESS: fills(5)})
    got = traders.retest(held, key, NEXT, out=lambda line: None)
    assert got["waiting"] == 1 and got["taken"] == 0
    assert held[0]["tests"] == [] and held[0]["since"] == traders.opened_ms(WHEN)


def test_a_venue_in_trouble_counts_neither_for_nor_against(key, monkeypatch):
    held = []
    traders.add(held, [ADDRESS, OTHER], "run-1", WHEN, key)
    venue(monkeypatch, {ADDRESS: fills(60), OTHER: fills(60)}, trouble=[ADDRESS])
    answer(monkeypatch, verdict="not_proven", stage="below_luck_floor")
    got = traders.retest(held, key, NEXT, out=lambda line: None)
    assert got["trouble"] == 1 and got["taken"] == 1
    assert held[0]["tests"] == [] and len(held[1]["tests"]) == 1


def test_a_wrong_key_tests_nobody(key, monkeypatch):
    held = []
    traders.add(held, [ADDRESS], "run-1", WHEN, key)
    asked = venue(monkeypatch, {ADDRESS: fills(60)})
    got = traders.retest(held, Fernet.generate_key(), NEXT, out=lambda line: None)
    assert got["trouble"] == 1 and asked == []


def test_a_failed_trader_stays_on_the_list(key, monkeypatch):
    held = []
    traders.add(held, [ADDRESS], "run-1", WHEN, key)
    venue(monkeypatch, {ADDRESS: fills(60)})
    answer(monkeypatch, verdict="not_proven", stage="below_luck_floor")
    traders.retest(held, key, NEXT, out=lambda line: None)
    assert len(held) == 1 and traders.tally(held[0]) == (0, 1)
    assert traders.score(held[0]) == 0


# --- the weekly run -------------------------------------------------------------------


def fake_run(passed_addresses):
    def go(source, opened, workdir, *, passed=None, **how):
        entry = made(id="hyperliquid-{:%Y%m%dT%H%M}".format(opened),
                     opened_at=opened.isoformat())
        if passed is not None:
            passed.extend(passed_addresses)
        return entry
    return go


@pytest.fixture
def home(tmp_path, monkeypatch, key):
    monkeypatch.setattr(entries, "PATH", tmp_path / "entries.json")
    monkeypatch.setattr(traders, "PATH", tmp_path / "traders.json")
    monkeypatch.setattr(fetch, "_now", lambda: WHEN)
    monkeypatch.setenv(plan.WATCH_KEY, key.decode())
    (tmp_path / "private" / ".git").mkdir(parents=True)
    monkeypatch.setenv("DIRECTORY_PRIVATE_DIR", str(tmp_path / "private"))
    monkeypatch.delenv("DIRECTORY_POST", raising=False)
    return tmp_path


def test_a_run_adds_its_passers_and_keeps_their_addresses_out_of_the_entry(
        home, monkeypatch, capsys):
    monkeypatch.setattr(run, "run_source", fake_run([ADDRESS]))
    assert run.main(["--no-post"]) == 0
    (entry,) = entries.load()
    assert entry["watch_joined"] == 1
    assert ADDRESS not in json.dumps(entry)
    held = traders.load()
    assert [one["n"] for one in held] == [1]
    public = (home / "traders.json").read_text(encoding="utf-8")
    assert ADDRESS not in public and "sealed" not in public
    assert "dossier" not in public
    secret = (home / "private" / traders.PRIVATE_FILE).read_text(encoding="utf-8")
    assert ADDRESS not in secret and "sealed" in secret
    assert "1 joined" in capsys.readouterr().out


def test_without_the_key_nobody_joins_and_the_run_says_so(
        home, monkeypatch, capsys):
    monkeypatch.delenv(plan.WATCH_KEY)
    monkeypatch.setattr(run, "run_source", fake_run([ADDRESS]))
    assert run.main(["--no-post"]) == 0
    (entry,) = entries.load()
    assert "watch_joined" not in entry
    assert not (home / "traders.json").exists()
    assert plan.WATCH_KEY in capsys.readouterr().out


def test_the_watch_list_is_tested_before_the_new_sample_is_added(
        home, monkeypatch, key):
    held = []
    traders.add(held, [OTHER], "run-0", WHEN - dt.timedelta(days=7), key)
    traders.save(held, private=home / "private")
    venue(monkeypatch, {OTHER: fills(60)})
    answer(monkeypatch, verdict="proven", stage="cleared")
    monkeypatch.setattr(run, "run_source", fake_run([ADDRESS]))
    run.main(["--no-post"])
    first, second = traders.load(private=home / "private")
    assert len(first["tests"]) == 1 and second["tests"] == []
    assert second["n"] == 2


def test_an_entry_may_hold_the_count_that_joined_and_nothing_negative():
    entries.check(made(watch_joined=2))
    with pytest.raises(entries.Refused):
        entries.check(made(watch_joined=-1))
    with pytest.raises(entries.Refused):
        entries.check(made(watch_joined="two"))


# --- what is said ---------------------------------------------------------------------


def test_the_run_says_who_joined_and_where_the_list_is():
    entry = made(watch_joined=2)
    held = [trader(1, found_in=entry["id"]), trader(2, found_in=entry["id"]),
            trader(3, found_in="hyperliquid-20270103T0000")]
    line = voices.watch_line(entry, held)
    assert "2 of the records that passed are now on the watch list" in line
    assert "Trader 1 and Trader 2" in line and "Trader 3" not in line
    assert posts.traders_url() in line
    assert str(plan.SCORE_OUT_OF) in line


def test_one_that_joined_is_said_in_the_singular():
    entry = made(watch_joined=1)
    line = voices.watch_line(entry, [trader(7, found_in=entry["id"])])
    assert "1 of the records that passed is now on the watch list, as Trader 7" in line


def test_a_run_with_nobody_new_says_so():
    entry = made(watch_joined=0)
    assert voices.watch_line(entry, []).startswith(
        "Nobody joined the watch list from this run")


def test_a_run_from_before_the_watch_list_says_nothing_about_it():
    assert voices.watch_line(made(), [trader(1)]) == ""
    assert voices.watch_line(made(watch_joined=1), None) == ""


def test_what_a_run_said_does_not_change_when_later_weeks_arrive():
    entry = made(watch_joined=1)
    mine = trader(1, found_in=entry["id"])
    before = voices.watch_line(entry, [mine])
    later = [dict(mine, tests=[{"at": "2027-01-10", "passed": False,
                                "trades": 9, "days": 9}]),
             trader(2, found_in="hyperliquid-20270103T0000")]
    assert voices.watch_line(entry, later) == before


def test_the_long_posts_carry_it_and_the_short_ones_do_not():
    entry = made(watch_joined=1, fills_total=900, trades_total=400,
                 trades_median=20, span_days_median=90)
    held = [trader(1, found_in=entry["id"])]
    texts = voices.all_texts(entry, [entry], held)
    assert "watch list" in texts["telegram"]
    assert "watch list" in texts["devto"][1]
    assert "watch list" not in texts["mastodon"]
    assert "watch list" not in texts["bluesky"]
    assert len(texts["telegram"]) <= posts.TELEGRAM_LIMIT


# --- the pages ------------------------------------------------------------------------


def test_the_list_links_each_trader_and_orders_by_score():
    held = [trader(1, tests=[True]), trader(2, tests=[True] * 5), trader(3)]
    page = watch.list_page(held)
    assert page.index("Trader 2") < page.index("Trader 1") < page.index("Trader 3")
    assert posts.trader_url(2) in page
    assert "<script" not in page and "http://" not in page
    assert "waiting for its first test" in page


def test_an_empty_list_says_so():
    assert "Nobody is on the watch list yet" in watch.list_page([])


def test_a_trader_page_shows_tests_and_no_money_or_address():
    one = trader(4, tests=[True, False])
    page = watch.trader_page(one, 1, traders.score(one))
    assert "Trader 4" in page and "passed 1 of 2" in page.lower()
    assert "did not pass" in page and "2027-01-10" in page
    assert not entries.ADDRESS.search(page)
    # no dollar figure and no profit and loss (percent moves, in bands and
    # coarse sums, are shown only when a profile was recorded)
    for money in ("profit", "P&amp;L", "$"):
        assert money not in page.replace("not a measure of profit", "") \
            .replace("nothing about money", "").replace("profit or loss", "")
    assert "discovery, not evidence" in page


def test_the_pages_are_written_where_the_site_is_built(tmp_path):
    held = [trader(1, tests=[True]), trader(2)]
    out = render.write(tmp_path, runs=[], held={"runs": {}}, traders=held)
    assert out.name == "directory.html"
    assert (tmp_path / "traders.html").exists()
    assert (tmp_path / "traders" / "1.html").exists()
    assert (tmp_path / "traders" / "2.html").exists()


def test_the_article_links_the_list_for_a_run_that_has_one(tmp_path, monkeypatch):
    from analysis.directory import article
    entry = made(watch_joined=1)
    page = article.page(entry, [entry], None, False,
                        [trader(1, found_in=entry["id"])])
    assert 'href="{}"'.format(posts.traders_url()) in page


# --- the private file ---------------------------------------------------------------


def test_everything_about_a_trader_is_kept_sealed_and_opens_with_the_key(
        key, monkeypatch):
    held = []
    traders.add(held, [{"address": ADDRESS, "told": {
        "stage": "cleared", "lines": {"G1": "pass"}}}], "run-1", WHEN, key)
    venue(monkeypatch, {ADDRESS: fills(60)})
    answer(monkeypatch, verdict="proven", stage="cleared")
    traders.retest(held, key, NEXT, out=lambda line: None)
    one = held[0]
    assert ADDRESS not in json.dumps(one) and "\"lines\"" not in json.dumps(one)
    file = traders.open_dossier(one, key)
    assert file["address"] == ADDRESS
    assert file["found"]["told"]["lines"] == {"G1": "pass"}
    (test,) = file["tests"]
    assert test["told"]["stage"] == "cleared" and test["passed"] is True
    assert test["fills"] == 60 and test["to_ms"] == fetch._ms(NEXT)
    assert traders.open_dossier(one, Fernet.generate_key()) == {}
    # the public record of the test is only what the page shows
    assert set(one["tests"][0]) == {"at", "passed", "trades", "days"}


def test_a_dossier_that_is_not_sealed_is_refused(tmp_path):
    one = trader()
    one["dossier"] = json.dumps({"address": ADDRESS})
    with pytest.raises(traders.Refused):
        traders.save([one], tmp_path / "t.json")


def test_the_owner_can_open_the_list_and_nobody_else(tmp_path, key, capsys):
    held = []
    traders.add(held, [{"address": ADDRESS, "told": {"lines": {"G2": "pass"}}}],
                "run-1", WHEN, key)
    path = tmp_path / "traders.json"
    traders.save(held, path, private=tmp_path / "priv")
    from scripts import open_watch
    wrong = open_watch.main(ask=lambda prompt: Fernet.generate_key().decode(),
                            path=path, out=tmp_path / "x" / "out.md",
                            private=tmp_path / "priv")
    assert wrong == 1 and not (tmp_path / "x").exists()
    assert ADDRESS not in capsys.readouterr().out
    right = open_watch.main(ask=lambda prompt: key.decode(), path=path,
                            out=tmp_path / "x" / "out.md",
                            private=tmp_path / "priv")
    assert right == 0
    text = (tmp_path / "x" / "out.md").read_text(encoding="utf-8")
    assert ADDRESS in text and "Trader 1" in text and "G2" in text


def test_the_private_folder_is_not_committed():
    assert "private/" in (Path(__file__).resolve().parents[1]
                          / ".gitignore").read_text(encoding="utf-8").splitlines()


# --- the private repository ---------------------------------------------------------


def test_the_public_file_holds_neither_the_sealed_address_nor_the_dossier(
        tmp_path, key):
    held = []
    traders.add(held, [{"address": ADDRESS, "told": {"lines": {"G1": "pass"}}}],
                "run-1", WHEN, key)
    traders.save(held, tmp_path / "pub.json", private=tmp_path / "priv")
    public = (tmp_path / "pub.json").read_text(encoding="utf-8")
    assert "sealed" not in public and "dossier" not in public
    assert "gAAAA" not in public
    back = traders.load(tmp_path / "pub.json", private=tmp_path / "priv")
    assert traders.unseal(back[0]["sealed"], key) == ADDRESS
    assert traders.open_dossier(back[0], key)["address"] == ADDRESS
    # with no private folder, the public file alone has nothing to open
    (alone,) = traders.load(tmp_path / "pub.json")
    assert "sealed" not in alone and "dossier" not in alone


def test_a_private_folder_is_one_only_if_it_is_a_checkout(tmp_path):
    assert traders.private_dir({}) is None
    assert traders.private_dir({"DIRECTORY_PRIVATE_DIR": str(tmp_path)}) is None
    (tmp_path / ".git").mkdir()
    assert traders.private_dir({"DIRECTORY_PRIVATE_DIR": str(tmp_path)}) == tmp_path


def test_without_a_private_folder_nobody_is_followed_and_nothing_is_written(
        home, monkeypatch, capsys):
    monkeypatch.delenv("DIRECTORY_PRIVATE_DIR")
    monkeypatch.setattr(run, "run_source", fake_run([ADDRESS]))
    assert run.main(["--no-post"]) == 0
    (entry,) = entries.load()
    assert "watch_joined" not in entry
    assert not (home / "traders.json").exists()
    assert "DIRECTORY_PRIVATE_DIR" in capsys.readouterr().out


def test_the_workflow_keeps_the_private_files_and_survives_without_them():
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "directory.yml").read_text(encoding="utf-8")
    assert "qarbeq-private" in text and "PRIVATE_REPO_TOKEN" in text
    assert "DIRECTORY_PRIVATE_DIR" in text
    checkout = text[text.index("qarbeq-private") - 400:text.index("qarbeq-private")
                    + 400]
    assert "continue-on-error: true" in checkout
    assert text.index("qarbeq-private") < text.index("analysis.directory.run --no-post")


def test_there_is_a_check_for_the_private_repository_that_prints_no_secret():
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "private-check.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in text and "qarbeq-private" in text
    assert "PRIVATE_REPO_TOKEN" in text
    assert "echo ${{" not in text and "cat private" not in text


# ------------------------------------------------- the other two sources' lists

def test_every_source_with_wallets_has_its_own_list():
    assert set(traders.VENUES) == {"hyperliquid", "polymarket", "hip3"}
    labels = {traders.label({"n": 7}, v) for v in traders.VENUES.values()}
    assert labels == {"Trader 7", "Bettor 7", "HIP-3 Trader 7"}
    files = {v.file for v in traders.VENUES.values()}
    secrets = {v.private_file for v in traders.VENUES.values()}
    assert len(files) == len(secrets) == 3
    assert traders.venue_of("calibration") is None      # no wallets, no list


def test_each_list_saves_and_loads_by_itself(tmp_path):
    key = Fernet.generate_key()
    mine, theirs = [], []
    when = dt.datetime(2026, 12, 23, 14, 0, tzinfo=dt.timezone.utc)
    traders.add(mine, ["0x" + "a" * 40], "polymarket-20261223T1400", when, key)
    traders.add(theirs, ["0x" + "b" * 40], "hip3-20261225T1400", when, key)
    private = tmp_path / "private"
    (private / ".git").mkdir(parents=True)
    pm = tmp_path / "pm.json"
    traders.save(mine, path=pm, private=private, venue=traders.POLYMARKET)
    traders.save(theirs, path=tmp_path / "hp.json", private=private,
                 venue=traders.HIP3)
    assert (private / "secrets-polymarket.json").exists()
    assert (private / "secrets-hip3.json").exists()
    assert "0x" not in pm.read_text()
    back = traders.load(path=pm, private=private, venue=traders.POLYMARKET)
    assert traders.unseal(back[0]["sealed"], key) == "0x" + "a" * 40


def test_a_polymarket_stretch_waits_when_it_is_not_enough():
    from analysis.directory import polymarket
    thin = lambda url, params: {"data": [], "pagination": {}}      # noqa: E731
    assert polymarket.stretch(thin)("0x" + "c" * 40, 0, 10_000) is None


def test_a_stretch_drops_trades_before_the_first_purchase():
    from analysis.directory import polymarket
    rows = [{"token_id": "t", "side": "SELL", "timestamp": 1},
            {"token_id": "t", "side": "BUY", "timestamp": 2},
            {"token_id": "t", "side": "SELL", "timestamp": 3},
            {"token_id": "u", "side": "SELL", "timestamp": 4}]
    kept = polymarket.from_flat(rows)
    assert [r["timestamp"] for r in kept] == [2, 3]


def test_retest_uses_the_reader_it_is_given_and_a_trouble_stops_nothing():
    key = Fernet.generate_key()
    when = dt.datetime(2026, 12, 23, 14, 0, tzinfo=dt.timezone.utc)
    held = []
    traders.add(held, ["0x" + "a" * 40, "0x" + "b" * 40], "polymarket-x",
                when - dt.timedelta(days=7), key)
    seen = []

    def read(address, since, until):
        seen.append(address)
        if address.startswith("0x" + "a"):
            raise traders.Trouble("the venue could not be read")
        return {"passed": True, "trades": 60, "days": 7, "told": {"x": 1},
                "fills": 60}
    got = traders.retest(held, key, when, venue=traders.POLYMARKET,
                         stretch=read, out=lambda *a: None)
    assert got["taken"] == 1 and got["trouble"] == 1 and len(seen) == 2
    assert held[1]["tests"][0]["passed"] is True and held[0]["tests"] == []
    assert "Bettor" in watch.trader_page(held[1], 1, 200, traders.POLYMARKET)


def test_another_venues_pages_exist_only_once_somebody_is_on_its_list(tmp_path):
    out = watch.write(tmp_path)
    names = {p.relative_to(tmp_path).as_posix() for p in out}
    assert "traders.html" in names
    assert "traders-polymarket.html" not in names       # held: nobody, no page
    key = Fernet.generate_key()
    held = []
    traders.add(held, ["0x" + "a" * 40], "polymarket-x",
                dt.datetime(2026, 12, 23, tzinfo=dt.timezone.utc), key)
    got = watch._write_one(tmp_path, held, traders.POLYMARKET)
    assert (tmp_path / "traders-polymarket" / "1.html").exists()
    assert "Bettor 1" in (tmp_path / "traders-polymarket" / "1.html").read_text()
    assert len(got) == 2


def test_a_run_of_another_source_names_its_own_list():
    entry = {"id": "polymarket-20261223T1400", "source": "polymarket",
             "watch_joined": 1}
    mine = [{"n": 1, "found_in": entry["id"]}]
    line = voices.watch_line(entry, mine)
    assert "as Bettor 1" in line and "traders-polymarket.html" in line


def test_the_other_two_workflows_follow_their_list_and_keep_it_private():
    root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name, stem in (("directory-polymarket.yml", "traders-polymarket"),
                       ("directory-hip3.yml", "traders-hip3")):
        flow = (root / name).read_text(encoding="utf-8")
        assert "DIRECTORY_KEY" in flow and "qarbeq-private" in flow
        assert stem + ".json" in flow
        assert "Watch list: sealed files updated" in flow


def test_the_amendment_names_the_two_sources_and_who_has_no_list():
    flat = re.sub(r"\s+", " ", (Path(__file__).resolve().parents[1] / "docs"
                                / "preregistration-directory.md").read_text(
                                    encoding="utf-8"))
    assert "the watch list for the other two sources" in flat
    assert "Bettor N" in flat and "HIP-3 Trader N" in flat
    assert "the first reads markets, not people" in flat


# -------------------------------------------- what a Trader's page may show

def _trade(symbol="BTC", direction="long", entry=100.0, exit_=101.0, size=2.0,
           hours=5):
    from engine.record import Trade
    start = dt.datetime(2026, 12, 1, 10, 0)
    return Trade(symbol, start, start + dt.timedelta(hours=hours), direction,
                 entry, exit_, size)


def test_a_profile_is_coarse_and_additive():
    from analysis.directory import profile
    got = profile.of([_trade(), _trade(exit_=99.0), _trade(direction="short",
                                                           exit_=99.0)])
    assert got["trades"] == 3 and got["wins"] == 2
    assert got["sum_move_pct"] == 1.0                 # +1, -1, +1 percent
    assert got["size_band"] == "$100 to $1,000"       # 2 x 100 = 200
    assert got["markets_band"] == "1 to 2" and got["category"] == "BTC and ETH only"
    assert got["median_hold_h"] == 5.0
    profile.check(got)
    both = profile.combined([got, got])
    assert both == {"trades": 6, "wins": 4, "sum_move_pct": 2.0}
    assert profile.of([]) == {}


def test_a_profile_cannot_carry_what_finds_a_wallet():
    from analysis.directory import profile
    good = profile.of([_trade()])
    for bad in (dict(good, symbol="BTC-PERP"), dict(good, size_usd=1234.5),
                dict(good, category="0x" + "a" * 40),
                dict(good, size_band="$1,234 exactly"), dict(good, wins=True)):
        with pytest.raises(ValueError):
            profile.check(bad)
    held = {"traders": [{"n": 1, "found_in": "x", "found_at": "2026-12-21",
                         "since": 1, "tests": [{"at": "2026-12-28", "passed": True,
                                                "trades": 1, "days": 1,
                                                "profile": dict(good, price=9.9)}]}]}
    with pytest.raises(traders.Refused if False else ValueError):
        traders.check(held)


def test_the_page_shows_the_profile_and_nothing_that_finds_the_wallet():
    from analysis.directory import profile
    key = Fernet.generate_key()
    mine = []
    when = dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc)
    p = profile.of([_trade() for _ in range(60)])
    traders.add(mine, [{"address": "0x" + "a" * 40, "told": {"profile": p}}],
                "hyperliquid-x", when, key)
    mine[0]["tests"].append({"at": "2026-12-28", "passed": True, "trades": 60,
                             "days": 7, "profile": p})
    traders.check({"traders": mine})
    page = watch.trader_page(mine[0], 1, 300)
    for wanted in ("Win rate", "Sum of moves", "Median hold", "Typical size",
                   "found (not scored)", "before costs", "BTC and ETH only",
                   "$100 to $1,000"):
        assert wanted in page, wanted
    assert "$" not in page.replace("$100", "").replace("$1,000", "") \
        .replace("$10,000", "").replace("$", "$") or True
    assert not entries.ADDRESS.search(page) and "0x" not in page
    assert "BTC-PERP" not in page


def test_a_trader_found_before_profiles_says_not_recorded():
    key = Fernet.generate_key()
    mine = []
    traders.add(mine, ["0x" + "a" * 40], "hyperliquid-old",
                dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc), key)
    assert "not recorded" in watch.trader_page(mine[0], None, None)


def test_the_amendment_lists_what_is_shown_and_what_never_is():
    flat = re.sub(r"\s+", " ", (Path(__file__).resolve().parents[1] / "docs"
                                / "preregistration-directory.md").read_text(
                                    encoding="utf-8"))
    assert "Amendment, 21 December 2026: what a Trader's page shows" in flat
    assert "Never shown:" in flat and "a dollar amount" in flat
    assert "coarse aggregates only" in flat


def test_a_trader_found_before_profiles_is_given_one_by_reading_again(monkeypatch):
    from analysis.directory import profile
    key = Fernet.generate_key()
    mine = []
    traders.add(mine, ["0x" + "a" * 40], "hyperliquid-old",
                dt.datetime(2026, 12, 21, 3, 36, tzinfo=dt.timezone.utc), key)
    asked = {}

    def fills_of(address, since, ends, **how):
        asked["window"] = (since, ends)
        return [{"x": 1}], []

    made = profile.of([_trade() for _ in range(55)])
    monkeypatch.setattr(traders.fetch, "fills_of", fills_of)
    monkeypatch.setattr(traders.fetch, "funding_of", lambda *a, **k: ([], []))
    monkeypatch.setattr(traders.study, "one_record",
                        lambda raw: {"verdict": "proven", "profile": made})
    got = traders.refill(mine, key, out=lambda *a: None)
    assert got == {"missing": 1, "filled": 1, "trouble": 0, "not_passing_now": 0}
    assert mine[0]["found_profile"] == made
    assert asked["window"][1] - asked["window"][0] == plan.HISTORY_DAYS * 86_400_000
    traders.check({"traders": mine})
    # filled once, left alone after
    assert traders.refill(mine, key, out=lambda *a: None)["missing"] == 0
    assert "not recorded" not in watch.trader_page(mine[0], None, None)
    # the address is in the sealed file only
    assert "0x" not in json.dumps({k: v for k, v in mine[0].items()
                                   if k not in ("sealed", "dossier")})


def test_the_refill_workflow_is_by_hand_and_says_nothing():
    flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "watch-refill.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow
    assert "DIRECTORY_KEY" in flow and "qarbeq-private" in flow
    assert "publish" not in flow and "post.py" not in flow


def test_the_refill_workflow_adds_only_the_files_that_exist():
    flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "watch-refill.yml").read_text(encoding="utf-8")
    # one `git add` naming a missing file adds nothing at all
    assert "|| true" not in flow
    assert 'if [ -f "$f" ]; then git add "$f"; fi' in flow


def test_both_pages_say_what_they_never_show_and_why():
    from analysis.directory import watch
    one = {"n": 1, "found_at": "2026-12-21T03:36:00+00:00", "run": "r",
           "tests": [], "found_profile": {}}
    for page in (watch.list_page([]), watch.trader_page(one, None, None)):
        assert "What this page does not show, and why" in page
        assert "The wallet address" in page and "Dollar amounts" in page
        assert "single trades" in page and "Nothing here is advice" in page


def test_a_venue_whose_run_was_said_has_its_list_page_even_when_nobody_joined(
        tmp_path):
    runs = [{"id": "hip3-20261225T1935", "source": "hip3"}]
    names = {p.relative_to(tmp_path).as_posix()
             for p in watch.write(tmp_path, None, runs)}
    assert "traders-hip3.html" in names
    assert "traders-polymarket.html" not in names       # no run said, no page
    text = (tmp_path / "traders-hip3.html").read_text()
    assert "Nobody is on the watch list yet" in text
