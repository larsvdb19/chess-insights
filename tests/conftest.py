from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"


@pytest.fixture
def sample_pgn() -> str:
    return (DATA / "chesscom_sample.pgn").read_text(encoding="utf-8")


@pytest.fixture
def scholar_game(sample_pgn):
    """The 4-move mate above as a parsed game dict plus a fake engine analysis."""
    from chess_insights.parse import iter_games
    game = next(iter_games(sample_pgn, "testuser", "chesscom")).to_dict()
    cp = lambda v, best=None, pv=None: {"cp": v, "mate": None, "best": best, "pv": pv or []}  # noqa: E731
    positions = [
        cp(30, "e2e4"), cp(30, "e7e5"), cp(30, "g1f3"), cp(40, "g8f6"),
        cp(60, "g7g6"), cp(60, "d8e7"),
        {"cp": None, "mate": 1, "best": "h5f7", "pv": ["h5f7"]},   # after 3...Nf6??
        {"cp": None, "mate": None, "best": None, "over": "white"},  # checkmated
    ]
    return game, {"id": game["id"], "nodes": 1000, "positions": positions}
