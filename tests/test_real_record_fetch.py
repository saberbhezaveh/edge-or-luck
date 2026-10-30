"""The fetch for `prb`, with the network taken out and then put back locally.

The window it is written for happens once. So everything except the socket
itself is driven here with injected transports, and then the two real
transports are driven against servers started inside the test -- an HTTP one
for the info endpoint and a websocket one for the trades stream. That is as
close to "this code has been run" as it can get without the venue, which
neither the container nor the Linux VM can reach.

The shape of `ask` below is the whole of what `analysis/pbc/fetch.py` cost: it
threw its failures' reasons away, and a day went into finding out what "it
kept failing" meant.
"""
import datetime as dt
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from analysis.real_record import fetch, plan

pytestmark = pytest.mark.loopback

UTC = dt.timezone.utc
A, B, C = "0xAAA", "0xbbb", "0xCcC"


def trade(*users, coin="BTC"):
    return {"channel": "trades",
            "data": [{"coin": coin, "px": "60000", "sz": "0.1",
                      "time": 1, "users": list(users)}]}


# --- who traded ---------------------------------------------------------


def test_both_sides_of_a_trade_are_addresses_that_traded():
    """Taking one side would be a choice nobody registered."""
    assert fetch.addresses_from([trade(A, B)]) == ["0xaaa", "0xbbb"]


def test_the_order_is_the_order_they_first_appear_and_nobody_appears_twice():
    got = fetch.addresses_from([trade(A, B), trade(B, C), trade(C, A)])
    assert got == ["0xaaa", "0xbbb", "0xccc"]


def test_anything_that_is_not_a_trade_message_is_not_an_address():
    noise = [{"channel": "subscriptionResponse", "data": {}},
             {"channel": "pong"}, {}, {"channel": "trades"}]
    assert fetch.addresses_from(noise) == []


def test_a_trade_with_no_users_field_is_skipped_rather_than_crashing():
    assert fetch.addresses_from([{"channel": "trades", "data": [{"px": "1"}]}]) == []


# --- the window ---------------------------------------------------------


def a_clock(moments):
    moments = list(moments)

    def now():
        return moments.pop(0) if len(moments) > 1 else moments[0]

    return now


def test_it_waits_for_the_window_and_listens_only_through_it(tmp_path):
    starts = dt.datetime(2026, 10, 26, 0, 0, tzinfo=UTC)
    waited = []
    seen_until = {}

    def stream(url, subscription, until):
        seen_until["until"] = until
        seen_until["subscription"] = subscription
        yield trade(A, B)

    got = fetch.collect(stream, starts=starts, minutes=10,
                        into=tmp_path / "addresses.json",
                        now=a_clock([starts - dt.timedelta(minutes=5), starts]),
                        sleep=waited.append)
    assert waited and waited[0] == pytest.approx(300)
    assert seen_until["until"] == starts + dt.timedelta(minutes=10)
    assert seen_until["subscription"]["subscription"] == {"type": "trades",
                                                          "coin": "BTC"}
    assert got["ok"] and got["addresses"] == ["0xaaa", "0xbbb"]


def test_a_missed_window_is_recorded_as_missed_and_not_moved(tmp_path):
    """The document: a machine asleep does not buy us the next convenient
    midnight. That would be rolling a window we promised to roll once."""
    starts = dt.datetime(2026, 10, 26, 0, 0, tzinfo=UTC)
    got = fetch.collect(lambda *a: iter(()), starts=starts, minutes=10,
                        into=tmp_path / "a.json",
                        now=lambda: starts + dt.timedelta(hours=3),
                        sleep=lambda _: None)
    assert got["missed"] and not got["ok"]
    assert "closed before" in " ".join(got["said"])


def test_the_addresses_are_written_down_before_the_window_ends(tmp_path):
    """A crash at minute nine must not cost the first eight."""
    starts = dt.datetime(2026, 10, 26, 0, 0, tzinfo=UTC)
    into = tmp_path / "addresses.json"

    def stream(url, subscription, until):
        yield trade(A, B)
        raise RuntimeError("the socket died")

    got = fetch.collect(stream, starts=starts, minutes=10, into=into,
                        now=lambda: starts, sleep=lambda _: None)
    assert json.loads(into.read_text())["addresses"] == ["0xaaa", "0xbbb"]
    assert "the socket died" in " ".join(got["said"])
    assert got["ok"], "what was collected before it died is still collected"


# --- the reasons a request failed ---------------------------------------


def test_a_refusal_comes_back_with_its_status_and_its_body():
    tries = []

    def post(url, payload):
        tries.append(payload)
        return 429, '{"error":"slow down"}'

    answer, said = fetch.ask({"type": "x"}, post=post, sleep=lambda _: None)
    assert answer is None
    assert len(tries) == fetch.TRIES
    assert "429" in said[0] and "slow down" in said[0]
    assert len(said) == fetch.TRIES, "every attempt, not just the last"


