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


def test_the_real_queue_names_real_studies_and_the_workflows_exist():
    from analysis.directory import publish_study
    assert all(n in publish_study.STUDIES for n in Q.names())
    text = Path(".github/workflows/studies-saturday.yml").read_text()
    assert '"55 14-18 * * 6"' in text and "study_queue" in text


def test_the_posting_step_is_valid_runs_daily_and_the_code_waits_for_saturday():
    import yaml
    for f in ("claims", "oil", "gasoline"):
        y = yaml.safe_load(Path(".github/workflows/%s.yml" % f).read_text())
        step = [s for s in y["jobs"]["run"]["steps"] if s.get("name", "").startswith("Say the")][0]["run"]
        assert step.strip() == "python -m analysis.directory.%s_post" % f
        assert [s for s in y["jobs"]["run"]["steps"] if s.get("name", "").startswith("Check that every post")]


def test_a_second_saturday_run_finishes_todays_study_and_never_starts_the_next(tmp_path):
    p = tmp_path / "q.txt"
    p.write_text("econ-direction\ngas-storage\n")
    held = {"runs": {"study-econ-direction": {"telegram": {"id": "1", "posted_at": "2027-01-02T16:05:00+00:00"}}}}
    assert Q.todays(held, date(2027, 1, 2), p) == "econ-direction"
    assert Q.todays(held, date(2027, 1, 9), p) is None
    assert Q.next_one(held, p) == "gas-storage"          # only a later Saturday starts it


def test_every_posting_workflow_runs_every_hour_of_the_morning_because_github_is_late_or_drops_runs():
    import yaml
    for f in ("claims", "oil", "gasoline", "weekly", "studies-saturday", "series"):
        y = yaml.safe_load(Path(".github/workflows/%s.yml" % f).read_text())
        crons = [c["cron"] for c in (y.get("on") or y.get(True))["schedule"]]
        assert len(crons) == len(set(crons)) and crons[0].split()[1] == "14-18", (f, crons)     # 8:00 to 12:59 in Houston
        assert not crons[0].startswith("0 "), f                  # never on the hour, when GitHub is busiest


def test_a_push_that_github_refuses_for_a_moment_is_tried_again_in_every_posting_workflow():
    import yaml
    for f in ("series", "claims", "oil", "gasoline", "weekly", "studies-saturday", "announce", "announce-rss"):
        text = Path(".github/workflows/%s.yml" % f).read_text()
        yaml.safe_load(text)
        for line in text.splitlines():
            if "git push" in line:
                assert line.count("git push") == 3 and "sleep 20" in line and "sleep 60" in line, (f, line)


def test_a_failed_posting_workflow_is_run_again_by_itself_up_to_three_attempts():
    import yaml
    y = yaml.safe_load(Path(".github/workflows/rerun-failed.yml").read_text())
    on = y.get("on") or y.get(True)
    names = on["workflow_run"]["workflows"]
    for f in ("series", "claims", "oil", "gasoline", "weekly", "studies-saturday", "announce", "announce-rss"):
        assert f in names
        assert yaml.safe_load(Path(".github/workflows/%s.yml" % f).read_text())["name"] == f
    job = y["jobs"]["again"]
    assert "run_attempt < 10" in job["if"] and "'failure'" in job["if"]
    assert y["permissions"]["actions"] == "write"
