"""The directory: its plan, its refusals, its posters, its page.

Three kinds of test, and the first is the one that matters most. The plan is
`docs/preregistration-directory.md`, written before the code; the constants
are `analysis/directory/plan.py`; the first group reads both and fails if they
disagree. The second group is the structural refusal -- an entry that could
hold an address cannot be saved. The third is everything that touches a
service, against a fake transport: no test here talks to the network.
"""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from analysis.directory import entries, plan, post, posts, render, run
from analysis.real_record import fetch, study

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs" / "preregistration-directory.md"
WHEN = dt.datetime(2026, 12, 20, 0, 0, 0, tzinfo=dt.timezone.utc)


def said():
    text = DOCUMENT.read_text(encoding="utf-8")
    return " ".join(text.split())


def made(**over):
    """An entry with made-up counts. Nothing here is a measurement."""
    one = {
        "id": "hyperliquid-20261220T0000", "source": "hyperliquid",
        "status": entries.PUBLISHED, "opened_at": WHEN.isoformat(),
        "window_minutes": 10, "coin": "BTC", "history_days": 180,
        "spread": 0.0, "variants": 1, "taken": 25, "usable": 12,
        "dropped_thin": 13, "read_end_to_end": 11,
        "verdicts": {"not_proven": 8, "proven": 3},
        "stages": {"below_luck_floor": 5, "cleared": 3}, "said": []}
    one.update(over)
    return one


# --- the plan and the document ------------------------------------------


def test_the_document_says_it_came_first():
    text = said()
    assert "before any line of the code it describes" in text
    assert "before one byte of data was fetched for it" in text


def test_the_document_agrees_with_the_constants():
    text = said()
    assert "Hyperliquid" in text and plan.SOURCES == ("hyperliquid",)
    assert "Ten minutes" in text and plan.WINDOW_MINUTES == 10
    assert "The first {} distinct addresses".format(plan.ADDRESSES_TAKEN) in text
    assert plan.ADDRESSES_TAKEN == 25
    assert "{} days of fills and funding".format(plan.HISTORY_DAYS) in text
    assert "Fewer than {} fills is not a record".format(plan.FEWEST_FILLS) in text
    assert "fewer than {} usable records".format(plan.FEWEST_USABLE_TO_PUBLISH) in text
    assert "fewer than half of the usable records" in text
    assert plan.LEAST_READ_SHARE == 0.5
    assert "Weekly, Sundays at 00:00 UTC" in text
    assert plan.CADENCE == "weekly, Sundays at 00:00 UTC"
    assert "The spread is zero" in text and plan.SPREAD == 0.0
    assert "One version was tried" in text and plan.VARIANTS == 1
    assert "No leaderboard" in text


def test_the_line_that_is_not_crossed_is_in_the_document_and_the_code():
    text = said()
    assert "No address appears in any file, page or post" in text
    assert "Raw records are never committed" in text
    assert "no address" in plan.NOT_DONE.lower()


def test_the_assumptions_in_the_code_say_what_the_document_says():
    assert "kindest possible pricing" in plan.ASSUMPTIONS
    assert "zero" in plan.ASSUMPTIONS


# --- an entry cannot hold what it must never hold --------------------------


def test_a_made_entry_passes():
    entries.check(made())


@pytest.mark.parametrize("where", ["said", "stages"])
def test_an_address_anywhere_is_refused(where):
    wallet = "0x" + "ab" * 20
    bad = made(said=["saw " + wallet]) if where == "said" else made(
        stages={wallet: 1, "cleared": 2})
    with pytest.raises(entries.Refused):
        entries.check(bad)


def test_a_bare_long_hex_string_is_refused_too():
    with pytest.raises(entries.Refused):
        entries.check(made(said=["ab" * 20]))


def test_a_key_that_is_not_on_the_list_is_refused():
    with pytest.raises(entries.Refused):
        entries.check(made(address="anything"))
    with pytest.raises(entries.Refused):
        entries.check(made(records=[{"trades": 3}]))