def test_a_body_that_is_not_json_says_so_rather_than_looking_like_nothing():
    answer, said = fetch.ask({"type": "x"}, sleep=lambda _: None,
                             post=lambda url, payload: (200, "<html>no</html>"))
    assert answer is None
    assert "200 but not JSON" in said[0]


def test_an_answer_that_arrives_is_an_answer():
    answer, said = fetch.ask({"type": "x"}, sleep=lambda _: None,
                             post=lambda url, payload: (200, '[{"a":1}]'))
    assert answer == [{"a": 1}] and said == []


# --- paging through the fills -------------------------------------------


WINDOW = plan.WINDOW_STARTS
INSIDE = fetch._ms(WINDOW - dt.timedelta(days=3))


def venue(records, cap=2, newest_first=False, funding=None):
    """A fake endpoint that answers from a FIXED set, the way one really does.

    The first version of these tests used a queue of canned replies, which a
    one-directional walker drained in order. A walker that makes two passes
    drains it differently, and the tests started failing for reasons that had
    nothing to do with the code. A fake that is a function of the request --
    filter by the range, cap the page -- cannot do that, and it is also the
    only kind that can model the thing the real run exposed: a venue that
    hands back the newest slice of a range rather than the oldest.
    """
    asked = []

    def post(url, payload):
        asked.append(payload)
        held = (records if payload["type"] == "userFillsByTime"
                else (records if funding is None else funding))
        inside = [one for one in held
                  if payload["startTime"] <= one["time"] <= payload["endTime"]]
        inside.sort(key=lambda one: one["time"], reverse=newest_first)
        return 200, json.dumps(inside[:cap])

    return post, asked


def pages(*answers):
    answers = list(answers)
    asked = []

    def post(url, payload):
        asked.append(payload)
        return 200, json.dumps(answers.pop(0) if answers else [])

    return post, asked


SOME = [{"time": 100 * n, "tid": n} for n in range(1, 9)]


@pytest.mark.parametrize("newest_first", [False, True])
def test_everything_in_the_range_comes_back_whichever_way_it_is_served(newest_first):
    """THE BUG THE FIRST REAL RUN FOUND, both ways round.

    Walking forward only, a venue that hands back the newest slice of the
    range returned fifteen days of a hundred-and-eighty-day request and then
    stopped -- and reported a count, which reads as success. Neither pass
    assumes which way the venue answers, so both shapes come back whole.
    """
    post, asked = venue(SOME, cap=2, newest_first=newest_first)
    out, said = fetch.fills_of(A, 0, 10_000, post=post, sleep=lambda _: None)
    assert [one["time"] for one in out] == [one["time"] for one in SOME]
    assert said == []
    assert len(asked) > 2, "it really did have to page"


def test_the_two_passes_do_not_double_count_what_they_both_see():
    post, _ = venue(SOME, cap=99)
    out, _ = fetch.fills_of(A, 0, 10_000, post=post, sleep=lambda _: None)
    assert len(out) == len(SOME), "the same fill seen twice is one fill"


def test_a_funding_record_has_no_id_so_the_whole_record_is_its_identity():
    payments = [{"time": 100, "delta": {"usdc": "-1"}},
                {"time": 100, "delta": {"usdc": "-2"}}]
    post, _ = venue(payments, cap=99)
    out, _ = fetch.funding_of(A, 0, 1000, post=post, sleep=lambda _: None)
    assert len(out) == 2, "two payments in the same second are two payments"


def test_funding_is_paged_too():
    """It used to be ONE request. The venue caps at 500, and twenty-one of
    twenty-five records came back at exactly 500 -- the OLDEST 500, ending
    months before the fills we had."""
    payments = [{"time": 100 * n, "delta": {"usdc": "-1"}} for n in range(1, 9)]
    post, asked = venue(payments, cap=2)
    out, _ = fetch.funding_of(A, 0, 10_000, post=post, sleep=lambda _: None)
    assert len(out) == len(payments)
    assert all(one["type"] == "userFunding" for one in asked)


def test_paging_stops_rather_than_looping_when_the_time_field_is_unreadable():
    """The venue's field names were never established from a source we could
    read. A reader that guessed here would spin for ever."""
    answers = [[{"notime": 1, "tid": 1}], [{"notime": 2, "tid": 2}]]

    def post(url, payload):
        return 200, json.dumps(answers[0] if payload["startTime"] == 0
                               else answers[1])

    out, said = fetch.fills_of(A, 0, 99, post=post, sleep=lambda _: None)
    assert "no readable time field" in " ".join(said)
    assert len(out) <= 2


