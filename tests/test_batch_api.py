"""The keyed batch door, driven over a real socket. `ppb`.

Three of these matter more than the rest:

  * THE DISCLOSURES TRAVEL. Everything that cannot be taken off the rendered
    sheet lives in HTML, and a caller reading JSON never renders it. One test
    adds a seventh paragraph to the sheet's own constant and requires it to
    appear here without this module being touched -- so the honest half of the
    product cannot quietly become the half the buyer does not get.

  * NOTHING OF THE RECORD IS KEPT. A test walks the whole working directory
    afterwards looking for a price that was sent.

  * IT CANNOT SIGN. Not "does not": the handler takes no signing key, and a
    test reads the signature to say so.
"""
import inspect as inspect_module
import json
import threading
import urllib.error
import urllib.request
from typing import NamedTuple

import pytest

from engine.render import DOES_NOT_ESTABLISH
from server import apikeys, batch_api
from server.apikeys import Keys, MOST_RECORDS_PER_WINDOW
from server.batch_api import (MOST_RECORDS, MOST_ROWS, NO_KEY, NOT_A_KEY, OURS,
                              handler_for, serve)

pytestmark = pytest.mark.loopback

MARKER = 5312.37


def rows_for(who, count=8, marker=MARKER):
    return [{
        "who": who, "symbol": "ESZ5",
        "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
        "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
        "direction": "long" if i % 3 else "short",
        "entry_price": marker,
        "exit_price": marker + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
        "size": 1, "stop_price": 5307.25,
    } for i in range(count)]


def a_batch(how_many=3, **over):
    rows = []
    for i in range(how_many):
        rows.extend(rows_for("acct-{}".format(i)))
    body = {"rows": rows, "id_column": "who", "variants_tried": 5,
            "provenance": "live", "market": "cme_futures", "commission": 0.35}
    body.update(over)
    return body


