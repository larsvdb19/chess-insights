import pytest

from chess_insights.parse import iter_games, opening_family, opening_name, parse_time_control


@pytest.mark.parametrize("tc,expected", [
    ("60", ("bullet", 60, 0)), ("120+1", ("bullet", 120, 1)), ("180", ("blitz", 180, 0)),
    ("300+5", ("blitz", 300, 5)), ("600", ("rapid", 600, 0)), ("1/86400", ("daily", 0, 0)),
    ("-", ("daily", 0, 0)),
])
def test_time_control(tc, expected):
    assert parse_time_control(tc) == expected


def test_opening_name_from_chesscom_url():
    h = {"ECOUrl": "https://www.chess.com/openings/Sicilian-Defense-Alapin-Variation-2...d5-3.exd5"}
    assert opening_name(h) == "Sicilian Defense Alapin Variation"


def test_opening_name_prefers_lichess_tag():
    assert opening_name({"Opening": "Queen's Gambit Declined: Exchange"}) == \
        "Queens Gambit Declined: Exchange"


@pytest.mark.parametrize("name,family", [
    ("Sicilian Defense Alapin Variation", "Sicilian Defense"),
    ("Giuoco Piano Game Main Line", "Italian Game"),
    ("Caro Kann Defense Advance", "Caro-Kann Defense"),
    ("Ruy Lopez Opening Berlin Defense", "Ruy Lopez"),
    ("French Defense: Winawer", "French Defense"),
])
def test_opening_family(name, family):
    assert opening_family(name) == family


def test_iter_games(sample_pgn):
    games = list(iter_games(sample_pgn, "TESTUSER", "chesscom"))
    assert len(games) == 2
    g1, g2 = games
    assert (g1.color, g1.result, g1.time_class, g1.family) == ("black", "loss", "blitz",
                                                               "Italian Game")
    assert g1.moves[-1] == "h5f7" and g1.clocks[5] == 176.5
    assert g1.id == "chesscom:123456" and g1.my_rating == 2000
    assert (g2.color, g2.result, g2.time_class, g2.inc_s) == ("white", "draw", "rapid", 5)


def test_other_players_games_are_skipped(sample_pgn):
    assert list(iter_games(sample_pgn, "nobody", "chesscom")) == []
