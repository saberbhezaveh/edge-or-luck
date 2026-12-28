import xml.dom.minidom

from analysis.directory import feed


def _held():
    said = lambda t, when: {"telegram": {"id": "1", "posted_at": when, "text": t}}
    return {"runs": {
        "cpost-claims-2027-01-02": said("FORECAST \u00b7 US jobless claims \u00b7 week ending Sat 2 Jan\n\nOur chance of higher: 91%\n"
                                        "Sources and full analysis: https://qoirot.com/claims/claims-2027-01-02.html\nNot advice.",
                                        "2026-12-28T06:59:18+00:00"),
        "study-gas-storage": said("Can a simple model tell? \nMore: https://qoirot.com/studies/gas-storage.html",
                                  "2026-12-27T08:00:00+00:00"),
        "fpost-football-en1-x": said("FORECAST football https://qoirot.com/football/x.html", "2026-12-28T07:00:00+00:00"),
        "watch-hyperliquid-20261227T1846": said("watch https://qoirot.com/w.html", "2026-12-27T18:46:00+00:00"),
        "opost-oil-2027-01-08": {"telegram": {"attempts": 1, "detail": "status 503"}},
    }}


def test_only_the_forecasts_section_goes_in_newest_first():
    got = feed.items(_held())
    assert [i["id"] for i in got] == ["cpost-claims-2027-01-02", "study-gas-storage"]
    assert got[0]["link"] == "https://qoirot.com/claims/claims-2027-01-02.html"
    assert "qoirot.com" not in got[0]["text"] and "Our chance of higher: 91%" in got[0]["text"]


def test_the_feed_is_well_formed_rss_with_escaped_text(tmp_path):
    held = _held()
    held["runs"]["study-gas-storage"]["telegram"]["text"] = "A & B <tag>\nhttps://qoirot.com/studies/gas-storage.html"
    path = feed.write(tmp_path, held)
    doc = xml.dom.minidom.parseString(path.read_text(encoding="utf-8"))
    assert doc.getElementsByTagName("rss")[0].getAttribute("version") == "2.0"
    assert len(doc.getElementsByTagName("item")) == 2
    assert "&amp;" in path.read_text() and "<tag>" not in path.read_text()


def test_an_empty_feed_is_still_valid(tmp_path):
    xml.dom.minidom.parseString(feed.xml({"runs": {}}))