class Running(NamedTuple):
    where: str
    keys: Keys
    root: object

    def key(self, label="a prop firm"):
        return self.keys.mint(label)

    def post(self, body, path="/batch", key=None, raw=None):
        data = raw if raw is not None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if key is not None:
            headers["Authorization"] = "Bearer {}".format(key)
        request = urllib.request.Request(self.where + path, data=data,
                                         method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return answer.status, json.loads(answer.read().decode("utf-8"))
        except urllib.error.HTTPError as refused:
            return refused.code, json.loads(refused.read().decode("utf-8"))

    def get(self, path):
        try:
            with urllib.request.urlopen(self.where + path, timeout=30) as answer:
                return answer.status, json.loads(answer.read().decode("utf-8"))
        except urllib.error.HTTPError as refused:
            return refused.code, json.loads(refused.read().decode("utf-8"))


@pytest.fixture
def running(tmp_path):
    keys = Keys(tmp_path / "keys")
    httpd = serve(keys, port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[0], httpd.server_address[1]
    try:
        yield Running("http://{}:{}".format(host, port), keys, tmp_path)
    finally:
        httpd.shutdown()


# --- the key --------------------------------------------------------------


def test_no_key_is_refused_and_the_sentence_points_at_the_free_path(running):
    code, said = running.post(a_batch())
    assert code == 401 and said["refused"] == [NO_KEY]
    assert "own browser" in said["refused"][0]


def test_a_key_we_never_minted_buys_nothing(running):
    code, said = running.post(a_batch(), key="not-a-key-at-all")
    assert code == 401 and said["refused"] == [NOT_A_KEY]


def test_a_refusal_never_repeats_the_key_back(running):
    """A refusal that echoes a credential puts it in the caller's log as well
    as ours."""
    key = running.key()
    running.keys.revoke(key)
    code, said = running.post(a_batch(), key=key)
    assert code == 403
    assert key not in json.dumps(said)


def test_a_revoked_key_is_its_own_answer_and_not_a_quota_problem(running):
    key = running.key()
    running.keys.revoke(key)
    code, said = running.post(a_batch(), key=key)
    assert code == 403 and "revoked" in said["refused"][0]


def test_we_keep_the_fingerprint_and_never_the_key(running):
    key = running.key("a prop firm")
    assert running.keys.label(key) == "a prop firm"
    written = list((running.root / "keys").glob("*.json"))
    assert written, "the fingerprint is on disk"
    for path in written:
        assert key not in path.read_text("utf-8")
        assert key not in path.name


# --- the answer -----------------------------------------------------------


def test_a_batch_comes_back_as_one_answer_per_record(running):
    code, said = running.post(a_batch(3), key=running.key())
    assert code == 200 and said["ok"]
    assert said["counts"] == {"records": 3, "read": 3, "refused": 0, "broke": 0}
    assert [one["record_id"] for one in said["records"]] == \
           ["acct-0", "acct-1", "acct-2"]
    for one in said["records"]:
        assert one["verdict"] in ("proven", "not_proven", "void")
        assert [line["code"] for line in one["lines"]] == [
            "G1", "G2", "G3", "C1", "C2", "C3", "C4", "C5", "A1", "A2"]
        assert one["variants_tried"] == 5
        assert one["gradeable"] in (True, False)


def test_every_paragraph_the_sheet_cannot_drop_is_in_the_answer(running):
    code, said = running.post(a_batch(1), key=running.key())
    assert code == 200
    titles = [one["title"] for one in said["what_this_does_not_establish"]]
    assert titles == [title for title, _ in DOES_NOT_ESTABLISH]
    assert len(titles) == 6
    assert said["not_passed_means"]


def test_a_seventh_disclosure_arrives_here_without_anybody_remembering(
        running, monkeypatch):
    """The test that keeps the two halves together. If this answer were built
    from a copied list, a paragraph added to the sheet would stop at the HTML
    and the API buyer would be the one person who never read it."""
    extra = ("A seventh thing.", "Which nobody added to this module.")
    monkeypatch.setattr(batch_api, "DOES_NOT_ESTABLISH",
                        tuple(DOES_NOT_ESTABLISH) + (extra,))
    code, said = running.post(a_batch(1), key=running.key())
    assert code == 200
    assert said["what_this_does_not_establish"][-1] == {
        "title": extra[0], "says": extra[1]}


def test_the_notes_a_file_forced_on_us_travel_too(running):
    """Without stops the sheet says so in a note under the lines. A JSON
    caller has no "under the lines"."""
    rows = [dict(row, stop_price="") for row in rows_for("acct-0")]
    code, said = running.post(a_batch(0, rows=rows), key=running.key())
    assert code == 200
    notes = " ".join(said["records"][0]["notes"])
    assert "no stop price" in notes
    assert "No check is skipped" in notes


def test_the_provisional_limit_says_it_is_provisional(running):
    code, said = running.get("/limits")
    assert code == 200
    assert said["limits"]["records_per_window_is_provisional"] is True
    assert "PROVISIONAL" in said["limits"]["says"]
    code, answered = running.post(a_batch(1), key=running.key())
    assert answered["limits"] == said["limits"], "the same numbers in both doors"


# --- what the call has to say ---------------------------------------------


def test_a_batch_with_no_id_column_is_refused_with_the_reason_it_matters(running):
    body = a_batch(2)
    body.pop("id_column")
    code, said = running.post(body, key=running.key())
    assert code == 400
    assert "paired together" in said["refused"][0]


def test_the_variant_count_has_no_default_here_either(running):
    body = a_batch(2)
    body.pop("variants_tried")
    code, said = running.post(body, key=running.key())
    assert code == 400 and "no default" in said["refused"][0]


def test_too_many_records_in_one_call_is_a_number_not_a_crash(running):
    rows = []
    for i in range(MOST_RECORDS + 1):
        rows.extend(rows_for("acct-{}".format(i), count=1))
    code, said = running.post(a_batch(0, rows=rows), key=running.key())
    assert code == 413
    assert "{:,}".format(MOST_RECORDS) in said["refused"][0]


def test_a_row_belonging_to_nobody_costs_the_buyer_nothing(running):
    """Malformed calls are refused before the allowance is spent."""
    key = running.key()
    body = a_batch(1)
    body["rows"] = body["rows"] + [{"symbol": "ESZ5"}]
    code, said = running.post(body, key=key)
    assert code == 400 and "belongs to no record" in said["refused"][0]
    assert running.keys.state(key)["records_in_window"] == 0


# --- the limit ------------------------------------------------------------


def test_the_window_is_counted_in_records_and_says_what_is_left(
        running, monkeypatch):
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 4)
    key = running.key()
    assert running.post(a_batch(3), key=key)[0] == 200
    code, said = running.post(a_batch(2), key=key)
    assert code == 429
    assert "1 are left" in said["refused"][0]
    assert "asked for 2" in said["refused"][0]


def test_being_told_no_does_not_spend_the_allowance_it_was_refused_for(
        running, monkeypatch):
    """The token module's third rule, kept here: a refusal is not a purchase."""
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 4)
    key = running.key()
    running.post(a_batch(3), key=key)
    running.post(a_batch(3), key=key)            # refused, 3 > 1 left
    assert running.keys.state(key)["records_in_window"] == 3
    assert running.post(a_batch(1), key=key)[0] == 200