def test_counts_that_do_not_add_up_are_refused():
    with pytest.raises(entries.Refused):
        entries.check(made(verdicts={"not_proven": 1, "proven": 1}))
    with pytest.raises(entries.Refused):
        entries.check(made(read_end_to_end=13, verdicts={"proven": 13}))
    with pytest.raises(entries.Refused):
        entries.check(made(taken=20))
    with pytest.raises(entries.Refused):
        entries.check(made(status="great"))


def test_a_run_is_recorded_once_and_never_replaced(tmp_path):
    held = tmp_path / "entries.json"
    entries.append(made(), held)
    assert [one["id"] for one in entries.load(held)] == [made()["id"]]
    with pytest.raises(entries.Refused):
        entries.append(made(), held)


def test_nothing_is_written_when_the_check_fails(tmp_path):
    held = tmp_path / "entries.json"
    with pytest.raises(entries.Refused):
        entries.append(made(address="x"), held)
    assert not held.exists()


def test_what_is_committed_passes_its_own_check():
    for one in entries.load():
        entries.check(one)
    text = entries.PATH.read_text(encoding="utf-8")
    assert not entries.ADDRESS.search(text)


# --- a run, against a fake venue -----------------------------------------


def stream_of(addresses):
    def go(url, subscription, until):
        yield {"channel": "trades", "data": [{"users": [one, "0x" + "00" * 20]}
                                             for one in addresses]}
    return go


def venue(post_count):
    """A fake info endpoint: `post_count` fills for every address."""
    def answer(url, payload):
        if payload["type"] == "userFillsByTime":
            rows = [{"time": payload["startTime"] + number, "tid": number}
                    for number in range(post_count)]
            return 200, json.dumps(rows)
        return 200, "[]"
    return answer


def fixed_now():
    return lambda: WHEN


def test_a_run_keeps_counts_and_no_address(tmp_path, monkeypatch):
    told = [{"broke": [], "verdict": "not_proven", "stage": "below_luck_floor"}
            for _ in range(10)]
    told += [{"broke": [], "verdict": "proven", "stage": "cleared"}]
    told += [{"broke": ["it broke"]}] * 2
    seen = iter(told)
    monkeypatch.setattr(study, "one_record", lambda raw: next(seen))
    addresses = ["0x" + "{:040x}".format(number + 1) for number in range(12)]
    entry = run.run_source(
        "hyperliquid", WHEN, tmp_path, stream=stream_of(addresses),
        how={"post": venue(60), "pace": 0}, now=fixed_now(),
        sleep=lambda seconds: None)
    entries.check(entry)
    assert entry["status"] == entries.PUBLISHED
    assert entry["taken"] == 13 and entry["usable"] == 13
    assert entry["read_end_to_end"] == 11
    assert entry["verdicts"] == {"not_proven": 10, "proven": 1}
    assert not entries.ADDRESS.search(json.dumps(entry))


def test_thin_records_are_set_aside_and_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "one_record", lambda raw: {
        "broke": [], "verdict": "not_proven", "stage": "too_little_data"})
    entry = run.run_source(
        "hyperliquid", WHEN, tmp_path, stream=stream_of(["0x" + "11" * 20]),
        how={"post": venue(plan.FEWEST_FILLS - 1), "pace": 0}, now=fixed_now(),
        sleep=lambda seconds: None)
    assert entry["usable"] == 0 and entry["dropped_thin"] == 2
    assert entry["status"] == entries.TOO_FEW


def test_a_window_that_sees_nobody_is_recorded_as_not_run(tmp_path):
    entry = run.run_source(
        "hyperliquid", WHEN, tmp_path, stream=stream_of([]),
        how={"post": venue(60), "pace": 0}, now=fixed_now(),
        sleep=lambda seconds: None)
    assert entry["status"] == entries.NOT_RUN
    entries.check(entry)


