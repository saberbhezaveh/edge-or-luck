from analysis.directory import forecasts_hub as H, home
from analysis.directory import football_live as FL


def test_menu_has_forecasts_and_hub_links_every_league(tmp_path):
    assert "forecasts.html" in home.menu()
    assert home.active_for("football-en1.html") == "forecasts.html"
    text = H.page([])
    for lg in FL.LEAGUE_NAMES:
        assert FL.league_file(lg) in text
    assert text.count("Not started") == len(H.FIELDS) - 3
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
