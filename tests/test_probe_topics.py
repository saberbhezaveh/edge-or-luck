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
