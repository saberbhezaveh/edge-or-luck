"""The mini-series: the plan agrees with its document, each post is a fixed
template filled with counts, and a post the plan cannot say is held."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from analysis.directory import (calib, calibtopics as T, entries, posts,
                                publish_study, series as S, series_plan as P)

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / P.DOC).read_text(encoding="utf-8")


def _flat(text):
    return re.sub(r"\s+", " ", text)


def _entry(crypto_up=0.90, groups=(("Crypto", 400, 300), ("Sports", 300, 200),
                                   ("Politics and elections", 200, 150))):
    e = {"window_from": "2026-10-25T18:15:52+00:00",
         "window_to": "2026-12-20T18:15:52+00:00", "counted": 1000,
         "groups": {n: T._blank() for n in T._names()}, "total": T._blank()}

    def fill(group, n, price, share):
        for h in ("7", "1"):
            for i in range(n):
                yes = i < round(n * share)
                calib.add(e["groups"][group][h], price, None, yes)
                calib.add(e["total"][h], price, None, yes)
    shares = {"Crypto": crypto_up, "Sports": 0.97, "Politics and elections": 0.94}
    for name, high, low in groups:
        fill(name, high, 0.95, shares[name])
        fill(name, low, 0.04, 0.05)
    return e


def test_the_document_agrees_with_the_constants():
    d = _flat(DOC)
    assert "**Under 2%, 2% to 5%, 5% to 10%, Over 10%**" in d
    assert P.POLL == ("Under 2%", "2% to 5%", "5% to 10%", "Over 10%")
    assert "open 72 hours" in d and P.POLL_HOURS == 72
    assert "at least **100** markets" in d and P.FEWEST_IN_BIN == 100
    assert "Amendment 1 changed" in d and P.FEWEST_GROUPS == 0
    assert "up to **3** days later" in d and P.LATE_DAYS == 3
    assert "on any day before its answer" in d
    assert "[0.9, 1]" in d and "[0, 0.1)" in d
    assert (P.HIGH_BIN, P.LOW_BIN) == (9, 0) and P.HORIZON == "1"
    assert "**one-day**" in d
    assert P.DAYS == (0, 3, 7, 10) and len(P.KINDS) == 4
    assert "nobody is asked before a post of a series goes out" in d


def test_the_facts_come_from_the_two_end_bins():
    f = S.facts(_entry())
    high = f["high"]["pooled"]
    assert high["n"] == 900 and high["count"] == 900 - round(400 * .9) \
        - round(300 * .97) - round(200 * .94)
    assert f["high"]["ready"] and f["low"]["ready"]
    assert [g["group"] for g in f["high"]["groups"]] == [
        "Crypto", "Sports", "Politics and elections"]
    crypto = f["high"]["groups"][0]
    assert crypto["reading"] == "more"           # 10% against 5% implied, n=400


def test_a_topic_with_under_a_hundred_markets_is_not_shown_but_the_pooled_row_stands():
    f = S.facts(_entry(groups=(("Crypto", 400, 300), ("Sports", 99, 200),
                               ("Politics and elections", 200, 150))))
    assert [g["group"] for g in f["high"]["groups"]] == [
        "Crypto", "Politics and elections"]
    assert f["high"]["ready"] and f["low"]["ready"]
    # a pooled bin under a hundred markets holds that end, and only that end
    g = S.facts(_entry(groups=(("Crypto", 60, 300), ("Sports", 20, 200),
                               ("Politics and elections", 10, 150))))
    assert g["high"]["pooled"] is None and g["high"]["ready"] is False
    assert g["low"]["ready"] is True
    ps = [S.Post(n, g) for n in range(4)]
    assert [p.ready() for p in ps] == [False, False, True, True]
    assert "fewer than 100 markets here are not shown" in \
        S.Post(3, f).texts()["telegram"]


def test_groups_that_do_not_add_up_hold_everything():
    e = _entry()
    e["total"]["1"]["counted"] += 1
    with pytest.raises(S.Held):
        S.facts(e)


def test_every_text_is_a_fixed_template_that_fits_and_says_where_the_data_come_from():
    f = S.facts(_entry())
    for n in range(4):
        p = S.Post(n, f)
        said = p.texts()
        assert len(said["bluesky"]) <= posts.BLUESKY_LIMIT - 30
        assert posts.mastodon_length(said["mastodon"]) <= posts.MASTODON_LIMIT
        assert len(said["telegram"]) <= posts.TELEGRAM_LIMIT
        for platform in ("bluesky", "mastodon", "telegram"):
            wrong = publish_study.sane(
                said[platform], 10_000, len,
                "Polymarket" if platform != "bluesky" else "Polymarket")
            assert not wrong, (p.ID, platform, wrong)
        assert not entries.ADDRESS.search(json.dumps(said))
        if p.kind.startswith("answer"):
            title, body = said["devto"]
            assert "Polymarket" in body and "Not advice" in body
        assert "NEVER" not in json.dumps(said)


def test_the_questions_carry_a_poll_and_skip_devto_and_the_answers_do_not():
    f = S.facts(_entry())
    q, a = S.Post(0, f), S.Post(1, f)
    assert q.POLL == P.POLL and q.SKIP == ("devto",)
    assert a.POLL == () and a.SKIP == ()
    assert "Thursday" in q.texts()["mastodon"]


def test_the_politics_group_is_said_in_the_same_words_as_the_others():
    f = S.facts(_entry())
    text = S.Post(1, f).texts()["telegram"]
    crypto = re.search(r"Crypto: (1 in \d+) \((\d+\.\d)%\)", text)
    politics = re.search(r"Politics and elections: (1 in \d+) \((\d+\.\d)%\)",
                         text)
    assert crypto and politics
    assert "wrong" not in text.lower() and "biased" not in text.lower()


def test_a_post_is_due_on_its_day_and_three_days_after_and_never_later():
    f = S.facts(_entry())
    ps = [S.Post(n, f) for n in range(4)]
    state = {P.SLUG: {"start": "2027-01-04"}}           # a Monday
    got = lambda day: [p.number for p in S.due(
        dt.date.fromisoformat(day), state, ps)]
    assert got("2027-01-03") == []
    assert got("2027-01-04") == [0]
    assert got("2027-01-07") == [1] and got("2027-01-06") == [0]
    assert got("2027-01-11") == [2] and got("2027-01-14") == [3]
    assert got("2027-01-18") == []
    assert S.due(dt.date(2027, 1, 4), {}, ps) == []


def test_the_start_is_the_next_monday_and_never_moves():
    mon, thu = dt.date(2026, 12, 28), dt.date(2026, 12, 31)
    assert S.start(mon, {}, True)[P.SLUG]["start"] == "2026-12-28"
    assert S.start(thu, {}, True)[P.SLUG]["start"] == "2027-01-04"
    assert S.start(thu, {}, False) == {}
    held = {P.SLUG: {"start": "2026-12-28"}}
    assert S.start(thu, held, True) == held


def test_the_pictures_are_drawn_and_the_page_is_written(tmp_path, monkeypatch):
    f = S.facts(_entry())
    monkeypatch.setattr(S, "edition", lambda state=None: _entry())
    for n in range(4):
        got = S.Post(n, f).make_charts(tmp_path)
        assert got.exists() and got.stat().st_size > 5_000
    html = S.page({})
    assert "Priced at 90% or more" in html and "What this does not say" in html
    assert "Politics and elections" in html
    assert "NEVER" not in html


def test_the_workflow_asks_nobody_and_runs_on_mondays_and_thursdays():
    flow = (ROOT / ".github" / "workflows" / "series.yml").read_text(
        encoding="utf-8")
    assert '"13 14-18 * * 1,4"' in flow
    assert "test_series" in flow and "publish_series" in flow
    steps = flow.split("steps:")[1]
    assert steps.index("web/build.py") < steps.index("publish_series")
    assert "DIRECTORY_POST" in flow


def test_a_question_is_said_with_a_poll_on_two_platforms_and_not_on_devto(tmp_path):
    f = S.facts(_entry())
    q = S.Post(0, f)
    seen = []

    def send(url, body, headers, method):
        seen.append((url, body))
        if "sendPhoto" in url or "sendMessage" in url:
            return 200, json.dumps({"result": {"message_id": 7}})
        if "sendPoll" in url:
            return 200, json.dumps({"result": {"message_id": 8}})
        if url.endswith("/api/v1/statuses"):
            return 200, json.dumps({"id": "1", "url": "https://m/1"})
        if "bsky.social" in url and "createSession" in url:
            return 200, json.dumps({"accessJwt": "a", "did": "did:plc:x"})
        if "createRecord" in url:
            return 200, json.dumps({"uri": "at://x/y/1", "cid": "c"})
        if "uploadBlob" in url:
            return 200, json.dumps({"blob": {"ref": {"$link": "b"},
                                             "mimeType": "image/png", "size": 1}})
        return 200, json.dumps({})
    env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "@c",
           "MASTODON_INSTANCE": "https://m.example", "MASTODON_TOKEN": "k",
           "BLUESKY_HANDLE": "h", "BLUESKY_APP_PASSWORD": "p",
           "DEVTO_API_KEY": "d"}
    import analysis.directory.series as mod
    monkey = pytest.MonkeyPatch()
    monkey.setattr(mod, "chart_path",
                   lambda pid, base=None: tmp_path / pid / "chart.png")
    try:
        publish_study.say(None, live=True, study=q, environ=env, send=send,
                          store=tmp_path / "posts.json", sleep=lambda s: None,
                          up=lambda url: True, out=lambda *a: None)
    finally:
        monkey.undo()
    urls = [u for u, _ in seen]
    assert any("sendPoll" in u for u in urls)
    assert not any("dev.to" in u for u in urls)
    status = [b for u, b in seen if u.endswith("/api/v1/statuses")][0]
    payload = json.loads(status)
    assert payload["poll"]["options"] == list(P.POLL)
    assert payload["poll"]["expires_in"] == 72 * 3600
    assert "media_ids" not in payload
    poll = [b for u, b in seen if "sendPoll" in u][0]
    assert json.loads(poll)["options"] == list(P.POLL)
    held = json.loads((tmp_path / "posts.json").read_text())
    assert "devto" not in json.dumps(held)