def test_the_status_follows_the_document():
    assert run.status_of({"usable": 9, "read_end_to_end": 9}) == entries.TOO_FEW
    assert run.status_of({"usable": 10, "read_end_to_end": 4}) == entries.PIPELINE_FAILED
    assert run.status_of({"usable": 10, "read_end_to_end": 5}) == entries.PUBLISHED


def test_an_unknown_source_is_refused(tmp_path):
    with pytest.raises(ValueError):
        run.run_source("somewhere", WHEN, tmp_path)


# --- what is said --------------------------------------------------------


def test_a_published_text_fits_the_smallest_limit_and_names_nobody():
    text = posts.short(made())
    assert len(text) <= posts.BLUESKY_LIMIT
    assert "Nobody is named" in text and posts.url() in text
    assert posts.sane(made(), text, posts.BLUESKY_LIMIT) == []


def test_a_failed_pipeline_is_said_as_that_and_not_as_a_finding():
    entry = made(status=entries.PIPELINE_FAILED, read_end_to_end=3,
                 verdicts={"not_proven": 3}, stages={"too_little_data": 3})
    text = posts.short(entry)
    assert "failure of the pipeline" in text and "finding about traders" in text


def test_the_gate_stops_what_must_not_go_out():
    entry = made()
    assert posts.sane(entry, "x" * 301, 300)
    assert posts.sane(entry, "see 0x" + "ab" * 20, 300)
    assert posts.sane(made(status=entries.TOO_FEW), "ok", 300)
    assert posts.sane(made(verdicts={"not_proven": 1, "proven": 1}), "ok", 300)


def test_the_article_carries_the_caveats():
    title, body = posts.long(made())
    assert "Directory update" in title
    assert plan.ASSUMPTIONS in body and plan.NOT_DONE in body
    assert "upper bound" in body


# --- the four posters, against a fake transport ---------------------------


class Fake:
    """Records every call. Pretends every service said yes."""
    def __init__(self, status=200, body=None):
        self.calls, self.status, self.body = [], status, body

    def __call__(self, url, data, headers):
        self.calls.append((url, json.loads(data.decode("utf-8")), dict(headers)))
        if self.body is not None:
            return self.status, self.body
        if url.endswith("createSession"):
            return 200, json.dumps({"accessJwt": "jwt-for-test", "did": "did:test:1"})
        return self.status, "{}"


ALL = {"BLUESKY_HANDLE": "someone.test", "BLUESKY_APP_PASSWORD": "pw-for-test",
       "MASTODON_INSTANCE": "https://mastodon.test", "MASTODON_TOKEN": "tok-m",
       "DEVTO_API_KEY": "key-d", "TELEGRAM_BOT_TOKEN": "tok-t",
       "TELEGRAM_CHAT_ID": "@channel_test"}


def test_posting_is_off_unless_asked_for():
    assert post.is_live({}) is False
    assert post.is_live({"DIRECTORY_POST": "yes"}) is False
    assert post.is_live({"DIRECTORY_POST": "live"}) is True
    assert post.is_live({"DIRECTORY_POST": " LIVE "}) is True


def test_a_dry_run_sends_nothing_and_prints_what_it_would():
    fake, said_out = Fake(), []
    got = post.dispatch(made(), live=False, environ=ALL, send=fake,
                        out=said_out.append)
    assert fake.calls == []
    assert [one["detail"] for one in got] == ["dry run"] * 4
    assert any("DRY RUN" in line for line in said_out)


def test_live_sends_to_every_configured_platform():
    fake = Fake()
    got = post.dispatch(made(), live=True, environ=ALL, send=fake,
                        out=lambda line: None)
    assert {one["platform"] for one in got} == {
        "bluesky", "mastodon", "telegram", "devto"}
    assert all(one["ok"] for one in got)
    urls = [one[0] for one in fake.calls]
    assert any(url.endswith("createRecord") for url in urls)
    assert any(url.endswith("/api/v1/statuses") for url in urls)
    assert any("dev.to/api/articles" in url for url in urls)
    assert any("sendMessage" in url for url in urls)


