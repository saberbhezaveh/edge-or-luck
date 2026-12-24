import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "probe_topics", ROOT / "scripts" / "probe_topics.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_labels_come_from_category_and_event_tags_in_lower_case():
    m = {"category": "Politics", "question": "never printed",
         "events": [{"tags": [{"label": "US Election"}, {"label": "politics"}]}]}
    assert probe.labels(m) == {"politics", "us election"}
    assert probe.labels({}) == set()
    assert probe.labels({"events": [None, {"tags": None}]}) == set()


def test_the_summary_has_counts_and_labels_only():
    out = probe.summarize([
        {"category": "Sports", "question": "q1", "id": "1"},
        {"events": [{"tags": [{"label": "Crypto"}]}], "slug": "s"},
        {}])
    assert out["markets"] == 3 and out["with_category"] == 1
    assert out["with_event_tags"] == 1 and out["with_any_label"] == 2
    assert dict(out["labels"]) == {"sports": 1, "crypto": 1}
    flat = str(out)
    assert "q1" not in flat and "slug" not in flat


def test_the_workflow_is_by_hand_and_stores_nothing():
    flow = (ROOT / ".github" / "workflows" / "probe-topics.yml").read_text(
        encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow
    assert "contents: read" in flow and "git push" not in flow


def test_the_script_can_import_the_repository_when_run_by_path(tmp_path):
    import subprocess, sys
    code = ("import runpy,sys;sys.argv=['x'];"
            "m=runpy.run_path(r'%s',run_name='probe');"
            "import analysis.pbc.fetch;print('IMPORT_OK')"
            % (ROOT / "scripts" / "probe_topics.py"))
    out = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path),
                         capture_output=True, text=True, timeout=60)
    assert "IMPORT_OK" in out.stdout, out.stderr[-400:]


def test_events_are_summarised_by_their_tag_labels_only():
    out = probe.summarize_events([
        {"title": "never printed", "tags": [{"label": "Politics"}],
         "markets": [{"id": "1"}]},
        {"tags": [], "markets": []}])
    assert out["events"] == 2 and out["with_tags"] == 1
    assert out["with_markets_inside"] == 1
    assert dict(out["labels"]) == {"politics": 1}
    assert "never printed" not in str(out)


def test_counted_markets_are_tallied_by_event_topic_words_only():
    good = {"id": "1", "umaResolutionStatus": "resolved",
            "outcomes": '["Yes","No"]', "outcomePrices": '["1","0"]',
            "events": [{"id": 7}], "question": "never printed"}
    other = dict(good, id="2")
    skipped = dict(good, id="3", negRisk=True)
    out = probe.by_label(
        [good, other, skipped, dict(good, id="4", events=[])],
        lambda i: {"title": "never", "tags": [{"label": "Politics"}]})
    assert out["counted_markets"] == 3 and out["without_event"] == 1
    assert out["events_read"] == 1
    assert dict(out["labels"]) == {"politics": 2}
    assert "never" not in str(out)
