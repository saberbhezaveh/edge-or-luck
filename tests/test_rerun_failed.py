import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

FLOW = Path(".github/workflows/rerun-failed.yml")
EVERY = ("series", "claims", "oil", "gasoline", "weekly", "studies-saturday", "announce", "announce-rss", "directory",
         "directory-hip3", "directory-polymarket", "directory-bulk", "calibration", "calibration-topics", "football",
         "football-check")


def test_it_watches_every_scheduled_workflow_and_each_can_be_started_by_hand():
    y = yaml.safe_load(FLOW.read_text())
    names = (y.get("on") or y.get(True))["workflow_run"]["workflows"]
    assert sorted(names) == sorted(EVERY)
    for f in EVERY:
        flow = Path(".github/workflows/%s.yml" % f).read_text()
        assert yaml.safe_load(flow)["name"] == f and "workflow_dispatch" in flow, f
    assert y["permissions"]["actions"] == "write"
    run = y["jobs"]["again"]["steps"][0]["run"]
    assert "gh workflow run" in run and "gh run rerun" not in run            # a fresh run, never the old commit


def _decide(runs, me):
    run = yaml.safe_load(FLOW.read_text())["jobs"]["again"]["steps"][0]["run"]
    program = re.search(r"jq -r --argjson me .*? '\n(.*?)\n\s*end'", run, re.S).group(1) + "\n end"
    out = subprocess.run(["jq", "-r", "--argjson", "me", str(me), "--argjson", "most", "10", program],
                         input=json.dumps(runs), capture_output=True, text=True, check=True)
    return out.stdout.strip()


def _r(i, conclusion, status="completed"):
    return {"databaseId": i, "status": status, "conclusion": conclusion}


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq is not installed here")
def test_only_the_newest_failed_run_starts_a_fresh_one_and_ten_failures_stop_it():
    assert _decide([_r(5, "failure"), _r(4, "success")], 5) == "again"
    assert _decide([_r(6, None, "in_progress"), _r(5, "failure")], 5) == "stop"        # a newer run is going
    assert _decide([_r(6, "success"), _r(5, "failure")], 5) == "stop"                  # already fine
    assert _decide([_r(6, "failure"), _r(5, "failure")], 5) == "stop"                  # the newer one decides
    ten = [_r(20 - i, "failure") for i in range(10)] + [_r(1, "success")]
    assert _decide(ten, 20) == "stop"
    nine = [_r(20 - i, "failure") for i in range(9)] + [_r(1, "success")]
    assert _decide(nine, 20) == "again"
