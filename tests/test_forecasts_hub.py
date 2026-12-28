from analysis.directory import forecasts_hub as H, home
from analysis.directory import football_live as FL, visibility


def test_menu_has_forecasts_and_hub_links_every_league(tmp_path, monkeypatch):
    monkeypatch.setattr(visibility, "SPORTS_PUBLIC", True)
    assert "forecasts.html" in home.menu()
    assert home.active_for("football-en1.html") == "forecasts.html"
    text = H.page([])
    for lg in FL.LEAGUE_NAMES:
        assert FL.league_file(lg) in text
    assert text.count("Not started") == len(H.FIELDS) - 4
    (tmp_path / "x").mkdir()
    assert H.write(tmp_path)[0].exists()


def test_league_page_lists_only_its_league():
    f = lambda lg, a: {"league": lg, "date": "2027-01-02", "id": a, "home": a, "away": "Z",
                       "probs": [.5, .3, .2], "result": None}
    text = FL.index_page([f("en.1", "AAA"), f("de.1", "BBB")], "en.1")
    assert "AAA" in text and "BBB" not in text and "English Premier League" in text


def test_hub_has_no_count_and_an_empty_league_says_why():
    assert "have been made so far" not in H.page([{"x": 1}])
    f = {"league": "en.1", "date": "2027-01-02", "id": "AAA", "home": "AAA", "away": "Z",
         "probs": [.5, .3, .2], "result": None}
    text = FL.index_page([f], "de.1")
    assert "No forecast for this league yet" in text and "winter break" in text and "<table>" not in text


def test_sports_are_kept_but_not_shown_or_said_while_not_public(tmp_path, monkeypatch, capsys):
    from analysis.directory import football_post, nfl_post, season_post, football_weekly, render
    assert visibility.SPORTS_PUBLIC is False
    assert "forecasts.html" in home.menu()
    hub = H.page([])
    assert "Football" not in hub and "NFL" not in hub and "polls-miss.html" in hub and "econ-direction.html" in hub
    assert "Other official statistics" in hub and "US elections" not in hub and "Culture" not in hub and "Conflict" not in hub
    for mod in (football_post, nfl_post, season_post, football_weekly):
        assert mod.main([]) == 0
    assert capsys.readouterr().out.count("sports forecasts are not said") == 4
    render.write(tmp_path, [], {}, None, [])
    names = {p.name for p in tmp_path.rglob("*.html")}
    assert not any(n.startswith(("football", "nfl", "seasons")) for n in names) and "forecasts.html" in names


def test_each_weekly_forecast_has_its_own_row_not_a_run_on_line(monkeypatch):
    from analysis.directory import claims_live, gasoline_live, oil_live
    monkeypatch.setattr(claims_live, "load", lambda path=None: [{"x": 1}])
    monkeypatch.setattr(oil_live, "load", lambda path=None: [{"x": 1}])
    monkeypatch.setattr(gasoline_live, "load", lambda path=None: [{"x": 1}])
    hub = H.page([])
    assert "<strong>Jobless claims, weekly</strong>" in hub and "<strong>Crude oil stocks, weekly</strong>" in hub and "<strong>Gasoline stocks, weekly</strong>" in hub and 'href="gasoline.html">Open' in hub
    assert 'href="claims.html">Open' in hub and 'href="oil.html">Open' in hub and "Jobless claims</a> &middot;" not in hub