def test_a_fresh_window_starts_the_allowance_again(running, monkeypatch):
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 2)
    clock = [1000.0]
    running.keys.now = lambda: clock[0]
    key = running.key()
    assert running.post(a_batch(2), key=key)[0] == 200
    assert running.post(a_batch(1), key=key)[0] == 429
    clock[0] += apikeys.WINDOW_SECONDS + 1
    assert running.post(a_batch(1), key=key)[0] == 200


# --- isolation, end to end ------------------------------------------------


def test_one_unreadable_record_is_answered_and_the_rest_are_measured(running):
    body = a_batch(2)
    body["rows"] = body["rows"] + [{"who": "acct-bad", "symbol": "ESZ5"}]
    code, said = running.post(body, key=running.key())
    assert code == 200
    assert said["counts"] == {"records": 3, "read": 2, "refused": 1, "broke": 0}
    bad = [one for one in said["records"] if one["record_id"] == "acct-bad"][0]
    assert bad["refused"] and bad["broke"] is None
    assert "verdict" not in bad, "no verdict was reached, so none is reported"


def test_a_bug_of_ours_is_a_sentence_and_never_a_traceback(running, monkeypatch):
    def broken(*args, **kwargs):
        raise ZeroDivisionError("engine/checks.py line 1, a secret of ours")

    monkeypatch.setattr(batch_api, "inspect_many", broken)
    code, said = running.post(a_batch(1), key=running.key())
    assert code == 500 and said["refused"] == [OURS]
    assert "ZeroDivisionError" not in json.dumps(said)
    assert "engine/checks.py" not in json.dumps(said)


# --- what is kept ---------------------------------------------------------


def test_nothing_of_the_record_is_kept_anywhere(running):
    """Compared before and after, because the only honest way to say "nothing
    was kept" is to look at what appeared."""
    key = running.key()
    before = {path for path in running.root.rglob("*") if path.is_file()}
    assert running.post(a_batch(3), key=key)[0] == 200
    after = {path for path in running.root.rglob("*") if path.is_file()}
    appeared = after - before
    for path in appeared:
        assert path.parent.name == "keys", \
            "the only thing a call writes is the key's own counter"
    for path in after:
        try:
            text = path.read_text("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        assert str(MARKER) not in text, "a price that was sent is on disk"


def test_this_door_cannot_sign_and_has_nothing_to_sign_with(running):
    """Not "does not use a key": is not given one. A later change that wanted
    this door to issue reports would have to add an argument."""
    assert list(inspect_module.signature(handler_for).parameters) == ["keys"]
    assert list(inspect_module.signature(serve).parameters) == ["keys", "host", "port"]
    brought_in = [line for line in inspect_module.getsource(batch_api).splitlines()
                  if line.startswith(("import ", "from "))]
    assert brought_in, "the imports were found, so their absence means something"
    for line in brought_in:
        assert "server.keys" not in line, "the private key is not reachable here"
        assert "server.issue" not in line, "nothing here can make a report"
        assert "server.store" not in line, "and there is nowhere to keep one"


# --- the group report, opt-in ---------------------------------------------


def test_there_is_no_group_report_unless_it_was_asked_for(running):
    code, said = running.post(a_batch(3), key=running.key())
    assert code == 200 and "group" not in said


def test_the_group_report_carries_the_bar_the_callers_own_search_has_to_clear(
        running):
    """The thing no individual sheet knows about: choosing the best of n
    records is n looks of the caller's own."""
    from analysis.robustness import expected_best_t, sidak_threshold
    code, said = running.post(a_batch(4, group=True), key=running.key())
    assert code == 200
    out = said["group"]
    assert out["looked_at"] == 4
    assert out["selection_bar"] == pytest.approx(sidak_threshold(4))
    assert out["best_by_luck_alone"] == pytest.approx(expected_best_t(4))
    assert "4 looks of your own" in out["says"]
    assert sum(out["counts"].values()) == 4
    assert "could not settle it" in out["not_a_prediction"]


def test_the_group_report_never_becomes_a_leaderboard(running):
    code, said = running.post(a_batch(3, group=True), key=running.key())
    out = said["group"]
    for word in ("score", "band", "grade", "rating", "winner", "top"):
        assert word not in out
    assert "ladder of goodness" in out["why_failures_are_not_ranked"]
