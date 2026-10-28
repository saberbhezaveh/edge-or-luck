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


def pages(*answers):
    answers = list(answers)
    asked = []

    def post(url, payload):
        asked.append(payload)
        return 200, json.dumps(answers.pop(0) if answers else [])

    return post, asked


def test_fills_are_paged_until_the_venue_runs_out():
    post, asked = pages([{"time": 10}, {"time": 20}], [{"time": 30}], [])
    out, said = fetch.fills_of(A, 0, 99, post=post, sleep=lambda _: None)
    assert [one["time"] for one in out] == [10, 20, 30]
    assert said == []
    assert [one["startTime"] for one in asked] == [0, 21, 31], (
        "each page starts after the last fill of the one before")


def test_paging_never_walks_backwards():
    """A page whose last fill is older than where we started is not a next
    page, and following it would be a loop. Caught by a test that used fake
    timestamps against a real window -- the guard fired, correctly."""
    post, asked = pages([{"time": 10}], [{"time": 20}])
    out, said = fetch.fills_of(A, INSIDE, INSIDE + 99, post=post,
                               sleep=lambda _: None)
    assert len(asked) == 1 and len(out) == 1


def test_paging_stops_rather_than_looping_when_the_time_field_is_unreadable():
    """The venue's field names were never established from a source we could
    read. A reader that guessed here would spin for ever."""
    post, _ = pages([{"notime": 1}], [{"notime": 2}])
    out, said = fetch.fills_of(A, 0, 99, post=post, sleep=lambda _: None)
    assert len(out) == 1
    assert "no readable time field" in " ".join(said)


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
    post, _ = pages([{"time": INSIDE, "px": "60000", "oddly": "named"}], [],
                    [{"time": INSIDE + 1, "delta": {"usdc": "-1"}}])
    manifest = fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)

    raw = json.loads((tmp_path / "0xAAA.json").read_text())
    assert raw["fills"][0]["oddly"] == "named", "stored as it arrived"
    one = manifest["records"][0]
    assert one["fills"] == 1 and one["funding"] == 1
    assert len(one["sha256"]) == 64
    assert one["sha256"] == fetch._digest(raw)
    assert manifest["from_commit"] == plan.FROM_COMMIT


def test_a_record_that_came_back_short_because_we_were_refused_says_so(tmp_path):
    def post(url, payload):
        return 503, "busy"

    manifest = fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)
    one = manifest["records"][0]
    assert one["fills"] == 0
    assert "503" in " ".join(one["said"]), (
        "a record that is short because we were refused is not a short record")


def test_the_history_window_is_the_pre_registered_one(tmp_path):
    asked = []

    def post(url, payload):
        asked.append(payload)
        return 200, "[]"

    fetch.history([A], into=tmp_path, post=post, sleep=lambda _: None)
    span = (asked[0]["endTime"] - asked[0]["startTime"]) / 1000 / 86400
    assert span == pytest.approx(plan.HISTORY_DAYS, abs=0.01)


# --- and the two real transports, against servers started here ----------


class Pretend(BaseHTTPRequestHandler):
    """Enough of the info endpoint to drive `_post` over a real socket."""

    served = False

    def log_message(self, *args, **kwargs):
        pass

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if asked["type"] == "userFillsByTime" and not self.served:
            Pretend.served = True
            body = json.dumps([{"time": asked["startTime"] + 5,
                                "coin": "BTC", "px": "60000"}])
        elif asked["type"] == "userFunding":
            body = json.dumps([{"time": asked["startTime"] + 6,
                                "delta": {"usdc": "-1.5"}}])
        else:
            body = "[]"
        raw = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def test_the_real_post_speaks_to_a_real_server(tmp_path, monkeypatch):
    Pretend.served = False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(fetch, "INFO", "http://127.0.0.1:{}/info".format(
        httpd.server_address[1]))
    try:
        manifest = fetch.history([A], into=tmp_path, sleep=lambda _: None)
    finally:
        httpd.shutdown()
    assert manifest["records"][0]["fills"] == 1
    assert manifest["records"][0]["funding"] == 1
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
