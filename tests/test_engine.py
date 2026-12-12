import json

import pytest

from chess_insights import engine
from chess_insights.parse import iter_games

try:
    engine.find_stockfish()
    HAVE_SF = True
except FileNotFoundError:
    HAVE_SF = False


@pytest.mark.skipif(not HAVE_SF, reason="Stockfish not installed")
def test_analyse_all_finds_the_mate_and_caches(tmp_path, sample_pgn):
    games = [g.to_dict() for g in iter_games(sample_pgn, "testuser", "chesscom")]
    cache = tmp_path / "analysis.jsonl"
    result = engine.analyse_all(games, cache, nodes=2000, workers=1)
    pos = result[games[0]["id"]]["positions"]
    assert len(pos) == len(games[0]["moves"]) + 1
    assert pos[-2]["mate"] == 1 and pos[-2]["best"] == "h5f7"   # Qxf7# found
    assert pos[-1]["over"] == "white"
    assert len(cache.read_text().splitlines()) == 2
    # Second run is served from the cache.
    again = engine.analyse_all(games, cache, nodes=2000, workers=1)
    assert json.dumps(again, sort_keys=True) == json.dumps(result, sort_keys=True)
