from datetime import date
from pathlib import Path

from analysis.directory import claims_post, gasoline_post, oil_post, post_health as H

OK = {"id": "1", "url": "u"}


def test_a_post_that_gave_up_on_a_platform_is_a_problem():
    held = {"runs": {
        "gpost-gasoline-2027-01-08": {"telegram": OK, "mastodon": OK, "bluesky": OK},
        "diesel-post-diesel-2027-01-08": {"telegram": {"attempts": 3, "detail": "URLError"}, "mastodon": OK, "bluesky": OK},
        "diesel-result-diesel-2027-01-08": {"telegram": {"attempts": 1, "detail": "URLError"}, "mastodon": OK, "bluesky": OK},
        "hyperliquid-2026": {"telegram": {"attempts": 3}}}}
    bad = H.problems(held)
    assert bad == ["diesel-post-diesel-2027-01-08: not on telegram after 3 tries"]     # still retrying is not a problem; other runs are not ours
    assert H.problems(held, {"diesel-post-diesel-2027-01-08"}) == []


def test_the_real_posts_file_has_no_problem_and_the_exit_code_follows(monkeypatch, capsys):
    assert H.main() in (0, 1)
    monkeypatch.setattr(H.links, "load", lambda: {"runs": {"cpost-x": {"telegram": {"attempts": 3}}}})
    assert H.main() == 1 and "PROBLEM cpost-x" in capsys.readouterr().out
    monkeypatch.setattr(H.links, "load", lambda: {"runs": {}})
    assert H.main() == 0


def test_the_legacy_series_try_a_failed_platform_again_on_any_day(monkeypatch, capsys):
    from analysis.directory import links as LK, post as PO, publish_study as PS
    f = {"id": "x-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z", "p_higher": 0.9,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    for mod, pre in ((claims_post, "cpost-"), (oil_post, "opost-"), (gasoline_post, "gpost-")):
        held = {"runs": {pre + f["id"]: {"bluesky": OK, "mastodon": OK, "telegram": {"attempts": 1}}}}
        f2 = dict(f, id="y-2027-01-15", week_end="2027-01-15")
        monkeypatch.setattr(mod.L, "load", lambda *a, **k: [f, f2])
        monkeypatch.setattr(mod.L, "chart_path", lambda *a, **k: Path("README.md"))
        monkeypatch.setattr(mod.links, "load", lambda held=held: held)
        said = []
        monkeypatch.setattr(mod.publish_study, "say", lambda result, live, study: said.append(study.ID))
        monkeypatch.setattr(mod.post, "is_live", lambda: True)
        assert mod.main(today=date(2026, 12, 29)) == 0                       # a Tuesday
        assert said == [pre + f["id"]], mod.__name__                          # only the retry
        said.clear()
        assert mod.main(today=date(2027, 1, 2)) == 0                         # a Saturday: the newest forecast too
        assert pre + f2["id"] in said and pre + f["id"] in said