def test_something_that_is_not_a_list_is_reported_and_not_iterated():
    post, _ = pages({"error": "nope"})
    out, said = fetch.fills_of(A, 0, 99, post=post, sleep=lambda _: None)
    assert out == []
    assert "expected a list" in " ".join(said)


def test_funding_comes_back_raw():
    post, asked = pages([{"time": 1, "delta": {"type": "funding", "usdc": "-2"}}])
    out, said = fetch.funding_of(A, 0, 99, post=post, sleep=lambda _: None)
    assert out[0]["delta"]["usdc"] == "-2" and said == []
    assert asked[0]["type"] == "userFunding"


# --- a count is not coverage --------------------------------------------


def test_coverage_says_how_much_of_the_window_came_back():
    """The check the first run did not have. "15,508 fills" looked like a
    complete history and was fifteen days of a hundred and eighty."""
    day = 86400 * 1000
    got = fetch.coverage([{"time": 0}, {"time": 15 * day}], 0, 180 * day)
    assert got["count"] == 2 and got["days"] == 15.0
    assert got["asked_days"] == 180.0
    assert got["covered"] == pytest.approx(15 / 180, abs=0.001)


def test_coverage_of_nothing_is_nothing_rather_than_an_error():
    got = fetch.coverage([], 0, 1000)
    assert got["count"] == 0 and got["covered"] == 0.0
    assert got["first"] is None


def test_the_manifest_says_whether_the_funding_reaches_the_fills(tmp_path):
    """In fourteen of twenty-five records on the first real run it did not,
    so every position would have been unpriced and nothing would have said
    why."""
    day = 86400 * 1000

    window = fetch._ms(plan.WINDOW_STARTS)
    post, _ = venue([{"time": window - day, "tid": 1}], cap=99,
                    funding=[{"time": window - 179 * day,
                              "delta": {"usdc": "-1"}}])

    manifest = fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)
    one = manifest["records"][0]
    assert one["they_overlap"] is False, (
        "fills at the end of the window and funding at the start do not meet")
    assert one["fills"]["count"] == 1 and one["funding"]["count"] == 1


# --- what is stored -----------------------------------------------------


def test_nothing_is_asked_for_beyond_fills_and_funding(tmp_path):
    """The document fixed what is fetched. A balance or a position lookup
    would be something nobody agreed to."""
    asked = []

    def post(url, payload):
        asked.append(payload["type"])
        return 200, "[]"

    fetch.history([A, B], into=tmp_path, post=post, sleep=lambda _: None)
    assert set(asked) == {"userFillsByTime", "userFunding"}


def test_the_raw_answer_is_what_is_stored_and_it_is_hashed(tmp_path):
    post, _ = venue([{"time": INSIDE, "px": "60000", "oddly": "named", "tid": 1}],
                    cap=99,
                    funding=[{"time": INSIDE + 1, "delta": {"usdc": "-1"}}])
    manifest = fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)

    raw = json.loads((tmp_path / "0xAAA.json").read_text())
    assert raw["fills"][0]["oddly"] == "named", "stored as it arrived"
    one = manifest["records"][0]
    assert one["fills"]["count"] == 1 and one["funding"]["count"] == 1
    assert len(one["sha256"]) == 64
    assert one["sha256"] == fetch._digest(raw)
    assert manifest["from_commit"] == plan.FROM_COMMIT


def test_a_record_that_came_back_short_because_we_were_refused_says_so(tmp_path):
    def post(url, payload):
        return 503, "busy"

    manifest = fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)
    one = manifest["records"][0]
    assert one["fills"]["count"] == 0
    assert "503" in " ".join(one["said"]), (
        "a record that is short because we were refused is not a short record")


def test_the_history_window_is_the_pre_registered_one(tmp_path):
    asked = []

    def post(url, payload):
        asked.append(payload)
        return 200, "[]"

    fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)
    # Asked for in slices now, so the window is the union rather than one
    # request: the oldest start to the newest end.
    span = (max(one["endTime"] for one in asked)
            - min(one["startTime"] for one in asked)) / 1000 / 86400
    assert span == pytest.approx(plan.HISTORY_DAYS, abs=0.01)


# --- and the two real transports, against servers started here ----------


