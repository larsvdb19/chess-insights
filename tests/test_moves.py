import chess
import pytest

from chess_insights.moves import (
    classify,
    evaluate_game,
    material,
    move_accuracy,
    phase,
    pos_cp,
    pv_material_swing,
    win_pct,
)


def test_win_pct_is_symmetric_and_bounded():
    assert win_pct(0) == pytest.approx(50)
    assert win_pct(300) + win_pct(-300) == pytest.approx(100)
    assert 0 < win_pct(-5000) < 5 and 95 < win_pct(5000) < 100


def test_classify_thresholds():
    assert classify(5) is None
    assert classify(10) == "inaccuracy"
    assert classify(25) == "mistake"
    assert classify(30) == "blunder"


def test_accuracy_perfect_move_is_100():
    assert move_accuracy(60, 60) == pytest.approx(100, abs=0.01)
    assert move_accuracy(80, 20) < 10


def test_pos_cp_handles_mates_and_results():
    assert pos_cp({"cp": None, "mate": 2}) == 9980
    assert pos_cp({"cp": None, "mate": -1}) == -9990
    assert pos_cp({"over": "black"}) == -10000
    assert pos_cp({"over": "draw"}) == 0


def test_phase_detection():
    assert phase(chess.Board(), 0) == "opening"
    assert phase(chess.Board(), 40) == "middlegame"
    assert phase(chess.Board("4k3/8/8/8/8/8/4P3/R3K2R w KQ - 0 1"), 60) == "endgame"


def test_material_and_pv_swing():
    b = chess.Board("4k3/8/8/3q4/8/8/8/3QK3 w - - 0 1")
    assert material(b, chess.WHITE) == 0
    gained, _ = pv_material_swing(b, ["d1d5", "e8e7"], chess.WHITE)
    assert gained == 9


def test_evaluate_game_flags_the_blunder(scholar_game):
    game, analysis = scholar_game
    moves = evaluate_game(game, analysis)
    assert [m.san for m in moves] == ["e5", "Nc6", "Nf6"]      # only black's moves
    blunder = moves[-1]
    assert blunder.cls == "blunder" and blunder.best_san == "Qe7"
    assert "mat toegestaan" in blunder.motifs
    assert blunder.spent == pytest.approx(0.5)                 # 177.0 -> 176.5
    assert moves[0].cls is None