def test_a_platform_without_secrets_is_skipped_not_failed():
    fake = Fake()
    got = post.dispatch(made(), live=True, environ={}, send=fake,
                        out=lambda line: None)
    assert fake.calls == []
    assert [one["ok"] for one in got] == [None] * 4


def test_one_platform_failing_does_not_stop_the_rest():
    calls = []

    def send(url, data, headers):
        calls.append(url)
        if "bsky" in url and url.endswith("createSession"):
            return 401, "no"
        return 200, "{}"

    got = {one["platform"]: one for one in post.dispatch(
        made(), live=True, environ=ALL, send=send, out=lambda line: None)}
    assert got["bluesky"]["ok"] is False
    assert got["mastodon"]["ok"] and got["telegram"]["ok"] and got["devto"]["ok"]


def test_a_secret_never_appears_in_what_is_reported():
    said_out = []
    fake = Fake(status=500, body="boom")
    got = post.dispatch(made(), live=True, environ=ALL, send=fake,
                        out=said_out.append)
    shown = " ".join(said_out + [one["detail"] for one in got])
    for secret in ("pw-for-test", "tok-m", "key-d", "tok-t", "jwt-for-test"):
        assert secret not in shown


def test_the_bluesky_link_is_clickable_at_the_right_bytes():
    text = "café — see " + posts.url()
    facet = post.link_facet(text, posts.url())
    raw = text.encode("utf-8")
    start, end = facet["index"]["byteStart"], facet["index"]["byteEnd"]
    assert raw[start:end].decode("utf-8") == posts.url()
    assert facet["features"][0]["uri"] == posts.url()
    assert post.link_facet("no link here", posts.url()) is None


def test_bluesky_logs_in_then_posts_the_record_to_the_session_repo():
    fake = Fake()
    post.bluesky("hello " + posts.url(), ALL, fake,
                 now=lambda: WHEN)
    (login, sent_login, _), (create, sent, headers) = fake.calls
    assert login.endswith("com.atproto.server.createSession")
    assert sent_login == {"identifier": "someone.test", "password": "pw-for-test"}
    assert create.endswith("com.atproto.repo.createRecord")
    assert sent["repo"] == "did:test:1"
    assert sent["collection"] == "app.bsky.feed.post"
    assert sent["record"]["createdAt"] == "2026-12-20T00:00:00.000Z"
    assert sent["record"]["facets"]
    assert headers["Authorization"] == "Bearer jwt-for-test"


def test_mastodon_wants_https_and_a_token():
    fake = Fake()
    bad = dict(ALL, MASTODON_INSTANCE="http://mastodon.test")
    assert post.mastodon("x", bad, fake)["ok"] is False
    assert fake.calls == []
    post.mastodon("x", ALL, fake)
    url, sent, headers = fake.calls[0]
    assert url == "https://mastodon.test/api/v1/statuses"
    assert sent == {"status": "x"} and headers["Authorization"] == "Bearer tok-m"


def test_devto_sends_an_article_with_the_key_in_the_header():
    fake = Fake()
    post.devto("A title", "# body", ALL, fake)
    url, sent, headers = fake.calls[0]
    assert url == post.DEVTO and headers["api-key"] == "key-d"
    assert sent["article"]["title"] == "A title"
    assert len(sent["article"]["tags"]) <= 4


def test_telegram_never_reports_its_own_url():
    fake = Fake(status=403, body="forbidden")
    got = post.telegram("x", ALL, fake)
    assert "tok-t" not in got["detail"]


