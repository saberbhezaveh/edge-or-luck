"""The bulk directory: its plan agrees with its document, the month is counted
the way the document says, persistence follows the rule, and nothing shaped like
an address is ever saved."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import pytest

from analysis.directory import bulk, bulk_plan as P, entries

duckdb = pytest.importorskip("duckdb")

DOC = (Path(__file__).resolve().parents[1] / P.DOC).read_text(encoding="utf-8")


def _flat(text):
    return re.sub(r"\s+", " ", text)


# ------------------------------------------------------- document agreement

def test_the_document_agrees_with_the_constants():
    d = _flat(DOC)
    assert "at least 50 fills" in d and P.FEWEST_FILLS == 50
    assert "more than 100,000 fills" in d and P.SET_ASIDE_ABOVE == 100_000
    assert "fewer than 30 wallets in A" in d and P.FEWEST_PASSERS == 30
    assert "first Saturday of each month at 14:00 UTC" in d
    assert P.CADENCE == "monthly, the first Saturday at 14:00 UTC"
    assert "70 GB for the backfill, 12 GB for a monthly run" in d
    assert "**90 GB**" in d                     # the amendment of 19 December
    assert P.BYTES_BUDGET_GB == {"backfill": 90, "monthly": 12}
    assert "20 wallets" in d and P.CHECK_WALLETS == 20
    assert "Fewer than 19 matching" in d and P.CHECK_MATCH_AT_LEAST == 19
    assert "at most 2,000 fills" in d and P.CHECK_MOST_FILLS == 2000
    assert "the first month is August 2025" in d and P.FIRST_MONTH == "2025-08"
    for column in P.COLUMNS:
        assert "`{}`".format(column) in d


def test_the_plan_never_touches_the_spread_or_the_variants():
    assert P.SPREAD == 0.0 and P.VARIANTS == 1


# ----------------------------------------------------------------- calendar

def test_months():
    assert bulk.last_complete_month(dt.date(2027, 1, 2)) == "2026-12"
    assert bulk.last_complete_month(dt.date(2026, 12, 19)) == "2026-11"
    assert bulk.months_through("2025-10") == ["2025-08", "2025-09", "2025-10"]
    assert bulk.months_through("2026-02")[-2:] == ["2026-01", "2026-02"]
    assert bulk.previous("2027-01") == "2026-12"
    assert len(bulk.days_of("2026-02")) == 28
    assert len(bulk.days_of("2025-08")) == 31


def test_the_first_saturday():
    assert bulk.is_first_saturday(dt.date(2027, 1, 2))
    assert not bulk.is_first_saturday(dt.date(2027, 1, 9))
    assert not bulk.is_first_saturday(dt.date(2027, 1, 3))      # a Sunday


def test_chunks_cover_every_pair_once():
    months = bulk.months_through("2026-11")
    chunks = bulk.chunks_for(months)
    pairs = []
    for c in chunks:
        part = bulk.months_through(c["last"], c["first"])
        pairs += list(zip(part, part[1:]))
    assert pairs == list(zip(months, months[1:]))
    assert len(months) == 16
    reads = sum(len(bulk.months_through(c["last"], c["first"])) for c in chunks)
    assert reads == 30                  # two months a run, one pair each
    assert len(chunks) == 15


# -------------------------------------------------------------- persistence

def test_persistence_rule():
    assert bulk.persistence(29, 10, 1000, 20)["reading"] == "too_few"
    assert bulk.persistence(200, 100, 5000, 100)["reading"] == "higher"
    assert bulk.persistence(200, 2, 5000, 1000)["reading"] == "lower"
    assert bulk.persistence(40, 1, 5000, 100)["reading"] == "no_difference"


def test_pair_counts_only_wallets_in_both_months():
    first = {"a": True, "b": True, "c": False, "d": False, "only1": True}
    second = {"a": True, "b": False, "c": True, "d": False, "only2": True}
    got = bulk.pair(first, second)
    assert (got["passers"], got["passers_again"]) == (2, 1)
    assert (got["others"], got["others_passed"]) == (2, 1)


def test_pooled_uses_disjoint_pairs_only():
    pairs = [dict(passers=100, passers_again=10, others=1000, others_passed=5),
             dict(passers=999, passers_again=999, others=999, others_passed=999),
             dict(passers=100, passers_again=20, others=1000, others_passed=7)]
    got = bulk.pooled(pairs)
    assert (got["passers"], got["passers_again"]) == (200, 30)
    assert (got["others"], got["others_passed"]) == (2000, 12)


# -------------------------------------------------------------------- data

def _address(n):
    return "0x" + hashlib.sha256(str(n).encode()).hexdigest()[:40]


def _write_days(folder: Path, month: str, wallets: dict):
    """One small Parquet file per day with the archive's columns. `wallets`
    maps an address to how many Open/Close pairs it makes in the month."""
    con = duckdb.connect()
    days = bulk.days_of(month)
    for day in days:
        rows = []
        for address, pairs in wallets.items():
            for k in range(pairs):
                if k % len(days) != day.day - 1:
                    continue
                t0 = dt.datetime.combine(day, dt.time(10, 0), dt.timezone.utc)
                for i, (direction, side) in enumerate(
                        (("Open Long", "buy"), ("Close Long", "sell"))):
                    rows.append((address, "BTC", 100.0 + (k % 7), 1.0, side,
                                 t0 + dt.timedelta(minutes=i + 2 * k % 50),
                                 direction, 0.01, False))
        rows.append((_address("noise"), "BTC", 1.0, 1.0, "buy",
                     dt.datetime.combine(day, dt.time(1), dt.timezone.utc),
                     "Settlement", 0.0, False))
        rows.append((_address("spot"), "@1", 1.0, 1.0, "buy",
                     dt.datetime.combine(day, dt.time(2), dt.timezone.utc),
                     "Buy", 0.0, False))
        folder.mkdir(parents=True, exist_ok=True)
        con.execute("CREATE OR REPLACE TABLE t (address VARCHAR, coin VARCHAR, "
                    "price DECIMAL(20,10), size DECIMAL(20,10), side VARCHAR, "
                    "timestamp TIMESTAMPTZ, direction VARCHAR, "
                    "fee DECIMAL(20,10), is_liquidation BOOLEAN)")
        con.executemany("INSERT INTO t VALUES (?,?,?,?,?,?,?,?,?)", rows)
        con.execute("COPY t TO '{}' (FORMAT parquet)".format(
            folder / "{}.parquet".format(day.isoformat())))


def _urls(folder: Path, month: str):
    return [str(folder / "{}.parquet".format(d.isoformat()))
            for d in bulk.days_of(month)]


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "SET_ASIDE_ABOVE", 1000)          # small, for speed
    wallets = {_address(i): 30 for i in range(5)}            # 60 fills each
    wallets[_address("thin")] = 10                           # 20 fills: below
    wallets[_address("big")] = 600                           # 1200: set aside
    folder = tmp_path / "arch"
    _write_days(folder, "2025-08", wallets)
    return folder, wallets


def test_a_month_is_counted_the_way_the_document_says(archive, tmp_path):
    folder, wallets = archive
    con = bulk.connect(remote=False)
    told = []

    def judge(raw):
        told.append(len(raw))
        return {"verdict": "proven" if len(told) % 2 else "not_proven",
                "stage": "cleared", "fills": len(raw), "trades": len(raw) // 2,
                "from": "2025-08-01", "to": "2025-08-31"}

    stats, verdicts = bulk.analyse_month(
        con, "2025-08", tmp_path / "work", urls=_urls(folder, "2025-08"),
        judge_one=judge)
    assert stats["status"] == "counted"
    assert stats["wallets_seen"] == 5 + 1 + 1
    assert stats["below_floor"] == 1
    assert stats["set_aside"] == 1
    assert stats["readable"] == 5 == len(told)
    assert stats["read_end_to_end"] == 5
    assert sum(stats["verdicts"].values()) == 5
    assert stats["not_perpetual_fills"] == 2 * 31       # Settlement + spot
    assert len(verdicts) == 5
    assert all(a.startswith("0x") for a in verdicts)    # kept in memory only
    assert set(told) == {60}


def test_the_real_pipeline_reads_the_archive_shape(archive, tmp_path):
    folder, _ = archive
    con = bulk.connect(remote=False)
    stats, verdicts = bulk.analyse_month(
        con, "2025-08", tmp_path / "w", urls=_urls(folder, "2025-08"))
    assert stats["status"] == "counted"
    assert stats["read_end_to_end"] + stats["not_read"] == stats["readable"] == 5
    assert set(stats["verdicts"]) <= {"proven", "not_proven"}


def test_a_month_with_a_missing_day_is_not_counted(archive, tmp_path):
    folder, _ = archive
    (folder / "2025-08-15.parquet").unlink()
    con = bulk.connect(remote=False)
    have, missing = bulk.present(con, bulk.days_of("2025-08"),
                                 lambda d: str(folder / "{}.parquet".format(
                                     d.isoformat())))
    assert len(missing) == 1 and len(have) == 30
    stats, verdicts = bulk.analyse_month(con, "2025-08", tmp_path / "w",
                                         urls=[])
    assert stats["status"] == "incomplete" and verdicts == {}


def test_bytes_come_from_the_footers(archive):
    folder, _ = archive
    con = bulk.connect(remote=False)
    got = bulk.bytes_to_read(con, _urls(folder, "2025-08"))
    assert got > 0


def test_two_months_give_a_pair(tmp_path):
    wallets = {_address(i): 30 for i in range(6)}
    folder = tmp_path / "arch"
    for m in ("2025-08", "2025-09"):
        _write_days(folder, m, wallets)
    con = bulk.connect(remote=False)
    got = bulk.chunk_of(
        ["2025-08", "2025-09"], con=con, workdir=tmp_path / "w",
        urls_for=lambda m: _urls(folder, m),
        judge_one=lambda raw: {"verdict": "proven", "stage": "cleared",
                               "fills": len(raw), "trades": 1,
                               "from": "2025-08-01", "to": "2025-08-02"})
    assert [m["month"] for m in got["months"]] == ["2025-08", "2025-09"]
    step = got["pairs"][0]
    assert step["first"] == "2025-08" and step["second"] == "2025-09"
    assert step["passers"] == 6 and step["passers_again"] == 6
    assert "0x" not in json.dumps(got)


# --------------------------------------------------------------- the check

def test_source_check_counts_matches_and_never_keeps_an_address(tmp_path):
    wallets = {_address(i): 30 for i in range(30)}
    folder = tmp_path / "arch"
    today = dt.date(2025, 9, 20)
    for m in ("2025-09",):
        _write_days(folder, m, wallets)

    def url(d):
        return str(folder / "{}.parquet".format(d.isoformat()))

    con = bulk.connect(remote=False)
    week = bulk.most_recent_week(con, today, url=url)
    assert len(week) == 7 and week[-1] == dt.date(2025, 9, 19)
    asked = []

    def ask(payload):
        asked.append(payload["user"])
        # the venue agrees with the archive for the first 19 wallets, not the
        # 20th
        n = len(asked)
        count = len(_perp_in_week(wallets, payload["user"], week)) \
            + (1 if n == 20 else 0)
        return [{"coin": "BTC", "dir": "Open Long", "time": 1}] * count

    got = bulk.source_check(con, ask, today, url=url)
    assert got["compared"] == 20 and got["matched"] == 19
    assert got["status"] == "agrees"
    assert "0x" not in json.dumps(got)


def _perp_in_week(wallets, address, week):
    pairs = wallets[address]
    return [1] * sum(2 for k in range(pairs)
                     if any(k % 30 == d.day - 1 for d in week))


# ------------------------------------------------------------------ results

def test_a_result_with_an_address_is_refused():
    with pytest.raises(entries.Refused):
        bulk.check({"months": [{"note": _address(1)}]})


def test_assemble_merges_overlapping_chunks():
    def month(m):
        return {"month": m, "status": "counted"}

    def step(a, b):
        return dict(bulk.persistence(100, 10, 1000, 10), first=a, second=b)

    one = {"months": [month("2025-08"), month("2025-09")],
           "pairs": [step("2025-08", "2025-09")]}
    two = {"months": [month("2025-09"), month("2025-10")],
           "pairs": [step("2025-09", "2025-10")]}
    got = bulk.assemble([two, one], {"matched": 20, "compared": 20,
                                     "status": "agrees"})
    assert [m["month"] for m in got["months"]] == ["2025-08", "2025-09",
                                                  "2025-10"]
    assert [p["first"] for p in got["pairs"]] == ["2025-08", "2025-09"]
    assert got["pooled"]["passers"] == 100       # only the first pair is disjoint
    assert got["source_check"]["status"] == "agrees"


def test_the_command_line_assembles_chunks(tmp_path):
    from analysis.directory import bulk_run
    one = {"months": [{"month": "2025-08", "status": "counted"},
                      {"month": "2025-09", "status": "counted"}],
           "pairs": [dict(bulk.persistence(50, 5, 500, 5), first="2025-08",
                          second="2025-09")]}
    (tmp_path / "chunk-2025-08.json").write_text(json.dumps(one))
    out = tmp_path / "out" / "backfill-2025-09.json"
    code = bulk_run.main(["assemble", str(tmp_path), "--out", str(out)])
    assert code == 0
    got = json.loads(out.read_text())
    assert [m["month"] for m in got["months"]] == ["2025-08", "2025-09"]
    assert got["source"] == P.SOURCE and "0x" not in out.read_text()


def test_the_workflow_agrees_with_the_document():
    flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "directory-bulk.yml").read_text(encoding="utf-8")
    assert 'cron: "0 14 * * 6"' in flow            # Saturdays at 14:00 UTC
    assert "-gt 7" in flow                         # ... the first one only
    assert "AWS_SECRET_ACCESS_KEY" in flow
    counting = flow.split("jobs:")[1].split("\n  say:")[0]
    assert "post" not in re.sub(r"[^a-z]+", " ", counting).split()
    # only the last job, after the counts are kept, says anything, and only
    # after a monthly run; it pulls before every push
    said = flow.split("\n  say:")[1]
    assert "publish_study hyperliquid-bulk" in said
    assert "(inputs.mode || 'monthly') == 'monthly'" in said
    assert said.count("git push") == said.count("git pull --rebase") == 2


# ----------------------------------------------------- the words and the page

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "bulk_sample.json"


def _sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_the_texts_fit_and_name_their_source():
    from analysis.directory import bulkstudy, posts, publish_study
    said = bulkstudy.texts(_sample())
    title, body = said["devto"]
    jobs = {"bluesky": (said["bluesky"], posts.BLUESKY_LIMIT, len),
            "mastodon": (said["mastodon"], posts.MASTODON_LIMIT,
                         posts.mastodon_length),
            "telegram": (said["telegram"], posts.TELEGRAM_LIMIT, len),
            "devto": (body, posts.DEVTO_LIMIT, len)}
    for name, (text, limit, length) in jobs.items():
        assert publish_study.sane(text, limit, length, bulkstudy.MARKER) == [], name
        assert "without funding" in text.lower() or "no funding" in text.lower() \
            or "funding" in text.lower(), name
        assert "0x" not in text


def test_the_numbers_in_the_texts_are_the_runs_own():
    from analysis.directory import bulkstudy
    said = bulkstudy.texts(_sample())
    f = said["facts"]
    assert f["read"] == 72370 + 71183 and f["passed"] == 3160 + 1949
    assert f["share"] == "3.6%"
    for text in (said["telegram"], said["devto"][1]):
        assert "143,553" in text and "5,109" in text
        assert "2,001" in text and "207" in text and "33,188" in text
    assert "10.3%" in said["bluesky"] and "2.6%" in said["bluesky"]


def test_the_sentence_follows_the_reading():
    from analysis.directory import bulkstudy
    for reading, words in (("higher", "more often than the rest"),
                           ("lower", "less often than the rest"),
                           ("no_difference", "cannot tell from chance")):
        r = _sample()
        r["pooled"]["reading"] = reading
        assert words in bulkstudy.texts(r)["telegram"]
    r = _sample()
    r["pooled"] = {"passers": 12, "passers_again": 3, "others": 900,
                   "others_passed": 20, "reading": "too_few"}
    said = bulkstudy.texts(r)
    assert "Too few" in said["telegram"] and "Too few" in said["bluesky"]


def test_a_result_that_does_not_add_up_says_nothing():
    from analysis.directory import bulkstudy
    r = _sample()
    r["months"][0]["verdicts"]["proven"] += 1
    with pytest.raises(bulkstudy.Inconsistent):
        bulkstudy.texts(r)
    r = _sample()
    r["source_check"]["status"] = "disagrees"
    with pytest.raises(bulkstudy.Inconsistent):
        bulkstudy.texts(r)


def test_nothing_is_shown_until_the_owner_releases_it(tmp_path):
    from analysis.directory import bulkstudy
    (tmp_path / "backfill-2026-11.json").write_text(SAMPLE.read_text())
    assert bulkstudy.load(folder=tmp_path) is None
    (tmp_path / "released.json").write_text(
        json.dumps({"backfill": ["backfill-2026-11.json"]}))
    assert bulkstudy.load(folder=tmp_path)["source"] == "hyperliquid_bulk"
    # the repository has released the first backfill, and only that one
    assert bulkstudy.released() == ["backfill-2026-11.json"]


def test_the_page_has_every_month_and_no_address():
    from analysis.directory import bulkstudy
    page = bulkstudy.page(_sample())
    assert "October 2026" in page and "November 2026" in page
    assert "pre-registration" in page and "Hydromancer" in page
    assert not entries.ADDRESS.search(page)


def test_the_study_is_wired_to_the_posting_command_and_the_workflow():
    from analysis.directory import bulkstudy, publish_study
    assert publish_study.STUDIES["hyperliquid-bulk"] is bulkstudy
    flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "post-study.yml").read_text(encoding="utf-8")
    assert "hyperliquid-bulk" in flow


def _with_a_month(tmp_path):
    """The sample's folder plus one monthly file (invented counts; only the
    shape and the wording are tested)."""
    import copy
    src = Path(__file__).resolve().parents[1] / "data" / "directory" / "bulk"
    base = _sample()
    (tmp_path / "backfill-2026-11.json").write_text(json.dumps(base))
    (tmp_path / "released.json").write_text(
        json.dumps({"backfill": ["backfill-2026-11.json"]}))
    month = copy.deepcopy(base["months"][-2:])
    month[0]["month"], month[1]["month"] = (
        base["months"][-1]["month"],
        "{}-{:02d}".format(int(base["months"][-1]["month"][:4]) + 1, 1)
        if base["months"][-1]["month"].endswith("12") else
        "{}-{:02d}".format(base["months"][-1]["month"][:4],
                           int(base["months"][-1]["month"][5:]) + 1))
    step = copy.deepcopy(base["pairs"][-1])
    step["first"], step["second"] = month[0]["month"], month[1]["month"]
    (tmp_path / "monthly-next.json").write_text(json.dumps({
        "source": base["source"], "credit": base["credit"], "months": month,
        "pairs": [step], "pooled": {}, "spread": base["spread"],
        "variants": base["variants"], "source_check": base["source_check"]}))
    return tmp_path, month[1]["month"]


def test_a_monthly_file_after_the_first_backfill_becomes_an_edition(tmp_path):
    from analysis.directory import bulkstudy, posts
    folder, last = _with_a_month(tmp_path)
    assert bulkstudy.monthly_files(folder) == ["monthly-next.json"]
    [edition] = bulkstudy.editions(folder)
    assert edition.ID == "study-hyperliquid-bulk-" + last
    said = edition.texts()
    assert "one more month" in said["bluesky"].lower()
    for name, limit, length in (
            ("bluesky", posts.BLUESKY_LIMIT, len),
            ("mastodon", posts.MASTODON_LIMIT, posts.mastodon_length),
            ("telegram", posts.TELEGRAM_LIMIT, len)):
        assert length(said[name]) <= limit, name
        assert "Hydromancer" in said[name] or name == "bluesky"
    assert bulkstudy.VARIATION in said["telegram"]
    assert said["devto"][0] != bulkstudy.texts(bulkstudy.load(folder=folder))[
        "devto"][0]
    # the running result has one more month than the first edition
    assert (len(edition.result["months"])
            == len(bulkstudy.load(folder=folder)["months"]) + 1)
    assert bulkstudy.latest(folder) is edition.result or \
        bulkstudy.latest(folder) == edition.result


def test_nothing_after_the_backfill_is_said_before_it_is_released(tmp_path):
    from analysis.directory import bulkstudy
    folder, _ = _with_a_month(tmp_path)
    (folder / "released.json").unlink()
    assert bulkstudy.monthly_files(folder) == []
    assert bulkstudy.editions(folder) == []


def test_a_month_already_in_the_backfill_is_not_an_edition(tmp_path):
    from analysis.directory import bulkstudy
    folder, _ = _with_a_month(tmp_path)
    old = json.loads((folder / "monthly-next.json").read_text())
    old["months"][-1]["month"] = _sample()["months"][-1]["month"]
    (folder / "monthly-next.json").write_text(json.dumps(old))
    assert bulkstudy.monthly_files(folder) == []


def test_an_edition_draws_its_own_charts(tmp_path):
    from analysis.directory import bulkstudy, charts
    (tmp_path / "data").mkdir()
    folder, last = _with_a_month(tmp_path / "data")
    [edition] = bulkstudy.editions(folder)
    made = edition.make_charts(tmp_path / "charts")
    for one in made.values():
        charts.check_image(one)
        assert one.parent.name == edition.ID
    [(name, data, alt)] = edition.images(base=tmp_path / "charts")[:1]
    assert data.startswith(b"\x89PNG") and alt
    assert edition.cover_url().endswith(edition.ID + "/monthly.png")
