from datetime import date
from pathlib import Path

from analysis.directory import study_queue as Q


def _held(said=()):
    return {"runs": {"study-econ-direction": {"telegram": {"id": "1"}}} if "econ" in said else {}}


def test_the_queue_file_is_read_and_comments_are_skipped(tmp_path):
    p = tmp_path / "q.txt"
    p.write_text("# a comment\n\ngas-storage\n  econ-direction  \n")
    assert Q.names(p) == ["gas-storage", "econ-direction"]
    assert Q.names(tmp_path / "none.txt") == []


def test_the_first_not_said_is_next(tmp_path):
    p = tmp_path / "q.txt"
    p.write_text("econ-direction\ngas-storage\n")
    assert Q.next_one(_held(), p) == "econ-direction"
    assert Q.next_one(_held(("econ",)), p) == "gas-storage"


def test_only_on_saturdays(tmp_path, capsys):
    p = tmp_path / "q.txt"
    p.write_text("gas-storage\n")
    assert Q.main(today=date(2027, 1, 5), path=p) == 0          # a Tuesday
    assert "not one" in capsys.readouterr().out


def test_the_real_queue_names_real_studies_and_the_workflows_wait_for_saturday():
    from analysis.directory import publish_study
    assert all(n in publish_study.STUDIES for n in Q.names())
    for f in ("claims", "oil"):
        text = Path(".github/workflows/%s.yml" % f).read_text()
        assert 'date -u +%u' in text and "posts wait for Saturday" in text
    text = Path(".github/workflows/studies-saturday.yml").read_text()
    assert '"0 16 * * 6"' in text and "study_queue" in text



def test_the_posting_step_is_valid_and_waits_for_saturday_even_when_run_by_hand():
    import yaml
    for f in ("claims", "oil", "gasoline"):
        y = yaml.safe_load(Path(".github/workflows/%s.yml" % f).read_text())
        step = [s for s in y["jobs"]["run"]["steps"] if s.get("name", "").startswith("Say the")][0]["run"]
        assert 'date -u +%u)" = "6"' in step and "${" not in step.replace("$(", "")
        assert "workflow_dispatch" not in step and ("SAY_NOW" not in step or f == "gasoline")
