"""The third source: the document and constants agree, the five busiest
markets are chosen by the venue's own number, and a run is held."""
import datetime as dt
import json
from pathlib import Path

from analysis.directory import entries, hip3, hip3_plan as plan, run, words

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "preregistration-directory-hip3.md"
WHEN = dt.datetime(2026, 12, 25, 0, 0, 0)


def said():
    return " ".join(DOC.read_text(encoding="utf-8").split())


def test_the_document_agrees_with_the_constants():
    text = said()
    assert "before any line of the code it describes" in text
    assert plan.SOURCE == "hip3" and plan.MARKETS == 5
    assert "the five with the largest trailing 24-hour traded value" in text
    assert plan.CADENCE == "weekly, Fridays at 14:00 UTC"
    assert "Fridays at 14:00 UTC" in text
    assert "The first 25 distinct addresses" in text


def fake_ask(payload, **how):
    if payload["type"] == "perpDexs":
        return [None, {"name": "xyz"}, {"name": "io"}], []
    dex = payload["dex"]
    universe = {"xyz": [("xyz:ANT", 900), ("xyz:SP500", 300), ("xyz:ZERO", 0)],
                "io": [("io:NVDA", 500), ("io:MU", 5), ("io:OAI", 40),
                       ("io:ANTH", 600)]}[dex]
    return ([{"universe": [{"name": n} for n, _ in universe]},
             [{"dayNtlVlm": str(v)} for _, v in universe]]), []


def test_the_busiest_markets_are_the_venues_own_largest_numbers():
    got = hip3.busiest(ask=fake_ask)
    assert got == ["xyz:ANT", "io:ANTH", "io:NVDA", "xyz:SP500", "io:OAI"]
    assert "xyz:ZERO" not in got


def stream_of(addresses):
    def stream(url, subscription, until):
        assert isinstance(subscription, list) and len(subscription) == 5
        yield {"channel": "trades", "data": [{"users": addresses}]}
    return stream


def test_a_run_listens_to_all_five_and_is_held(tmp_path, monkeypatch):
    monkeypatch.setattr(hip3, "busiest", lambda how=None, **k: [
        "xyz:ANT", "io:ANTH", "io:NVDA", "xyz:SP500", "io:OAI"])
    seen = {}

    def fake_history(addresses, **kw):
        seen["n"] = len(list(addresses))
        return {"records": []}
    monkeypatch.setattr(run.fetch, "history", fake_history)
    entry = run.run_source(
        "hip3", WHEN, tmp_path, stream=stream_of(["0x" + "11" * 20]),
        now=lambda: WHEN, sleep=lambda s: None)
    assert entry["source"] == "hip3" and entry["id"].startswith("hip3-")
    assert entry["coin"] == "xyz:ANT, io:ANTH, io:NVDA, xyz:SP500, io:OAI"
    assert entry["status"] in (entries.HELD, entries.TOO_FEW)
    assert "0x" + "11" * 20 not in json.dumps(entry)
    entries.check(entry)


def test_nothing_eligible_is_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(hip3, "busiest", lambda how=None, **k: [])
    entry = run.run_source("hip3", WHEN, tmp_path, stream=None,
                           now=lambda: WHEN, sleep=lambda s: None)
    assert entry["status"] == entries.NOT_RUN


def test_the_third_source_is_told_in_its_own_words():
    from analysis.directory import voices
    entry = {"id": "hip3-20261225T0000", "source": "hip3", "status": "published",
             "opened_at": "2026-12-25T00:00:00+00:00", "window_minutes": 10,
             "coin": "xyz:ANT, io:ANTH", "taken": 25, "usable": 12,
             "dropped_thin": 13, "read_end_to_end": 12, "history_days": 180,
             "verdicts": {"not_proven": 11, "proven": 1},
             "stages": {"too_little_data": 5, "below_bar": 6, "cleared": 1},
             "spread": 0.0, "variants": 1, "said": []}
    blob = json.dumps(voices.all_texts(entry, [entry], []))
    assert "builder-deployed" in blob and "Polymarket" not in blob
    assert "preregistration-directory-hip3.md" in blob
    assert words.SOURCES["hip3"]["first_look"] is False


def test_the_friday_workflow_is_the_documents():
    text = (ROOT / ".github" / "workflows" / "directory-hip3.yml").read_text(
        encoding="utf-8")
    assert 'cron: "19 14-18 * * 5"' in text
    assert "--source hip3 --no-post" in text
    assert "group: directory" in text and "HIP3_POST" in text
    # its own watch list since the 21 December amendment (sealed, private)
    assert "DIRECTORY_KEY" in text and "PRIVATE_REPO_TOKEN" in text
