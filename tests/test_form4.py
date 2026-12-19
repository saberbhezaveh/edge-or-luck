"""The Form 4 study: the document and the constants agree, a synthetic quarter
turns into the right records, and nothing identifying leaves the module."""
import datetime as dt
import io
import json
import zipfile
from pathlib import Path

from analysis.directory import form4, form4_plan as plan

DOC = Path(__file__).resolve().parents[1] / "docs" / "preregistration-form4-study.md"


def said():
    return " ".join(DOC.read_text(encoding="utf-8").split())


def test_the_document_agrees_with_the_constants():
    text = said()
    assert "before any line of the code it describes" in text
    assert "at least 10 closed round trips" in text and plan.FEWEST_TRIPS == 10
    assert "the twelve newest quarterly files" in text and plan.QUARTERS == 12
    assert "a spread of one cent" in text and plan.SPREAD_CENTS == 1.0
    assert "filings of form **4** only" in text and plan.FORM == "4"
    assert plan.CODES == ("P", "S")
    assert "no faster than one request a second" in text
    assert plan.PAUSE_SECONDS == 1.0


def quarter(people):
    """A zip like the SEC's. people: {cik: [(issuer, code, shares, price, date)]}"""
    sub, own, tr = ["ACCESSION_NUMBER\tISSUERCIK\tDOCUMENT_TYPE"], [
        "ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNERNAME\tRPTOWNER_STREET1"], [
        "ACCESSION_NUMBER\tTRANS_CODE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\t"
        "TRANS_DATE\tSECURITY_TITLE"]
    n = 0
    for cik, rows in people.items():
        for issuer, code, shares, price, when in rows:
            n += 1
            a = "A{}".format(n)
            sub.append("{}\t{}\t4".format(a, issuer))
            own.append("{}\t{}\tJane Q Example\t1 Secret Street".format(a, cik))
            tr.append("{}\t{}\t{}\t{}\t{}\tCommon".format(
                a, code, shares, price, when))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("SUBMISSION.tsv", "\n".join(sub) + "\n")
        z.writestr("REPORTINGOWNER.tsv", "\n".join(own) + "\n")
        z.writestr("NONDERIV_TRANS.tsv", "\n".join(tr) + "\n")
    return buf.getvalue()


def busy_person(trips):
    rows = []
    d = dt.date(2024, 1, 2)
    for i in range(trips):
        buy = d + dt.timedelta(days=7 * i)
        rows.append(("1", "P", 100, 20 + (i % 3), buy.strftime("%d-%b-%Y").upper()))
        rows.append(("1", "S", 100, 21 + (i % 4),
                     (buy + dt.timedelta(days=3)).strftime("%d-%b-%Y").upper()))
    return rows


def test_a_quarter_becomes_fills_and_closed_round_trips():
    data = quarter({"9": busy_person(12)})
    rows = list(form4.rows_of(data))
    assert len(rows) == 24
    fills = form4.fills_of([r for r in rows])
    closed, left_open, _ = form4.pair(fills, form4.FIFO)
    assert len(closed) == 12 and left_open == 0


def test_only_form_4_purchases_and_sales_with_a_price_count():
    people = {"9": [("1", "P", 100, 20, "02-JAN-2024"),
                    ("1", "A", 100, 20, "03-JAN-2024"),       # a grant
                    ("1", "S", 100, 0, "04-JAN-2024"),        # no price
                    ("1", "S", 100, 25, "05-JAN-2024")]}
    got = [r[3] for r in form4.rows_of(quarter(people))]
    assert got == ["P", "S"]


def test_the_study_counts_pools_and_judges_the_population():
    big, small = busy_person(12), busy_person(3)
    data = quarter({"7": big, "8": small})
    seen = []

    def fake_judge(fills):
        seen.append(len(fills))
        return {"trips": 12, "span_days": 80, "verdict": "not_proven",
                "stage": "too_little_data", "left_open_too_much": False}
    got = form4.study(lambda y, q: data if (y, q) == (2026, 3) else None,
                      today=dt.date(2026, 12, 19), judge_one=fake_judge)
    assert got["population"] == 1 and seen == [24]
    assert got["pools"]["10"] == 1 and got["persons_with_open_market_fills"] == 2
    assert got["stages"] == {"too_little_data": 1}
    assert got["quarters"] == ["2026q3"]


def test_nothing_identifying_is_in_the_output():
    data = quarter({"123456789": busy_person(12)})
    got = form4.study(lambda y, q: data if (y, q) == (2026, 3) else None,
                      today=dt.date(2026, 12, 19))
    blob = json.dumps(got)
    for secret in ("Jane", "Secret Street", "123456789", "Common"):
        assert secret not in blob


def test_the_real_inspection_reads_a_synthetic_record():
    rows = list(form4.rows_of(quarter({"9": busy_person(40)})))
    told = form4.judge(form4.fills_of(rows))
    assert told["trips"] == 40 and told["stage"]
    assert "address" not in json.dumps(told)


def test_the_workflow_is_the_documents():
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows"
            / "form4-study.yml").read_text(encoding="utf-8")
    assert "SEC_USER_AGENT" in text and "analysis.directory.form4" in text
    assert "workflow_dispatch" in text and "schedule" not in text