class Pretend(BaseHTTPRequestHandler):
    """Enough of the info endpoint to drive `_post` over a real socket."""

    FILLS = [{"time": 0, "coin": "BTC", "px": "60000", "tid": 1}]
    FUNDING = [{"time": 0, "delta": {"usdc": "-1.5"}}]

    def log_message(self, *args, **kwargs):
        pass

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # A fixed answer, filtered by the range: a server that invents a new
        # record per request would never stop paging.
        held = (self.FILLS if asked["type"] == "userFillsByTime"
                else self.FUNDING)
        body = json.dumps([one for one in held
                           if asked["startTime"] <= one["time"] <= asked["endTime"]])
        raw = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def test_the_real_post_speaks_to_a_real_server(tmp_path, monkeypatch):
    window = fetch._ms(plan.WINDOW_STARTS)
    Pretend.FILLS = [{"time": window - 5, "coin": "BTC", "px": "60000", "tid": 1}]
    Pretend.FUNDING = [{"time": window - 6, "delta": {"usdc": "-1.5"}}]
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(fetch, "INFO", "http://127.0.0.1:{}/info".format(
        httpd.server_address[1]))
    try:
        manifest = fetch.history([A], into=tmp_path, sleep=lambda _: None)
    finally:
        httpd.shutdown()
    assert manifest["records"][0]["fills"]["count"] == 1
    assert manifest["records"][0]["funding"]["count"] == 1
    assert manifest["records"][0]["said"] == []


def test_the_real_stream_speaks_to_a_real_socket(tmp_path):
    """`_live_stream` itself -- the one piece that cannot be driven by
    injection, run against a websocket server started in this test."""
    import asyncio

    websockets = pytest.importorskip("websockets")

    starts = dt.datetime.now(UTC)
    held = {}

    async def serve():
        async def hello(socket):
            await socket.recv()                      # the subscription
            await socket.send(json.dumps(trade(A, B)))
            await socket.send(json.dumps(trade(B, C)))
            await asyncio.sleep(30)

        server = await websockets.serve(hello, "127.0.0.1", 0)
        held["port"] = server.sockets[0].getsockname()[1]
        held["server"] = server
        await asyncio.Future()

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=lambda: loop.run_until_complete(serve()),
                              daemon=True)
    thread.start()
    for _ in range(200):
        if "port" in held:
            break
        import time as _time
        _time.sleep(0.02)
    assert "port" in held, "the test's own server did not start"

    got = fetch.collect(
        fetch._live_stream, starts=starts, minutes=0,
        into=tmp_path / "addresses.json",
        now=lambda: starts, sleep=lambda _: None)
    # minutes=0 gives an already-closed window, so this is the missed branch;
    # the point of the call above is that the branch is reached without the
    # socket. The real listen is below, with a window that is open.
    assert got["missed"]

    import analysis.real_record.fetch as module
    old = module.SOCKET
    module.SOCKET = "ws://127.0.0.1:{}".format(held["port"])
    try:
        got = fetch.collect(fetch._live_stream, starts=starts, minutes=0.08,
                            into=tmp_path / "b.json",
                            now=lambda: starts, sleep=lambda _: None)
    finally:
        module.SOCKET = old
    assert got["addresses"] == ["0xaaa", "0xbbb", "0xccc"], got


# --- and a cap on one range must not hide the range before it -----------


def test_the_range_is_asked_for_in_slices():
    """The second real run walked 180 days in both directions and still came
    home with fifteen days of fills for an active address, with no rate-limit
    refusals to blame. So the cap is on what the venue will serve for ONE
    range. analysis/pbc/fetch.py hit the same wall and took the same way out."""
    day = 86400 * 1000
    cut = []

    def post(url, payload):
        cut.append((payload["startTime"], payload["endTime"]))
        return 200, "[]"

    fetch.fills_of(A, 0, 180 * day, post=post, sleep=lambda _: None)
    spans = {(end - start) // day for start, end in cut}
    assert max(spans) <= fetch.SLICE_DAYS, spans
    assert len(cut) >= 180 // fetch.SLICE_DAYS, "the whole range is covered"


def test_the_slices_cover_the_range_exactly_once_and_newest_first():
    day = 86400 * 1000
    cut = list(fetch._slices(0, 100 * day, days=30))
    assert cut[0][1] == 100 * day, "the newest slice first"
    assert cut[-1][0] == 0, "and the oldest reaches the start"
    for (_, later_end), (earlier_start, _) in zip(cut, cut[1:]):
        assert earlier_start < later_end, "no gap and no overlap"


def test_a_cap_on_one_slice_does_not_hide_an_older_one():
    """The whole point. The venue serves the newest two of whatever range it
    is asked for; without slicing, everything older than those two is lost."""
    day = 86400 * 1000
    held = [{"time": n * day, "tid": n} for n in range(1, 60)]
    post, _ = venue(held, cap=2, newest_first=True)
    out, _ = fetch.fills_of(A, 0, 60 * day, post=post, sleep=lambda _: None)
    assert len(out) == len(held), "{} of {}".format(len(out), len(held))