def test_a_text_that_fails_the_gate_is_not_sent(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(posts, "short", lambda entry: "x" * 400)
    got = post.dispatch(made(), live=True, environ=ALL, send=fake,
                        out=lambda line: None)
    blocked = {one["platform"] for one in got if "not sent" in one["detail"]}
    assert "bluesky" in blocked
    assert not any("createRecord" in call[0] for call in fake.calls)


def test_a_run_that_is_not_publishable_is_not_posted():
    fake = Fake()
    got = post.dispatch(made(status=entries.TOO_FEW), live=True, environ=ALL,
                        send=fake, out=lambda line: None)
    assert fake.calls == []
    assert all("not sent" in one["detail"] for one in got)


# --- the page ---------------------------------------------------------------


def test_an_empty_directory_says_so_and_when_the_first_is_due():
    page = render.page([])
    assert "No run has been recorded yet" in page and plan.CADENCE in page


def test_the_page_has_no_script_and_loads_nothing():
    page = render.page([made()])
    assert "<script" not in page.lower()
    assert not re.search(r"(src|href)=\"https?://(?!github\.com)", page)
    assert "<link" not in page.lower()


def test_the_page_shows_counts_and_no_address():
    page = render.page([made()])
    assert ">11<" in page and ">8<" in page and ">3<" in page
    assert not entries.ADDRESS.search(page)


def test_the_page_escapes_what_it_is_given():
    page = render.page([made(source="<b>x</b>", said=["<img src=x>"])])
    assert "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page
    assert "<img src=x>" not in page


def test_the_newest_run_is_first():
    older = made(id="a", opened_at="2026-12-13T00:00:00+00:00")
    newer = made(id="b", opened_at="2026-12-20T00:00:00+00:00")
    page = render.page([older, newer])
    body = page[page.index("<tbody>"):page.index("</tbody>")]
    assert body.index("2026-12-20") < body.index("2026-12-13")


def test_the_page_is_written_where_the_site_is_built(tmp_path):
    target = render.write(tmp_path, [made()])
    assert target.name == "directory.html"
    assert "Directory" in target.read_text(encoding="utf-8")


def test_the_site_build_writes_the_directory():
    text = (ROOT / "web" / "build.py").read_text(encoding="utf-8")
    assert "render.write(out)" in text


def test_every_line_of_the_sheet_has_a_gloss_on_the_page():
    from engine import sheet
    glossed = {code for code, _, _ in render.LINES}
    assert glossed == set(sheet.NAMES)
    page = render.page([])
    for code, name in sheet.NAMES.items():
        assert name in page


def test_every_stage_the_sheet_can_report_is_explained():
    from engine import sheet
    explained = {key for key, _, _ in render.STAGES}
    reportable = {sheet.STAGE_TOO_LITTLE, sheet.STAGE_BELOW_LUCK,
                  sheet.STAGE_BELOW_BAR, sheet.STAGE_UNREADABLE,
                  sheet.STAGE_CLEARED}
    assert reportable <= explained


def test_the_page_says_what_it_does_not_say():
    page = render.page([made()])
    for phrase in ("It does not say who is good or bad",
                   "The spread is taken as zero",
                   "firm count", "How a run works",
                   "What the inspection looks at", "Where a record can stop",
                   "The first look, October 2026", "Can I check any of this"):
        assert phrase in page


def test_the_chart_is_drawn_from_the_runs_and_needs_no_script():
    page = render.page([made()])
    assert "<svg" in page and "did not pass" in page
    assert "<svg" not in render.page([])
    assert "<script" not in page.lower()


def test_a_failed_pipeline_run_is_not_dressed_as_a_finding():
    entry = made(status=entries.PIPELINE_FAILED, read_end_to_end=3,
                 verdicts={"not_proven": 3}, stages={"too_little_data": 3})
    page = render.page([entry])
    assert "failure of the instrument, not a finding" in page
    assert "did not pass the inspection even at zero spread" not in page


def test_a_run_not_posted_does_not_become_the_latest():
    page = render.page([made(status=entries.TOO_FEW)])
    assert "No run has been recorded yet" in page
