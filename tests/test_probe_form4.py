"""The Form 4 probe refuses to run without a contact, and reads the SEC's files."""
import io
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import probe_form4 as probe  # noqa: E402


def test_it_refuses_without_a_contact(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(SystemExit):
        probe.agent()
    monkeypatch.setenv("SEC_USER_AGENT", "no contact here")
    with pytest.raises(SystemExit):
        probe.agent()


def test_it_reads_a_tab_file_and_a_date():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("NONDERIV_TRANS.tsv", "A\tB\n1\t2\n")
    rows = list(probe.table(zipfile.ZipFile(buf), "NONDERIV_TRANS"))
    assert rows == [{"A": "1", "B": "2"}]
    assert str(probe.day("01-JAN-2026")) == "2026-01-01"
    assert probe.day("nonsense") is None
